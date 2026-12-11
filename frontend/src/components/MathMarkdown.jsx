import { Children, Component, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkBreaks from 'remark-breaks'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import { prepareMath } from './prepareMath.js'

// Invalid LaTeX is shown as red source text instead of throwing an error.
const KATEX_OPTIONS = { throwOnError: false, strict: false }

const REMARK_PLUGINS = [remarkMath, remarkBreaks]
const REHYPE_PLUGINS = [[rehypeKatex, KATEX_OPTIONS]]

// The bold label the tutor puts before the final answer (see backend/prompts.py).
const FINAL_ANSWER_LABEL = /^(final answer|končni odgovor)\s*:?$/i

// Plain text of a node from the HTML syntax tree (hast).
function textOf(node) {
  if (!node) return ''
  if (node.type === 'text') return node.value
  return (node.children ?? []).map(textOf).join('')
}

// "**Final answer:** $x = 3$" -> a framed final-answer block. Other paragraphs
// stay normal; one that ends with "?" is marked as a question (in Socratic mode
// the CSS highlights it when it is the last paragraph of the reply).
function makeParagraph(questionLabel) {
  return function Paragraph({ node, children }) {
    const first = node?.children?.[0]
    if (first?.type === 'element' && first.tagName === 'strong' && FINAL_ANSWER_LABEL.test(textOf(first).trim())) {
      const [label, ...rest] = Children.toArray(children)
      if (typeof rest[0] === 'string') rest[0] = rest[0].replace(/^\s*:?\s*/, '')
      return (
        <div className="final-answer">
          <span className="final-answer-label">{label.props?.children ?? label}</span>
          <span className="final-answer-value">{rest}</span>
        </div>
      )
    }
    if (textOf(node).trim().endsWith('?')) {
      return (
        <p className="reply-question" data-label={questionLabel}>
          {children}
        </p>
      )
    }
    return <p>{children}</p>
  }
}

// Numbered steps use a CSS counter (for the round step numbers). A list that
// continues after a display formula starts at e.g. 3: keep that number.
function OrderedList({ start, children }) {
  const first = Number.isInteger(start) ? start : 1
  return (
    <ol className="steps" style={{ counterReset: `step ${first - 1}` }}>
      {children}
    </ol>
  )
}

// In inline mode (e.g. an example card) the paragraph wrapper is dropped.
function InlineParagraph({ children }) {
  return <>{children}</>
}

// If rendering still fails for any reason, show the reply as plain text
// instead of breaking the whole page.
class RenderErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { failed: false }
  }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return <p className="bubble-markdown-fallback">{this.props.fallbackText}</p>
    }
    return this.props.children
  }
}

// Renders a tutor reply: Markdown (bold, lists, paragraphs) plus LaTeX math
// ($...$ inline, $$...$$ display) with KaTeX. Raw HTML in the reply is NOT
// rendered (react-markdown escapes it by default; no rehype-raw).
// key={text}: a new reply gets a fresh boundary, so an earlier failure in the
// same chat position does not stick.
// inline: render a short text without paragraph wrappers (e.g. inside a button).
// questionLabel: label shown above a highlighted Socratic question.
function MathMarkdown({ text, inline = false, questionLabel = '' }) {
  // Memoized: a new component type on every render would remount all paragraphs.
  const components = useMemo(
    () => (inline ? { p: InlineParagraph } : { p: makeParagraph(questionLabel), ol: OrderedList }),
    [inline, questionLabel],
  )

  return (
    <RenderErrorBoundary key={text} fallbackText={text}>
      <ReactMarkdown
        remarkPlugins={REMARK_PLUGINS}
        rehypePlugins={REHYPE_PLUGINS}
        components={components}
      >
        {prepareMath(text)}
      </ReactMarkdown>
    </RenderErrorBoundary>
  )
}

export default MathMarkdown
