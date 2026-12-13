// Image input: the text read from a photo. Pure functions (no React).

// The mark the AI writes in place of a symbol it cannot read (backend/prompts.py).
const UNREADABLE = /\[\s*\?+\s*\]/

// Position of the first unreadable mark, as { start, end }, or null if there is none.
export function findUnreadable(text) {
  const match = UNREADABLE.exec(text)
  return match && { start: match.index, end: match.index + match[0].length }
}

// Adds the text read from a photo after whatever is already in the input box.
// Nothing the student typed or corrected is ever replaced.
export function appendPhotoText(draft, photoText) {
  return draft.trim() ? `${draft.trimEnd()}\n${photoText}` : photoText
}
