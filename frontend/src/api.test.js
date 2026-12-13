import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, CancelledError, parseVerification, sendChat, TimeoutError, transcribeImage } from './api.js'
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
    expect(result).toEqual({ reply: 'Step 1: $x', incomplete: true, verification: null })
  })

  it('treats a reply without the incomplete field as complete', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, { reply: 'Done' })))
    const result = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', '1+1')] })
    expect(result).toEqual({ reply: 'Done', incomplete: false, verification: null })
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

describe('sendChat verification', () => {
  it('passes the verification result through', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        jsonResponse(200, { reply: 'x = 4', incomplete: false, verification: { status: 'verified', reason: null } }),
      ),
    )
    const result = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', 'Solve 2x = 8')] })
    expect(result.verification).toEqual({ status: 'verified', reason: null })
  })

  it('keeps the reason code of a mismatch', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        jsonResponse(200, { reply: 'x = 5', incomplete: false, verification: { status: 'mismatch', reason: 'answer_differs' } }),
      ),
    )
    const result = await sendChat({ mode: 'direct', uiLanguage: 'en', messages: [createMessage('user', 'Solve 2x = 8')] })
    expect(result.verification).toEqual({ status: 'mismatch', reason: 'answer_differs' })
  })

  it('never sends a stored verification back to the backend', async () => {
    const fetchMock = vi.fn(async () => jsonResponse(200, { reply: 'Ok' }))
    vi.stubGlobal('fetch', fetchMock)
    const messages = [
      createMessage('user', 'Solve 2x = 8'),
      createMessage('assistant', 'x = 4', { verification: { status: 'verified', reason: null } }),
      createMessage('user', 'Why?'),
    ]
    await sendChat({ mode: 'direct', uiLanguage: 'en', messages })
    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body.messages[1]).toEqual({ role: 'assistant', content: 'x = 4' })
  })
})

describe('parseVerification', () => {
  it.each(['verified', 'mismatch', 'unsupported'])('accepts the status %s', (status) => {
    expect(parseVerification({ status, reason: 'some_reason' })).toEqual({ status, reason: 'some_reason' })
  })

  it('turns a missing or non-text reason into null', () => {
    expect(parseVerification({ status: 'unsupported' })).toEqual({ status: 'unsupported', reason: null })
    expect(parseVerification({ status: 'mismatch', reason: 42 })).toEqual({ status: 'mismatch', reason: null })
  })

  it.each([
    ['undefined', undefined],
    ['null', null],
    ['a string', 'verified'],
    ['an array', ['verified']],
    ['an unknown status', { status: 'correct', reason: null }],
    ['a different case', { status: 'Verified', reason: null }],
    ['no status', { reason: 'answer_differs' }],
  ])('returns null for %s', (_label, value) => {
    expect(parseVerification(value)).toBeNull()
  })

  it('does not copy unexpected fields (e.g. an expected answer)', () => {
    expect(parseVerification({ status: 'mismatch', reason: 'answer_differs', expected: 'x = 4' })).toEqual({
      status: 'mismatch',
      reason: 'answer_differs',
    })
  })
})

describe('transcribeImage', () => {
  it('sends the image and returns the text', async () => {
    const fetchMock = vi.fn(async () => jsonResponse(200, { text: 'Reši 2x = 8', incomplete: false }))
    vi.stubGlobal('fetch', fetchMock)
    const result = await transcribeImage({ imageBase64: 'AQID', mimeType: 'image/jpeg' })
    expect(result).toEqual({ text: 'Reši 2x = 8', incomplete: false })
    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/transcribe$/)
    expect(options.method).toBe('POST')
    expect(JSON.parse(options.body)).toEqual({ image_base64: 'AQID', mime_type: 'image/jpeg' })
  })

  it('passes the incomplete flag through', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, { text: 'Solve 2x', incomplete: true })))
    expect((await transcribeImage({ imageBase64: 'AQID', mimeType: 'image/jpeg' })).incomplete).toBe(true)
  })

  it('reads the no_math_found code', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(422, { code: 'no_math_found', detail: '...' })))
    const error = await transcribeImage({ imageBase64: 'AQID', mimeType: 'image/jpeg' }).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('no_math_found')
  })

  it.each([{}, { text: '' }, { text: '   ' }, { text: 42 }])('treats an unusable body %j as an invalid response', async (data) => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, data)))
    const error = await transcribeImage({ imageBase64: 'AQID', mimeType: 'image/jpeg' }).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('invalid_ai_response')
  })

  // A server that never answers, but reacts to a cancelled request like a browser.
  function stubSilentServer() {
    const fetchMock = vi.fn(
      (url, { signal }) =>
        new Promise((resolve, reject) => {
          signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        }),
    )
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }
  const IMAGE = { imageBase64: 'AQID', mimeType: 'image/jpeg' }

  it('can be cancelled, which is not reported as a timeout', async () => {
    stubSilentServer()
    const controller = new AbortController()
    const result = transcribeImage(IMAGE, { signal: controller.signal }).catch((e) => e)
    controller.abort()
    expect(await result).toBeInstanceOf(CancelledError)
  })

  it('sends nothing when it was cancelled before it started', async () => {
    const fetchMock = stubSilentServer()
    const error = await transcribeImage(IMAGE, { signal: AbortSignal.abort() }).catch((e) => e)
    expect(error).toBeInstanceOf(CancelledError)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('still times out when nobody cancels it', async () => {
    vi.useFakeTimers()
    try {
      stubSilentServer()
      const result = transcribeImage(IMAGE, { signal: new AbortController().signal }).catch((e) => e)
      await vi.advanceTimersByTimeAsync(60000)
      expect(await result).toBeInstanceOf(TimeoutError)
    } finally {
      vi.useRealTimers()
    }
  })
})
