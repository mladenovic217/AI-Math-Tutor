// The only file that talks to the backend.
// The address can be changed with VITE_API_URL (e.g. in a frontend/.env file).
const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

// Thrown when the server cannot be reached at all (not running, wrong address).
export class OfflineError extends Error {}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_URL}${path}`, options)
  } catch {
    throw new OfflineError('Backend unreachable')
  }
  if (!response.ok) {
    throw new Error(`Backend error: HTTP ${response.status}`)
  }
  return response.json()
}

// Returns true if the backend answers GET /health with {"status": "ok"}.
export async function checkHealth() {
  try {
    const data = await request('/health')
    return data.status === 'ok'
  } catch {
    return false
  }
}

// Sends the whole conversation and returns the tutor's reply text.
// messages: [{ role: "user" | "assistant", content: "..." }, ...]
export async function sendChat({ mode, uiLanguage, messages }) {
  const data = await request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode, ui_language: uiLanguage, messages }),
  })
  return data.reply
}
