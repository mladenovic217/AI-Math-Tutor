import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { LanguageProvider } from './i18n/LanguageContext.jsx'

// The backend is replaced by a mock: no network, no AI.
vi.mock('./api.js', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    checkHealth: vi.fn(async () => ({ online: true, aiConfigured: true })),
    sendChat: vi.fn(),
    transcribeImage: vi.fn(),
  }
})

// jsdom has no canvas: the photo preparation is replaced too (tested in imageUpload.test.js).
vi.mock('./imageUpload.js', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, prepareImage: vi.fn() }
})

const { ApiError, sendChat, TimeoutError, transcribeImage } = await import('./api.js')
const { ImageInputError, prepareImage } = await import('./imageUpload.js')
const { default: App } = await import('./App.jsx')

beforeAll(() => {
  Element.prototype.scrollIntoView = () => {}
})

beforeEach(() => {
  localStorage.clear()
  sendChat.mockReset()
  transcribeImage.mockReset()
  prepareImage.mockReset()
  prepareImage.mockResolvedValue({ imageBase64: 'AQID', mimeType: 'image/jpeg' })
})

afterEach(cleanup)

function renderApp() {
  return render(
    <LanguageProvider>
      <App />
    </LanguageProvider>,
  ).container
}

async function send(text) {
  const input = screen.getByRole('textbox')
  fireEvent.change(input, { target: { value: text } })
  await act(async () => {
    fireEvent.keyDown(input, { key: 'Enter' })
  })
}

describe('App', () => {
  it('shows a cut-off reply with the incomplete notice', async () => {
    sendChat.mockResolvedValue({ reply: 'Step 1: divide by $2$', incomplete: true })
    const container = renderApp()
    await send('Solve 2x = 4')
    expect(container.querySelector('.bubble-assistant .reply-incomplete')).not.toBeNull()
    expect(container.querySelector('.error-banner')).toBeNull()
  })

  it('shows a complete reply without the notice', async () => {
    sendChat.mockResolvedValue({ reply: '**Final answer:** $x = 2$', incomplete: false })
    const container = renderApp()
    await send('Solve 2x = 4')
    expect(container.querySelector('.final-answer')).not.toBeNull()
    expect(container.querySelector('.reply-incomplete')).toBeNull()
  })

  it.each([
    ['conversation_too_long', 'This conversation has become too long for the tutor. Please start a new problem.'],
    ['message_too_long', 'This message is too long. Please shorten it and try again.'],
    ['invalid_request', 'The tutor could not process this request. Please start a new problem and try again.'],
    ['something_new', 'Something went wrong. Please try again.'],
  ])('shows a specific message for %s and gives the text back', async (code, message) => {
    sendChat.mockRejectedValue(new ApiError(422, code))
    const container = renderApp()
    await send('Solve 2x = 4')
    expect(screen.getByRole('alert').textContent).toBe(message)
    expect(container.querySelector('.bubble-user')).toBeNull() // the unsent message is removed
    expect(screen.getByRole('textbox').value).toBe('Solve 2x = 4') // and its text restored
  })

  it('shows the conversation-limit error in Slovenian', async () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    sendChat.mockRejectedValue(new ApiError(422, 'conversation_too_long'))
    renderApp()
    await send('Reši 2x = 4')
    expect(screen.getByRole('alert').textContent).toBe('Pogovor je postal za inštruktorja predolg. Začni novo nalogo.')
  })

  it('sends the conversation with stable message ids and keeps the mode', async () => {
    sendChat.mockResolvedValueOnce({ reply: 'What can you divide by?', incomplete: false })
    sendChat.mockResolvedValueOnce({ reply: 'Correct.', incomplete: false })
    renderApp()
    fireEvent.click(document.querySelector('.mode-option-socratic'))
    await send('Solve 2x = 4')
    await send('By 2')
    const [first, second] = sendChat.mock.calls.map(([args]) => args)
    expect(second.mode).toBe('socratic')
    expect(second.messages.map((m) => m.role)).toEqual(['user', 'assistant', 'user'])
    expect(second.messages[0].id).toBe(first.messages[0].id) // ids do not change between turns
    expect(new Set(second.messages.map((m) => m.id)).size).toBe(3)
  })
})

describe('Verification badge', () => {
  const verified = { status: 'verified', reason: null }
  const mismatch = { status: 'mismatch', reason: 'answer_differs' }

  function reply(verification) {
    return { reply: '**Final answer:** $x = 4$', incomplete: false, verification }
  }

  it('shows a quiet "Answer checked" line for a verified answer', async () => {
    sendChat.mockResolvedValue(reply(verified))
    const container = renderApp()
    await send('Solve 2x = 8')
    const note = container.querySelector('.bubble-assistant .verification-verified')
    expect(note).not.toBeNull()
    expect(note.getAttribute('title')).toBe('Checked independently with a math engine.')
    expect(note.textContent).toBe('Answer checked – Checked independently with a math engine.')
    expect(container.querySelector('.verification-mismatch')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('shows "Odgovor preverjen" in Slovenian', async () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    sendChat.mockResolvedValue(reply(verified))
    const container = renderApp()
    await send('Reši 2x = 8')
    const note = container.querySelector('.verification-verified')
    expect(note.getAttribute('title')).toBe('Neodvisno preverjeno z matematičnim programom.')
    expect(note.textContent).toBe('Odgovor preverjen – Neodvisno preverjeno z matematičnim programom.')
  })

  it('shows a soft note for a mismatch, without the expected answer', async () => {
    sendChat.mockResolvedValue(reply(mismatch))
    const container = renderApp()
    await send('Solve 2x = 8')
    const note = container.querySelector('.bubble-assistant .verification-mismatch')
    expect(note.getAttribute('role')).toBe('note')
    expect(note.textContent).toBe('Our math check got a different result. Please double-check this answer.')
    expect(container.querySelector('.verification-verified')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull() // a note, not an error
  })

  it('shows the mismatch note in Slovenian', async () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    sendChat.mockResolvedValue(reply(mismatch))
    const container = renderApp()
    await send('Reši 2x = 8')
    expect(container.querySelector('.verification-mismatch').textContent).toBe(
      'Naše matematično preverjanje je dobilo drugačen rezultat. Ta odgovor še enkrat preveri.',
    )
  })

  it.each([
    ['unsupported', { status: 'unsupported', reason: 'not_direct_mode' }],
    ['missing', null],
  ])('shows nothing when the check is %s', async (_label, verification) => {
    sendChat.mockResolvedValue(reply(verification))
    const container = renderApp()
    await send('Solve 2x = 8')
    expect(container.querySelector('.bubble-assistant')).not.toBeNull()
    expect(container.querySelector('.verification')).toBeNull()
  })

  it('follows a language switch after the reply arrived', async () => {
    sendChat.mockResolvedValueOnce(reply(verified))
    sendChat.mockResolvedValueOnce({ reply: 'Try again.', incomplete: false, verification: mismatch })
    const container = renderApp()
    await send('Solve 2x = 8')
    await send('And 3x = 9?')
    fireEvent.click(screen.getByRole('button', { name: 'SL' }))
    const notes = container.querySelectorAll('.verification')
    expect(notes).toHaveLength(2)
    expect(notes[0].textContent).toContain('Odgovor preverjen')
    expect(notes[1].textContent).toBe(
      'Naše matematično preverjanje je dobilo drugačen rezultat. Ta odgovor še enkrat preveri.',
    )
  })

  it('keeps each badge on its own reply across turns', async () => {
    sendChat.mockResolvedValueOnce(reply(verified))
    sendChat.mockResolvedValueOnce({ reply: 'Because 2·4 = 8.', incomplete: false, verification: { status: 'unsupported', reason: 'follow_up_message' } })
    const container = renderApp()
    await send('Solve 2x = 8')
    await send('Why?')
    const replies = container.querySelectorAll('.bubble-assistant')
    expect(replies).toHaveLength(2)
    expect(replies[0].querySelector('.verification-verified')).not.toBeNull()
    expect(replies[1].querySelector('.verification')).toBeNull()
    expect(container.querySelector('.bubble-user .verification')).toBeNull()
  })

  it('can show a badge together with the incomplete notice', async () => {
    // The backend does not send this today (a cut-off reply is "unsupported"),
    // but the two notes must not hide each other if it ever does.
    sendChat.mockResolvedValue({ reply: 'x = 4', incomplete: true, verification: verified })
    const container = renderApp()
    await send('Solve 2x = 8')
    expect(container.querySelector('.reply-incomplete')).not.toBeNull()
    expect(container.querySelector('.verification-verified')).not.toBeNull()
  })
})

describe('Image input', () => {
  const PHOTO = new File([new Uint8Array([0xff, 0xd8, 0xff])], 'problem.jpg', { type: 'image/jpeg' })

  async function choosePhoto(file = PHOTO) {
    await act(async () => {
      fireEvent.change(screen.getByTestId('photo-file-input'), { target: { files: [file] } })
    })
  }

  it('offers a photo button that accepts JPEG, PNG and WebP', () => {
    renderApp()
    expect(screen.getByRole('button', { name: 'Add a photo of a problem' })).not.toBeNull()
    expect(screen.getByTestId('photo-file-input').getAttribute('accept')).toBe('image/jpeg,image/png,image/webp')
  })

  it('tells the student on the welcome screen where photos go', () => {
    const container = renderApp()
    expect(container.querySelector('.welcome-photo-hint').textContent).toContain(
      "Photos are sent to Google's Gemini AI to read the problem. This app does not save them.",
    )
  })

  it('shows the welcome photo hint in Slovenian', () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    const container = renderApp()
    expect(container.querySelector('.welcome-photo-hint').textContent).toContain(
      'Fotografije pošljemo Googlovi umetni inteligenci Gemini, da prebere nalogo. Aplikacija jih ne shrani.',
    )
  })

  it('puts the problem from the photo into the input box for review, without sending it', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve x^2 - 7x + 12 = 0', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    expect(prepareImage).toHaveBeenCalledWith(PHOTO)
    expect(transcribeImage.mock.calls[0][0]).toEqual({ imageBase64: 'AQID', mimeType: 'image/jpeg' })
    expect(screen.getByRole('textbox').value).toBe('Solve x^2 - 7x + 12 = 0')
    expect(container.querySelector('.photo-review').textContent).toBe(
      'Check the problem read from your photo and correct anything that is wrong. Then send it.',
    )
    expect(sendChat).not.toHaveBeenCalled() // the student confirms by pressing Send
    expect(container.querySelector('.bubble-user')).toBeNull()
  })

  it('shows the review note in Slovenian, with the incomplete warning', async () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    transcribeImage.mockResolvedValue({ text: 'Reši 2x + 3 =', incomplete: true })
    const container = renderApp()
    await choosePhoto()
    expect(container.querySelector('.photo-review').textContent).toBe(
      'Preveri nalogo, prebrano s fotografije, in popravi, kar ni prav. Nato jo pošlji. Del naloge morda manjka.',
    )
  })

  it('sends the corrected text, never the photo, and the reply is verified as usual', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = [?]', incomplete: false })
    sendChat.mockResolvedValue({
      reply: '**Final answer:** $x = 4$',
      incomplete: false,
      verification: { status: 'verified', reason: null },
    })
    const container = renderApp()
    await choosePhoto()
    await send('Solve 2x = 8') // the student fixes the unreadable part, then sends
    const [{ messages }] = sendChat.mock.calls[0]
    expect(messages.map(({ role, content }) => ({ role, content }))).toEqual([{ role: 'user', content: 'Solve 2x = 8' }])
    expect(JSON.stringify(sendChat.mock.calls[0][0])).not.toContain('AQID')
    expect(container.querySelector('.photo-review')).toBeNull() // checked and sent
    expect(container.querySelector('.verification-verified')).not.toBeNull()
  })

  it('keeps text the student had already typed and adds the photo text after it', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    renderApp()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Please help:  ' } })
    await choosePhoto()
    expect(screen.getByRole('textbox').value).toBe('Please help:\nSolve 2x = 8')
  })

  it('shows "Reading…" and disables the input while the photo is read', async () => {
    let finish
    transcribeImage.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    const container = renderApp()
    await choosePhoto()
    expect(container.querySelector('.photo-status').textContent).toBe('Reading the problem from your photo…')
    expect(screen.getByRole('textbox').disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'Add a photo of a problem' }).disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'New problem' }).disabled).toBe(true)
    await act(async () => finish({ text: 'Solve 2x = 8', incomplete: false }))
    expect(screen.getByRole('textbox').disabled).toBe(false)
    expect(container.querySelector('.photo-review')).not.toBeNull()
  })

  it.each([
    ['en', 'no_math_found', 'No math problem was found in this photo. Try a sharper photo, or type the problem.'],
    ['en', 'image_too_large', 'This photo is too large. Please choose a smaller photo.'],
    ['en', 'image_not_supported', 'Reading photos is not available on this server. Please type the problem.'],
    ['en', 'ai_timeout', 'Reading the photo took too long. Please try again.'],
    ['sl', 'no_math_found', 'Na fotografiji ni bilo mogoče najti matematične naloge. Poskusi z ostrejšo fotografijo ali nalogo vpiši.'],
    ['sl', 'invalid_image', 'Fotografije ni bilo mogoče prebrati. Poskusi z drugo fotografijo.'],
  ])('[%s] shows a specific message for %s and keeps the draft', async (language, code, message) => {
    localStorage.setItem('ai-math-tutor-language', language)
    transcribeImage.mockRejectedValue(new ApiError(422, code))
    const container = renderApp()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'my draft' } })
    await choosePhoto()
    expect(screen.getByRole('alert').textContent).toBe(message)
    expect(screen.getByRole('textbox').value).toBe('my draft')
    expect(container.querySelector('.photo-review')).toBeNull()
  })

  it('shows the photo timeout message when the browser gives up waiting', async () => {
    transcribeImage.mockRejectedValue(new TimeoutError('Request timed out'))
    renderApp()
    await choosePhoto()
    expect(screen.getByRole('alert').textContent).toBe('Reading the photo took too long. Please try again.')
  })

  it.each([
    ['en', 'unsupported_type', 'This file type cannot be used. Choose a JPEG, PNG or WebP photo.'],
    ['sl', 'unsupported_type', 'Te vrste datoteke ni mogoče uporabiti. Izberi fotografijo JPEG, PNG ali WebP.'],
    ['sl', 'too_large', 'Fotografija je prevelika. Izberi manjšo fotografijo.'],
  ])('[%s] explains a photo the browser refused (%s) without calling the server', async (language, code, message) => {
    localStorage.setItem('ai-math-tutor-language', language)
    prepareImage.mockRejectedValue(new ImageInputError(code))
    renderApp()
    await choosePhoto()
    expect(screen.getByRole('alert').textContent).toBe(message)
    expect(transcribeImage).not.toHaveBeenCalled()
  })

  it('removes the review note on New problem and when the input is cleared', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '' } })
    expect(container.querySelector('.photo-review')).toBeNull()

    await choosePhoto()
    expect(container.querySelector('.photo-review')).not.toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'New problem' }))
    expect(container.querySelector('.photo-review')).toBeNull()
    expect(screen.getByRole('textbox').value).toBe('')
  })

  it('disables the topic cards while a photo is read, like New problem', async () => {
    let finish
    transcribeImage.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    const container = renderApp()
    await choosePhoto()
    const cards = [...container.querySelectorAll('.example-card')]
    expect(cards).toHaveLength(4)
    expect(cards.every((card) => card.disabled)).toBe(true)
    await act(async () => finish({ text: 'Solve 2x = 8', incomplete: false }))
    expect(cards.every((card) => !card.disabled)).toBe(true)
  })

  it('removes the photo text and review note when a topic card is clicked', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    fireEvent.click(container.querySelector('.example-card'))
    expect(screen.getByRole('textbox').value).toBe('')
    expect(container.querySelector('.photo-review')).toBeNull()
  })

  it('follows a language switch while the review note is shown', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    fireEvent.click(screen.getByRole('button', { name: 'SL' }))
    expect(container.querySelector('.photo-review').textContent).toBe(
      'Preveri nalogo, prebrano s fotografije, in popravi, kar ni prav. Nato jo pošlji.',
    )
  })

  // --- Preview, remove, replace --------------------------------------------------------

  const SECOND = new File([new Uint8Array([0xff, 0xd8, 0xff, 1])], 'second.jpg', { type: 'image/jpeg' })
  const REMOVE = 'Remove the photo (the text stays)'
  const CANCEL = 'Stop reading and remove the photo'
  const textbox = () => screen.getByRole('textbox')
  const type = (text) => fireEvent.change(textbox(), { target: { value: text } })
  const button = (name) => screen.getByRole('button', { name })
  // A reading that finishes only when the test says so.
  function pendingReading() {
    let finish, fail
    transcribeImage.mockReturnValueOnce(new Promise((resolve, reject) => ([finish, fail] = [resolve, reject])))
    return { finish: (value) => act(async () => finish(value)), fail: (error) => act(async () => fail(error)) }
  }

  it('shows the photo while it is read and while its text is checked, until it is sent', async () => {
    const reading = pendingReading()
    sendChat.mockResolvedValue({ reply: 'ok', incomplete: false, verification: null })
    const container = renderApp()
    expect(container.querySelector('.photo-card')).toBeNull()
    await choosePhoto()
    expect(screen.getByAltText('Your photo of the problem').src).toMatch(/^blob:/)
    await reading.finish({ text: 'Solve 2x = 8', incomplete: false })
    expect(screen.getByAltText('Your photo of the problem')).not.toBeNull()
    await act(async () => fireEvent.click(button('Send')))
    expect(container.querySelector('.photo-card')).toBeNull()
  })

  it('can enlarge the photo to compare it with the text', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    fireEvent.click(button('Enlarge the photo'))
    expect(container.querySelector('.photo-card-large')).not.toBeNull()
    expect(button('Make the photo smaller').getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(button('Make the photo smaller'))
    expect(container.querySelector('.photo-card-large')).toBeNull()
  })

  it('releases the temporary address of every photo', async () => {
    const create = vi.spyOn(URL, 'createObjectURL')
    const revoke = vi.spyOn(URL, 'revokeObjectURL')
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    renderApp()
    await choosePhoto()
    await choosePhoto(SECOND)
    fireEvent.click(button(REMOVE))
    const created = create.mock.results.map((result) => result.value)
    expect(created).toHaveLength(2)
    expect(revoke.mock.calls.map(([url]) => url)).toEqual(created)
    create.mockRestore()
    revoke.mockRestore()
  })

  it('shows an icon when the browser cannot display the photo', async () => {
    const reading = pendingReading()
    const container = renderApp()
    await choosePhoto()
    fireEvent.error(screen.getByAltText('Your photo of the problem'))
    expect(container.querySelector('.photo-thumb-empty')).not.toBeNull()
    expect(button(CANCEL)).not.toBeNull()
    await reading.finish({ text: 'x = 1', incomplete: false })
  })

  it('keeps the corrected text when the photo is removed, and returns to the text box', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 3', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    type('Solve 2x = 8')
    fireEvent.click(button(REMOVE))
    expect(container.querySelector('.photo-card')).toBeNull()
    expect(textbox().value).toBe('Solve 2x = 8')
    expect(document.activeElement).toBe(textbox())
  })

  it('keeps the corrected text when another photo is read, and adds the new text after it', async () => {
    transcribeImage.mockResolvedValueOnce({ text: 'a) 2x = 3', incomplete: true })
    transcribeImage.mockResolvedValueOnce({ text: 'b) 3x = 9', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    type('a) 2x = 8')
    await choosePhoto(SECOND)
    expect(textbox().value).toBe('a) 2x = 8\nb) 3x = 9')
    expect(container.querySelectorAll('.photo-card')).toHaveLength(1)
    // The first text, which may have a missing part, is still in the box.
    expect(container.querySelector('.photo-review').textContent).toContain('Part of it may be missing.')
  })

  it('keeps the photo when the text is cleared, so it can be typed from the photo', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 3', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    type('')
    expect(container.querySelector('.photo-card')).not.toBeNull()
    expect(container.querySelector('.photo-review')).toBeNull()
    type('S')
    expect(container.querySelector('.photo-review')).not.toBeNull()
  })

  it.each([
    ['succeeds', (reading) => reading.finish({ text: 'LATE', incomplete: true })],
    ['fails', (reading) => reading.fail(new ApiError(503, 'ai_unavailable'))],
  ])('a cancelled reading that %s later changes nothing', async (_, end) => {
    const reading = pendingReading()
    const container = renderApp()
    type('my own text')
    await choosePhoto()
    await act(async () => fireEvent.click(button(CANCEL)))
    expect(transcribeImage.mock.calls[0][1].signal.aborted).toBe(true)
    expect(textbox().disabled).toBe(false)
    type('my own text, continued')
    await end(reading)
    expect(textbox().value).toBe('my own text, continued')
    expect(container.querySelector('.photo-card')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a late result of a cancelled photo does not disturb the next photo', async () => {
    const first = pendingReading()
    const second = pendingReading()
    const container = renderApp()
    await choosePhoto()
    await act(async () => fireEvent.click(button(CANCEL)))
    await choosePhoto(SECOND)
    await first.finish({ text: 'FIRST', incomplete: false })
    expect(textbox().value).toBe('')
    expect(textbox().disabled).toBe(true) // the second photo is still being read
    expect(container.querySelector('.photo-status').textContent).toBe('Reading the problem from your photo…')
    await second.finish({ text: 'SECOND', incomplete: false })
    expect(textbox().value).toBe('SECOND')
  })

  it('never uploads a photo cancelled while it was being prepared', async () => {
    let prepared
    prepareImage.mockReturnValueOnce(new Promise((resolve) => (prepared = resolve)))
    renderApp()
    await choosePhoto()
    await act(async () => fireEvent.click(button(CANCEL)))
    await act(async () => prepared({ imageBase64: 'AQID', mimeType: 'image/jpeg' }))
    expect(transcribeImage).not.toHaveBeenCalled()
  })

  it.each(['cancelled', 'failed'])('returns to the earlier photo and text when a new photo is %s', async (how) => {
    transcribeImage.mockResolvedValueOnce({ text: 'Solve 2x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    type('Solve 2x = 80')
    const reading = pendingReading()
    await choosePhoto(SECOND)
    if (how === 'cancelled') await act(async () => fireEvent.click(button(CANCEL)))
    else await reading.fail(new ApiError(422, 'no_math_found'))
    expect(textbox().value).toBe('Solve 2x = 80')
    expect(container.querySelector('.photo-review')).not.toBeNull()
  })

  it('gives back the text and the photo when sending fails', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: false })
    sendChat.mockRejectedValue(new ApiError(503, 'ai_unavailable'))
    const container = renderApp()
    await choosePhoto()
    await act(async () => fireEvent.click(button('Send')))
    expect(textbox().value).toBe('Solve 2x = 8')
    expect(container.querySelector('.photo-review')).not.toBeNull()
  })

  it.each(['invalid_ai_response', 'invalid_request'])('talks about the photo, not an answer, for %s', async (code) => {
    transcribeImage.mockRejectedValue(new ApiError(502, code))
    renderApp()
    await choosePhoto()
    expect(screen.getByRole('alert').textContent).toBe('This photo could not be read. Please try another photo.')
  })

  it('does not send typed and photo text that are too long together, and keeps all of it', async () => {
    transcribeImage.mockResolvedValue({ text: 'b'.repeat(3000), incomplete: false })
    sendChat.mockResolvedValue({ reply: 'ok', incomplete: false, verification: null })
    renderApp()
    type('a'.repeat(1500))
    await choosePhoto()
    await act(async () => fireEvent.click(button('Send')))
    expect(sendChat).not.toHaveBeenCalled()
    expect(textbox().value).toHaveLength(4501)
    expect(screen.getByRole('alert').textContent).toBe('This message is too long. Please shorten it and try again.')
    type('a'.repeat(4000)) // exactly the limit
    await act(async () => fireEvent.click(button('Send')))
    expect(sendChat).toHaveBeenCalledTimes(1)
  })

  // --- Unreadable symbols: "[?]" ---------------------------------------------------------

  it('warns about [?], asks before sending it, and selects the mark to correct', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = [?]', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    expect(container.querySelector('.unreadable-warning').textContent).toBe(
      'Some symbols could not be read. They are marked [?]. Please replace them with the right ones.',
    )
    expect(screen.queryByRole('button', { name: 'Send anyway' })).toBeNull()
    for (let press = 0; press < 2; press++) { // pressing Enter again is not a choice
      await act(async () => fireEvent.keyDown(textbox(), { key: 'Enter' }))
      expect(sendChat).not.toHaveBeenCalled()
    }
    expect(screen.getByRole('alert').textContent).toContain(
      'The text still contains [?]. If you send it like this, the answer may be wrong.',
    )
    expect([textbox().selectionStart, textbox().selectionEnd]).toEqual([11, 14])
  })

  it('sends [?] only when the student chooses "Send anyway"', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = [?]', incomplete: false })
    sendChat.mockResolvedValue({ reply: 'What is missing?', incomplete: false, verification: null })
    const container = renderApp()
    await choosePhoto()
    await act(async () => fireEvent.click(button('Send')))
    await act(async () => fireEvent.click(button('Send anyway')))
    expect(sendChat.mock.calls[0][0].messages[0].content).toBe('Solve 2x = [?]')
    expect(container.querySelector('.unreadable-warning')).toBeNull()
  })

  it('drops the warning once the mark is corrected, and keeps it when only the photo is removed', async () => {
    transcribeImage.mockResolvedValue({ text: '[?]x = [?]', incomplete: false })
    sendChat.mockResolvedValue({ reply: 'ok', incomplete: false, verification: null })
    const container = renderApp()
    await choosePhoto()
    fireEvent.click(button(REMOVE))
    expect(container.querySelector('.unreadable-warning')).not.toBeNull()
    await act(async () => fireEvent.click(button('Send')))
    type('2x = [?]') // one mark is left: warn again, without the question
    expect(screen.queryByRole('button', { name: 'Send anyway' })).toBeNull()
    expect(container.querySelector('.unreadable-warning')).not.toBeNull()
    type('2x = 8')
    expect(container.querySelector('.unreadable-warning')).toBeNull()
    await act(async () => fireEvent.click(button('Send')))
    expect(sendChat).toHaveBeenCalledTimes(1)
  })

  it('shows the preview and the [?] warning in Slovenian', async () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    transcribeImage.mockResolvedValue({ text: 'Reši enačbo [?]x = 8', incomplete: false })
    const container = renderApp()
    await choosePhoto()
    expect(screen.getByAltText('Tvoja fotografija naloge')).not.toBeNull()
    expect(button('Odstrani fotografijo (besedilo ostane)')).not.toBeNull()
    expect(container.querySelector('.unreadable-warning').textContent).toBe(
      'Nekaterih znakov ni bilo mogoče prebrati. Označeni so z [?]. Zamenjaj jih s pravimi.',
    )
    await act(async () => fireEvent.click(button('Pošlji')))
    expect(screen.getByRole('alert').textContent).toContain('V besedilu je še vedno [?].')
    expect(button('Vseeno pošlji')).not.toBeNull()
  })
})

describe('Topic cards on the welcome screen', () => {
  const TOPICS = [
    ['en', 'Equation', 'Solve x² − 7x + 12 = 0'],
    ['en', 'Fractions', 'Calculate 3/4 + 5/6'],
    ['en', 'Geometry', 'A right triangle has legs'],
    ['en', 'Percentages', 'What is 12.5% of 240?'],
    ['sl', 'Enačba', 'Reši x² − 7x + 12 = 0'],
    ['sl', 'Ulomki', 'Izračunaj 3/4 + 5/6'],
    ['sl', 'Geometrija', 'Kateti pravokotnega trikotnika'],
    ['sl', 'Odstotki', 'Koliko je 12,5 % od 240?'],
  ]

  async function clickCard(topic, example) {
    const card = screen.getByRole('button', { name: (name) => name.startsWith(`${topic}: ${example}`) })
    await act(async () => {
      fireEvent.click(card)
    })
  }

  function expectBlankChat(container) {
    expect(container.querySelector('.welcome')).toBeNull()
    expect(container.querySelector('.example-card')).toBeNull()
    expect(container.querySelector('main.chat')).not.toBeNull()
    expect(container.querySelector('.bubble')).toBeNull() // no messages, no "Thinking…"
    expect(screen.getByRole('textbox').value).toBe('')
    expect(screen.getByRole('textbox').disabled).toBe(false)
  }

  it.each(TOPICS)('[%s] %s leaves the welcome screen, opens a blank chat and sends nothing', async (language, topic, example) => {
    localStorage.setItem('ai-math-tutor-language', language)
    const container = renderApp()
    expect(container.querySelector('.welcome')).not.toBeNull()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'old text' } })
    await clickCard(topic, example)

    expectBlankChat(container)
    expect(document.activeElement).toBe(screen.getByRole('textbox')) // ready to type
    expect(sendChat).not.toHaveBeenCalled()
    expect(transcribeImage).not.toHaveBeenCalled()
  })

  it.each(['direct', 'socratic'])('keeps %s mode and sends only what the student types', async (mode) => {
    sendChat.mockResolvedValue({ reply: 'Ok', incomplete: false, verification: null })
    const container = renderApp()
    fireEvent.click(container.querySelector(`.mode-option-${mode}`))
    await clickCard('Fractions', 'Calculate 3/4 + 5/6')
    expectBlankChat(container)
    expect(container.querySelector(`.mode-option-${mode}`).getAttribute('aria-pressed')).toBe('true')
    await send('Solve 5x = 10')
    expect(sendChat).toHaveBeenCalledTimes(1)
    const [request] = sendChat.mock.calls[0]
    expect(request.mode).toBe(mode)
    expect(request.messages.map((m) => m.content)).toEqual(['Solve 5x = 10'])
  })

  it.each([
    ['en', 'New problem', 'Equation', 'Solve'],
    ['sl', 'Nova naloga', 'Enačba', 'Reši'],
  ])('[%s] %s returns from the blank chat to the welcome screen, and a card works again', async (language, label, topic, example) => {
    localStorage.setItem('ai-math-tutor-language', language)
    const container = renderApp()
    await clickCard(topic, example)
    expectBlankChat(container)
    fireEvent.click(screen.getByRole('button', { name: label }))
    expect(container.querySelector('.welcome')).not.toBeNull()
    expect(container.querySelectorAll('.example-card')).toHaveLength(4)
    await clickCard(topic, example)
    expectBlankChat(container)
    expect(sendChat).not.toHaveBeenCalled()
  })

  it('returns to the welcome screen after a conversation started from a card', async () => {
    sendChat.mockResolvedValue({ reply: 'Ok', incomplete: false, verification: null })
    const container = renderApp()
    await clickCard('Equation', 'Solve')
    await send('Solve 5x = 10')
    expect(container.querySelectorAll('.bubble')).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: 'New problem' }))
    expect(container.querySelector('.bubble')).toBeNull()
    expect(container.querySelector('.welcome')).not.toBeNull()
  })

  it('stays in the blank chat when the mode or language is switched', async () => {
    const container = renderApp()
    await clickCard('Equation', 'Solve')
    fireEvent.click(container.querySelector('.mode-option-socratic'))
    expectBlankChat(container)
    expect(container.querySelector('.mode-option-socratic').getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'SL' }))
    expectBlankChat(container)
    expect(screen.getByRole('textbox').getAttribute('placeholder')).toBe('Vpiši matematično nalogo …')
  })

  it('still shows the welcome screen when the mode is switched during a conversation', async () => {
    sendChat.mockResolvedValue({ reply: 'Ok', incomplete: false, verification: null })
    const container = renderApp()
    await clickCard('Equation', 'Solve')
    await send('Solve 5x = 10')
    fireEvent.click(container.querySelector('.mode-option-socratic'))
    expect(container.querySelector('.welcome')).not.toBeNull()
  })

  it('stays in the chat when the first message fails, and gives the text back', async () => {
    sendChat.mockRejectedValue(new ApiError(429, 'rate_limited'))
    const container = renderApp()
    await clickCard('Equation', 'Solve')
    await send('Solve 5x = 10')
    expect(container.querySelector('.welcome')).toBeNull()
    expect(screen.getByRole('textbox').value).toBe('Solve 5x = 10')
  })

  it('clears an earlier error, like New problem', async () => {
    sendChat.mockRejectedValue(new ApiError(429, 'rate_limited'))
    renderApp()
    await send('Solve 2x = 4')
    expect(screen.getByRole('alert')).not.toBeNull()
    await clickCard('Equation', 'Solve')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByRole('textbox').value).toBe('')
  })

  it.each([
    ['en', 'New problem', 'Example problems'],
    ['sl', 'Nova naloga', 'Primeri nalog'],
  ])('[%s] %s still clears the conversation and shows the welcome screen', async (language, label, examplesTitle) => {
    localStorage.setItem('ai-math-tutor-language', language)
    sendChat.mockResolvedValue({ reply: 'Ok', incomplete: false, verification: null })
    const container = renderApp()
    await send('2x = 4')
    expect(container.querySelectorAll('.bubble')).toHaveLength(2)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'unsent draft' } })
    fireEvent.click(screen.getByRole('button', { name: label }))
    expect(container.querySelector('.bubble')).toBeNull()
    expect(screen.getByRole('textbox').value).toBe('')
    expect(container.querySelector('.examples-title').textContent).toBe(examplesTitle)
    expect(sendChat).toHaveBeenCalledTimes(1) // nothing new was sent
  })
})

describe('Logo as Home button', () => {
  const LOGO = { en: 'AI Math Tutor – Home', sl: 'AI Math Tutor – Domov' }
  const PHOTO = new File([new Uint8Array([0xff, 0xd8, 0xff])], 'problem.jpg', { type: 'image/jpeg' })

  const logo = (language = 'en') => screen.getByRole('button', { name: LOGO[language] })

  function expectHome(container) {
    expect(container.querySelector('.welcome')).not.toBeNull()
    expect(container.querySelectorAll('.example-card')).toHaveLength(4)
    expect(container.querySelector('.bubble')).toBeNull()
    expect(container.querySelector('.photo-review')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByRole('textbox').value).toBe('')
  }

  it.each([
    ['en', 'direct'],
    ['en', 'socratic'],
    ['sl', 'direct'],
    ['sl', 'socratic'],
  ])('[%s] returns from a conversation to the welcome screen and keeps %s mode', async (language, mode) => {
    localStorage.setItem('ai-math-tutor-language', language)
    sendChat.mockResolvedValue({ reply: 'Ok', incomplete: false, verification: null })
    const container = renderApp()
    fireEvent.click(container.querySelector(`.mode-option-${mode}`))
    await send('2x = 4')
    expect(container.querySelectorAll('.bubble')).toHaveLength(2)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'unsent draft' } })

    fireEvent.click(logo(language))
    expectHome(container)
    expect(container.querySelector(`.mode-option-${mode}`).getAttribute('aria-pressed')).toBe('true')
    expect(sendChat).toHaveBeenCalledTimes(1) // only the student's own message

    await send('3x = 9') // the old conversation is really gone
    expect(sendChat.mock.calls[1][0].messages.map((m) => m.content)).toEqual(['3x = 9'])
    expect(sendChat.mock.calls[1][0].mode).toBe(mode)
  })

  it.each(['en', 'sl'])('[%s] returns from a blank chat to the welcome screen', (language) => {
    localStorage.setItem('ai-math-tutor-language', language)
    const container = renderApp()
    fireEvent.click(container.querySelector('.mode-option-socratic'))
    fireEvent.click(container.querySelector('.example-card'))
    expect(container.querySelector('.welcome')).toBeNull()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'unsent draft' } })

    fireEvent.click(logo(language))
    expectHome(container)
    expect(container.querySelector('.mode-option-socratic').getAttribute('aria-pressed')).toBe('true')
    expect(sendChat).not.toHaveBeenCalled()
  })

  it('clears the text and review note of a photo', async () => {
    transcribeImage.mockResolvedValue({ text: 'Solve 2x = 8', incomplete: true })
    const container = renderApp()
    fireEvent.click(container.querySelector('.example-card'))
    await act(async () => {
      fireEvent.change(screen.getByTestId('photo-file-input'), { target: { files: [PHOTO] } })
    })
    expect(container.querySelector('.photo-review')).not.toBeNull()
    fireEvent.click(logo())
    expectHome(container)
    expect(transcribeImage).toHaveBeenCalledTimes(1)
    expect(sendChat).not.toHaveBeenCalled()
  })

  it('clears an error', async () => {
    sendChat.mockRejectedValue(new ApiError(429, 'rate_limited'))
    const container = renderApp()
    await send('2x = 4')
    expect(screen.getByRole('alert')).not.toBeNull()
    fireEvent.click(logo())
    expectHome(container)
  })

  it('is a real button in the page heading, reachable with the keyboard', () => {
    renderApp()
    const button = logo()
    // A native, enabled button: the browser itself gives it Tab, Enter and Space.
    expect(button.tagName).toBe('BUTTON')
    expect(button.getAttribute('type')).toBe('button')
    expect(button.tabIndex).toBe(0)
    button.focus()
    expect(document.activeElement).toBe(button)
    expect(screen.getByRole('heading', { level: 1 }).contains(button)).toBe(true)
    expect(button.textContent).toContain('AI Math Tutor')
  })

  it('follows a language switch', () => {
    renderApp()
    expect(logo('en').getAttribute('title')).toBe('Home')
    fireEvent.click(screen.getByRole('button', { name: 'SL' }))
    expect(logo('sl').getAttribute('title')).toBe('Domov')
  })

  it('waits while a reply is loading, like New problem, so a late reply cannot reopen the chat', async () => {
    let finish
    sendChat.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    const container = renderApp()
    await send('2x = 4')
    expect(logo().disabled).toBe(true)
    await act(async () => finish({ reply: 'Ok', incomplete: false, verification: null }))
    expect(logo().disabled).toBe(false)
    fireEvent.click(logo())
    expectHome(container)
  })
})
