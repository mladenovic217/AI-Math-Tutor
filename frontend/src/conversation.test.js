import { describe, expect, it } from 'vitest'
import { createMessage, MAX_MESSAGES, MAX_TUTOR_MESSAGE_CHARS, toRequestMessages } from './conversation.js'

// An alternating conversation: problem, then `turns` tutor/student pairs.
function conversation(turns) {
  const messages = [createMessage('user', 'Solve x² − 7x + 12 = 0')]
  for (let i = 1; i <= turns; i += 1) {
    messages.push(createMessage('assistant', `Hint ${i}?`))
    messages.push(createMessage('user', `Answer ${i}`))
  }
  return messages
}

describe('createMessage', () => {
  it('gives every message a unique id and keeps extra fields', () => {
    const a = createMessage('user', 'Solve 2x = 4')
    const b = createMessage('assistant', 'Divide by $2$', { incomplete: true })
    expect(a.id).not.toBe(b.id)
    expect(a).toMatchObject({ role: 'user', content: 'Solve 2x = 4' })
    expect(b).toMatchObject({ role: 'assistant', content: 'Divide by $2$', incomplete: true })
  })
})

describe('toRequestMessages', () => {
  it('sends only role and content', () => {
    const messages = [createMessage('user', 'Solve 2x = 4'), createMessage('assistant', 'Cut', { incomplete: true })]
    messages.push(createMessage('user', 'Continue'))
    expect(toRequestMessages(messages)).toEqual([
      { role: 'user', content: 'Solve 2x = 4' },
      { role: 'assistant', content: 'Cut' },
      { role: 'user', content: 'Continue' },
    ])
  })

  it('leaves a conversation within the limit unchanged', () => {
    const messages = conversation(24) // 49 messages
    expect(toRequestMessages(messages)).toHaveLength(49)
  })

  it('shortens a long conversation, keeping the original problem and the latest turns', () => {
    const messages = conversation(40) // 81 messages
    const sent = toRequestMessages(messages)
    expect(sent.length).toBeLessThanOrEqual(MAX_MESSAGES)
    expect(sent[0]).toEqual({ role: 'user', content: 'Solve x² − 7x + 12 = 0' })
    expect(sent.at(-1)).toEqual({ role: 'user', content: 'Answer 40' })
    // Roles still alternate, starting and ending with the student.
    sent.forEach((message, index) => expect(message.role).toBe(index % 2 === 0 ? 'user' : 'assistant'))
  })

  it('keeps alternating roles for every conversation length around the limit', () => {
    for (let turns = 20; turns <= 30; turns += 1) {
      const sent = toRequestMessages(conversation(turns))
      expect(sent.length).toBeLessThanOrEqual(MAX_MESSAGES)
      sent.forEach((message, index) => expect(message.role).toBe(index % 2 === 0 ? 'user' : 'assistant'))
    }
  })

  it('shortens a tutor reply that is longer than the backend allows', () => {
    const long = 'x'.repeat(MAX_TUTOR_MESSAGE_CHARS + 500)
    const sent = toRequestMessages([createMessage('user', 'Solve'), createMessage('assistant', long), createMessage('user', 'Next')])
    expect(sent[1].content).toHaveLength(MAX_TUTOR_MESSAGE_CHARS)
    expect(sent[1].content.endsWith('…')).toBe(true)
  })

  it('never changes student messages', () => {
    const text = 'y'.repeat(4000)
    expect(toRequestMessages([createMessage('user', text)])[0].content).toBe(text)
  })
})
