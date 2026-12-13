import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render } from '@testing-library/react'
import MathMarkdown from './MathMarkdown.jsx'
import { prepareMath } from './prepareMath.js'
import ChatWindow from './ChatWindow.jsx'
import MessageInput from './MessageInput.jsx'
import { LanguageProvider } from '../i18n/LanguageContext.jsx'

afterEach(cleanup)

function renderReply(text) {
  return render(<MathMarkdown text={text} />).container
}

// The LaTeX source KaTeX stores for screen readers / copying.
function texSources(container) {
  return [...container.querySelectorAll('annotation[encoding="application/x-tex"]')].map(
    (node) => node.textContent,
  )
}

describe('MathMarkdown', () => {
  it('renders inline math with KaTeX inside the sentence', () => {
    const container = renderReply('We are given $2x + 3 = 7$, and we look for $x$.')
    const paragraph = container.querySelector('p')
    expect(paragraph.querySelectorAll('.katex')).toHaveLength(2)
    expect(container.querySelector('.katex-display')).toBeNull()
    expect(texSources(container)).toEqual(['2x + 3 = 7', 'x'])
    expect(paragraph.textContent).toContain('We are given')
  })

  it('renders $$...$$ on its own line as display math', () => {
    const container = renderReply('Use the formula:\n\n$$x = \\frac{-b \\pm \\sqrt{D}}{2a}$$\n\nThen insert.')
    const display = container.querySelectorAll('.katex-display')
    expect(display).toHaveLength(1)
    expect(texSources(display[0])).toEqual(['x = \\frac{-b \\pm \\sqrt{D}}{2a}'])
    expect(container.textContent).toContain('Then insert.')
  })

  it('renders $$...$$ directly after a text line as display math', () => {
    const container = renderReply('Subtract 3:\n$$2x = 4$$\nDivide by 2.')
    expect(container.querySelectorAll('.katex-display')).toHaveLength(1)
    expect(container.textContent).toContain('Subtract 3:')
    expect(container.textContent).toContain('Divide by 2.')
  })

  it('renders multi-line $$ blocks as display math', () => {
    const container = renderReply('$$\nx = 2\n$$')
    expect(container.querySelectorAll('.katex-display')).toHaveLength(1)
  })

  it('renders bold text', () => {
    const container = renderReply('**Remember:** the discriminant is $D = b^2 - 4ac$.')
    const strong = container.querySelector('strong')
    expect(strong.textContent).toBe('Remember:')
    expect(container.querySelector('.katex')).not.toBeNull()
    expect(container.querySelector('.final-answer')).toBeNull()
  })

  it('renders the final-answer line as a framed block, in English and Slovenian', () => {
    for (const [reply, label] of [
      ['Check done.\n\n**Final answer:** $x_1 = 3,\\ x_2 = 4$', 'Final answer:'],
      ['**Končni odgovor:** $x = 3{,}5$', 'Končni odgovor:'],
      ['**Final answer**: $x = 2$', 'Final answer'],
    ]) {
      const container = renderReply(reply)
      const block = container.querySelector('.final-answer')
      expect(block).not.toBeNull()
      expect(block.querySelector('.final-answer-label').textContent).toBe(label)
      expect(block.querySelector('.final-answer-value .katex')).not.toBeNull()
      expect(block.querySelector('.final-answer-value').textContent).not.toMatch(/^\s*:/)
      cleanup()
    }
  })

  it('keeps the final answer without math (e.g. no solution) as text', () => {
    const container = renderReply('**Final answer:** The equation has no solution.')
    expect(container.querySelector('.final-answer-value').textContent).toBe('The equation has no solution.')
  })

  it('marks a paragraph that ends with a question mark as a question', () => {
    const container = render(
      <MathMarkdown text={'Correct.\n\nWhat do you get if you subtract $3$ from both sides?'} questionLabel="Your turn" />,
    ).container
    const paragraphs = container.querySelectorAll('p')
    expect(paragraphs[0].classList.contains('reply-question')).toBe(false)
    expect(paragraphs[1].classList.contains('reply-question')).toBe(true)
    expect(paragraphs[1].dataset.label).toBe('Your turn')
  })

  it('keeps the step number of a list that continues after a formula', () => {
    const container = renderReply('1. First step.\n\n$$x = 2$$\n\n2. Second step.')
    const lists = container.querySelectorAll('ol.steps')
    expect(lists).toHaveLength(2)
    expect(lists[0].style.counterReset).toBe('step 0')
    expect(lists[1].style.counterReset).toBe('step 1')
  })

  it('renders inline text without a paragraph wrapper', () => {
    const container = render(<MathMarkdown text={'Solve $x^2 = 4$'} inline />).container
    expect(container.querySelector('p')).toBeNull()
    expect(container.querySelector('.katex')).not.toBeNull()
  })

  it('renders numbered lists, including math in the steps', () => {
    const container = renderReply(
      '1. Subtract $3$ from both sides.\n2. Divide by $2$:\n   $$x = 2$$\n3. Check the result.',
    )
    const items = container.querySelectorAll('ol > li')
    expect(items).toHaveLength(3)
    expect(items[0].querySelector('.katex')).not.toBeNull()
    expect(items[1].querySelector('.katex-display')).not.toBeNull()
    expect(items[2].textContent).toBe('Check the result.')
  })

  it('keeps single line breaks as line breaks', () => {
    const container = renderReply('First line\nSecond line')
    expect(container.querySelector('p br')).not.toBeNull()
  })

  it('renders the Slovenian decimal comma 3{,}5 as a comma without errors', () => {
    const container = renderReply('**Končni odgovor:** $x = 3{,}5$')
    const katex = container.querySelector('.katex-html')
    expect(katex.textContent).toBe('x=3,5')
    expect(container.querySelector('.katex-error')).toBeNull()
    expect(texSources(container)).toEqual(['x = 3{,}5'])
  })

  it('shows invalid LaTeX as an error marker without crashing', () => {
    const container = renderReply('Bad: $\\frac{1}{$ and $\\unknowncommand{x}$, good: $y = 1$.')
    expect(container.querySelectorAll('.katex-error').length).toBeGreaterThan(0)
    expect(container.textContent).toContain('Bad:')
    expect(texSources(container)).toContain('y = 1')
  })

  it('shows invalid display LaTeX without crashing', () => {
    const container = renderReply('$$\\frac{1}{2$$')
    expect(container.querySelector('.katex-error')).not.toBeNull()
  })

  it('leaves an unclosed dollar sign as plain text', () => {
    const container = renderReply('It costs $5 and that is all.')
    expect(container.querySelector('.katex')).toBeNull()
    expect(container.textContent).toBe('It costs $5 and that is all.')
  })

  it('leaves an unclosed $$ as text without crashing', () => {
    const container = renderReply('Start $$x = 2 and no end')
    expect(container.textContent).toContain('Start')
  })

  it('does not render raw HTML from the reply', () => {
    const container = renderReply('Hello <img src=x onerror="alert(1)"> <b>bold</b>')
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('b')).toBeNull()
  })
})

describe('prepareMath', () => {
  it('splits a line that is only $$...$$ into a display block', () => {
    expect(prepareMath('A\n$$x = 2$$\nB')).toBe('A\n$$\nx = 2\n$$\nB')
  })

  it('keeps the indentation of list steps', () => {
    expect(prepareMath('1. Step\n   $$x = 2$$')).toBe('1. Step\n   $$\n   x = 2\n   $$')
  })

  it('leaves everything else unchanged', () => {
    const texts = [
      'We get $x = 2$.',
      'Text $$x$$ in a sentence.',
      '$$\nx = 2\n$$',
      '$$a$$ and $$b$$',
      '```\n$$x = 2$$\n```',
      'x = 3{,}5',
    ]
    for (const text of texts) expect(prepareMath(text)).toBe(text)
  })
})

describe('ChatWindow', () => {
  beforeAll(() => {
    // jsdom has no scrolling; ChatWindow scrolls to the newest message.
    Element.prototype.scrollIntoView = () => {}
  })

  function renderChat(props) {
    return render(
      <LanguageProvider>
        <ChatWindow {...props} />
      </LanguageProvider>,
    ).container
  }

  it('keeps user messages as plain text and renders tutor replies', () => {
    const container = renderChat({
      isLoading: false,
      messages: [
        { id: 'u1', role: 'user', content: 'Is **this** $5 or $x$?\n2*3*4' },
        { id: 'a1', role: 'assistant', content: '**Final answer:** $x = 2$' },
      ],
    })
    const user = container.querySelector('.bubble-user .bubble-text')
    expect(user.tagName).toBe('P')
    expect(user.textContent).toBe('Is **this** $5 or $x$?\n2*3*4')
    expect(user.querySelector('strong, .katex')).toBeNull()

    const tutor = container.querySelector('.bubble-assistant .bubble-markdown')
    expect(tutor.querySelector('.final-answer')).not.toBeNull()
    expect(tutor.querySelector('.katex')).not.toBeNull()
  })

  it('shows topic cards with example problems, without passing the example on', () => {
    const calls = []
    const container = renderChat({ isLoading: false, messages: [], mode: 'direct', onTopicSelect: (...args) => calls.push(args) })
    const cards = container.querySelectorAll('.example-card')
    expect(cards).toHaveLength(4)
    expect(cards[0].querySelector('.katex')).not.toBeNull()
    fireEvent.click(cards[0])
    expect(calls).toEqual([[]]) // called once, with no example text
  })

  it('hides the welcome screen once the conversation has started', () => {
    const container = renderChat({ isLoading: true, messages: [{ id: 'u1', role: 'user', content: 'Solve 2x = 4' }], mode: 'direct' })
    expect(container.querySelector('.welcome')).toBeNull()
  })

  it('shows an empty chat instead of the welcome screen when a blank chat is open', () => {
    const container = renderChat({ isLoading: false, messages: [], mode: 'direct', isChatOpen: true })
    expect(container.querySelector('main.chat')).not.toBeNull()
    expect(container.querySelector('.welcome')).toBeNull()
    expect(container.querySelector('.bubble')).toBeNull()
  })

  it('marks a cut-off tutor reply as incomplete, in the interface language', () => {
    localStorage.setItem('ai-math-tutor-language', 'sl')
    try {
      const container = renderChat({
        isLoading: false,
        mode: 'direct',
        messages: [
          { id: 'u1', role: 'user', content: 'Reši 2x = 4' },
          { id: 'a1', role: 'assistant', content: 'Obe strani delimo z $2$', incomplete: true },
        ],
      })
      const notice = container.querySelector('.bubble-assistant .reply-incomplete')
      expect(notice).not.toBeNull()
      expect(notice.getAttribute('role')).toBe('note')
      expect(notice.textContent).toContain('Odgovor se je prekinil pred koncem.')
    } finally {
      localStorage.removeItem('ai-math-tutor-language')
    }
  })

  it('shows no incomplete notice for a complete reply', () => {
    const container = renderChat({
      isLoading: false,
      mode: 'socratic',
      messages: [
        { id: 'u1', role: 'user', content: 'Solve 2x = 4' },
        { id: 'a1', role: 'assistant', content: 'What can you divide both sides by?' },
      ],
    })
    expect(container.querySelector('.reply-incomplete')).toBeNull()
  })

  it('keeps the thinking bubble as plain text', () => {
    const container = renderChat({ isLoading: true, messages: [] })
    const thinking = container.querySelector('.bubble-thinking .bubble-text')
    expect(thinking.tagName).toBe('P')
    expect(thinking.querySelector('.bubble-markdown, .katex')).toBeNull()
    expect(container.querySelector('.bubble-markdown')).toBeNull()
  })
})

describe('MessageInput', () => {
  function renderInput(props) {
    return render(
      <LanguageProvider>
        <MessageInput value="" onChange={() => {}} onSend={() => {}} disabled={false} {...props} />
      </LanguageProvider>,
    ).container
  }

  it('asks for the problem, and for the answer during a Socratic conversation', () => {
    expect(renderInput({ mode: 'direct', hasConversation: true }).querySelector('textarea').placeholder).toBe(
      'Type your math problem…',
    )
    cleanup()
    expect(renderInput({ mode: 'socratic', hasConversation: false }).querySelector('textarea').placeholder).toBe(
      'Type your math problem…',
    )
    cleanup()
    expect(renderInput({ mode: 'socratic', hasConversation: true }).querySelector('textarea').placeholder).toBe(
      'Type your answer or next step…',
    )
  })

  it('sends with Enter but not with Shift+Enter, and has a labelled send button', () => {
    let sent = 0
    const container = renderInput({ value: 'Solve 2x = 4', onSend: () => sent++, mode: 'direct' })
    const textarea = container.querySelector('textarea')
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true })
    expect(sent).toBe(0)
    fireEvent.keyDown(textarea, { key: 'Enter' })
    expect(sent).toBe(1)
    expect(container.querySelector('.send-button').getAttribute('aria-label')).toBe('Send')
    expect(container.querySelector('label[for="message-input"]')).not.toBeNull()
  })
})
