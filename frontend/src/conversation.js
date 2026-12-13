// Conversation helpers: message objects and what is sent to the backend.
// Pure functions (no React), so they are easy to test.

// Limits of one request. They must match backend/schemas.py.
export const MAX_MESSAGES = 50
export const MAX_STUDENT_MESSAGE_CHARS = 4000
export const MAX_TUTOR_MESSAGE_CHARS = 32000

let messageCounter = 0

// A message in the app's state. `id` is stable for the life of the message
// (React keys now; saved history and "explain this step" later).
// extra: e.g. { incomplete: true } for a tutor reply that was cut off, or
// { verification: { status, reason } } for the independent answer check.
// Extra fields stay in the browser: toRequestMessages() never sends them.
export function createMessage(role, content, extra = {}) {
  messageCounter += 1
  return { id: `${Date.now().toString(36)}-${messageCounter}`, role, content, ...extra }
}

// The conversation as the backend expects it: only { role, content }.
//
// A conversation longer than MAX_MESSAGES is shortened instead of failing:
// the student's first message (the original problem) is always kept, followed
// by the most recent messages. Roles keep alternating (student, tutor, ...).
// Very long tutor replies are shortened to the backend's limit; they are only
// context for the next reply, and the student still sees the full text.
export function toRequestMessages(messages, maxMessages = MAX_MESSAGES) {
  let selected = messages
  if (messages.length > maxMessages) {
    let recent = messages.slice(-(maxMessages - 1))
    if (recent[0].role === messages[0].role) recent = recent.slice(1)
    selected = [messages[0], ...recent]
  }
  return selected.map(({ role, content }) => ({
    role,
    content:
      role === 'assistant' && content.length > MAX_TUTOR_MESSAGE_CHARS
        ? `${content.slice(0, MAX_TUTOR_MESSAGE_CHARS - 1)}…`
        : content,
  }))
}
