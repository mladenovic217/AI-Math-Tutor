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

// The server answered with an error. `code` is the backend's short error code,
// e.g. "rate_limited" or "conversation_too_long" (see backend/main.py), or null.
export class ApiError extends Error {
  constructor(status, code) {
    super(`Backend error: HTTP ${status}${code ? ` (${code})` : ''}`)
    this.status = status
    this.code = code
  }
}

async function request(path, { timeoutMs, ...options }) {
  // AbortController lets us cancel the request when the time limit is reached.
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)

  let response
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, signal: controller.signal })
  } catch (error) {
    if (error.name === 'AbortError') throw new TimeoutError('Request timed out')
    throw new OfflineError('Backend unreachable')
  } finally {
    clearTimeout(timer)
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

// Sends the conversation and returns { reply, incomplete }.
// reply: the tutor's text, unchanged (math stays as LaTeX, e.g. "$x = 2$").
// incomplete: true if the AI stopped before the end of its answer.
// messages: [{ role: "user" | "assistant", content: "...", ... }, ...]; extra
// fields are not sent, and a very long conversation is shortened (conversation.js).
export async function sendChat({ mode, uiLanguage, messages }) {
  const data = await request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode, ui_language: uiLanguage, messages: toRequestMessages(messages) }),
    timeoutMs: CHAT_TIMEOUT_MS,
  })
  return { reply: data.reply, incomplete: data.incomplete === true }
}
