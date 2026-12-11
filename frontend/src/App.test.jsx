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
  }
})

const { ApiError, sendChat } = await import('./api.js')
const { default: App } = await import('./App.jsx')

beforeAll(() => {
  Element.prototype.scrollIntoView = () => {}
})

beforeEach(() => {
  localStorage.clear()
  sendChat.mockReset()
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
