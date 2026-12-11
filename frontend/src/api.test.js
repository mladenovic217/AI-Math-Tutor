import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, sendChat } from './api.js'
import { createMessage } from './conversation.js'

function jsonResponse(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('sendChat', () => {
  it('returns the reply and whether it is incomplete', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, { reply: 'Step 1: $x', incomplete: true })))
    const result = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', 'Solve 2x = 4')] })
    expect(result).toEqual({ reply: 'Step 1: $x', incomplete: true })
  })

  it('treats a reply without the incomplete field as complete', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, { reply: 'Done' })))
    const result = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', '1+1')] })
    expect(result).toEqual({ reply: 'Done', incomplete: false })
  })

  it('sends only role and content, with the mode and interface language', async () => {
    const fetchMock = vi.fn(async () => jsonResponse(200, { reply: 'Ok', incomplete: false }))
    vi.stubGlobal('fetch', fetchMock)
    const messages = [
      createMessage('user', 'Reši 2x = 4'),
      createMessage('assistant', 'Delimo', { incomplete: true }),
      createMessage('user', 'Nadaljuj'),
    ]
    await sendChat({ mode: 'socratic', uiLanguage: 'sl', messages })
    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body).toEqual({
      mode: 'socratic',
      ui_language: 'sl',
      messages: [
        { role: 'user', content: 'Reši 2x = 4' },
        { role: 'assistant', content: 'Delimo' },
        { role: 'user', content: 'Nadaljuj' },
      ],
    })
  })

  it('reads the error code of a validation error', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(422, { code: 'conversation_too_long', detail: '...' })))
    const error = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', '1+1')] }).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(422)
    expect(error.code).toBe('conversation_too_long')
  })
})
