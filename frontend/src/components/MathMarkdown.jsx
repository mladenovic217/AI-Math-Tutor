import { Component } from 'react'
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
function MathMarkdown({ text }) {
  return (
    <RenderErrorBoundary key={text} fallbackText={text}>
      <ReactMarkdown remarkPlugins={REMARK_PLUGINS} rehypePlugins={REHYPE_PLUGINS}>
        {prepareMath(text)}
      </ReactMarkdown>
    </RenderErrorBoundary>
  )
}

export default MathMarkdown
