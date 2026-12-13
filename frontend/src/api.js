import { toRequestMessages } from './conversation.js'

// The only file that talks to the backend.
// The address can be changed with VITE_API_URL (e.g. in a frontend/.env file).
const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

// How long to wait for the tutor before giving up (AI answers can take a while).
const CHAT_TIMEOUT_MS = 60000
const HEALTH_TIMEOUT_MS = 5000

// The server could not be reached at all (not running, wrong address).
export class OfflineError extends Error {}

// The server did not answer within the time limit.
export class TimeoutError extends Error {}

// The caller cancelled the request (e.g. the student removed the photo being read).
export class CancelledError extends Error {}

// The server answered with an error. `code` is the backend's short error code,
// e.g. "rate_limited" or "conversation_too_long" (see backend/main.py), or null.
export class ApiError extends Error {
  constructor(status, code) {
    super(`Backend error: HTTP ${status}${code ? ` (${code})` : ''}`)
    this.status = status
    this.code = code
  }
}

// signal: optional, lets the caller cancel the request (then CancelledError is thrown).
async function request(path, { timeoutMs, signal, ...options }) {
  if (signal?.aborted) throw new CancelledError('Request cancelled')
  // AbortController lets us cancel the request when the time limit is reached.
  const controller = new AbortController()
  const abort = () => controller.abort()
  const timer = setTimeout(abort, timeoutMs)
  signal?.addEventListener('abort', abort)

  let response
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, signal: controller.signal })
  } catch (error) {
    if (signal?.aborted) throw new CancelledError('Request cancelled')
    if (error.name === 'AbortError') throw new TimeoutError('Request timed out')
    throw new OfflineError('Backend unreachable')
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', abort)
  }

  if (!response.ok) {
    let code = null
    try {
      const body = await response.json()
      code = typeof body.code === 'string' ? body.code : null
    } catch {
      // The error body was not JSON – keep code = null.
    }
    throw new ApiError(response.status, code)
  }
  return response.json()
}

// Returns { online, aiConfigured }. Never throws.
export async function checkHealth() {
  try {
    const data = await request('/health', { timeoutMs: HEALTH_TIMEOUT_MS })
    return { online: data.status === 'ok', aiConfigured: data.ai_configured === true }
  } catch {
    return { online: false, aiConfigured: false }
  }
}

// Image input: reads the math problem in a photo (prepared by imageUpload.js).
// Returns { text, incomplete }: plain text for the student to check and correct
// before sending it. Errors as for sendChat, plus the codes "no_math_found",
// "invalid_image", "image_too_large" and "image_not_supported".
// signal: cancels the request. The AI may still finish a reading it has started.
export async function transcribeImage({ imageBase64, mimeType }, { signal } = {}) {
  const data = await request('/api/transcribe', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_base64: imageBase64, mime_type: mimeType }),
    timeoutMs: CHAT_TIMEOUT_MS,
    signal,
  })
  if (typeof data.text !== 'string' || !data.text.trim()) throw new ApiError(502, 'invalid_ai_response')
  return { text: data.text, incomplete: data.incomplete === true }
}

// The statuses of the backend's independent answer check (backend/schemas.py).
const VERIFICATION_STATUSES = ['verified', 'mismatch', 'unsupported']

// Returns { status, reason } or null when the field is missing or not understood
// (an older backend, or a status added later). null is shown like "unsupported":
// nothing at all, so an unknown value can never produce a wrong badge.
export function parseVerification(value) {
  if (value === null || typeof value !== 'object') return null
  if (!VERIFICATION_STATUSES.includes(value.status)) return null
  return { status: value.status, reason: typeof value.reason === 'string' ? value.reason : null }
}

// Sends the conversation and returns { reply, incomplete, verification }.
// reply: the tutor's text, unchanged (math stays as LaTeX, e.g. "$x = 2$").
// incomplete: true if the AI stopped before the end of its answer.
// verification: { status, reason } of the independent answer check, or null.
// messages: [{ role: "user" | "assistant", content: "...", ... }, ...]; extra
// fields are not sent, and a very long conversation is shortened (conversation.js).
export async function sendChat({ mode, uiLanguage, messages }) {
  const data = await request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode, ui_language: uiLanguage, messages: toRequestMessages(messages) }),
    timeoutMs: CHAT_TIMEOUT_MS,
  })
  return {
    reply: data.reply,
    incomplete: data.incomplete === true,
    verification: parseVerification(data.verification),
  }
}
