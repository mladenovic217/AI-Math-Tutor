import { useEffect, useRef } from 'react'
import { useLanguage } from '../i18n/LanguageContext.jsx'
import { AlertIcon, ArrowIcon, CameraIcon, CheckIcon } from './Icons.jsx'
import MathMarkdown from './MathMarkdown.jsx'

// Welcome screen with topic cards. Each card shows an example; clicking it opens a
// blank chat and never sends the example.
function Welcome({ mode, onTopicSelect, disabled }) {
  const { t } = useLanguage()

  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <p className="welcome-eyebrow">{t('welcomeEyebrow')}</p>
      <h2 id="welcome-title" className="welcome-title">
        {t('welcomeTitle')}
      </h2>
      <p className="welcome-text">
        {t(mode === 'socratic' ? 'welcomeTextSocratic' : 'welcomeTextDirect')}
      </p>

      <h3 className="examples-title">{t('examplesTitle')}</h3>
      <ul className="examples">
        {t('examples').map((example) => (
          <li key={example.text}>
            <button
              type="button"
              className="example-card"
              aria-label={`${example.topic}: ${example.text}`}
              disabled={disabled}
              onClick={() => onTopicSelect()}
            >
              <span className="example-topic">{example.topic}</span>
              <span className="example-problem">
                <MathMarkdown text={example.display} inline />
              </span>
              <span className="example-arrow">
                <ArrowIcon size={16} />
              </span>
            </button>
          </li>
        ))}
      </ul>

      {/* Image input: say how to send a photo, and where it goes, before it is chosen. */}
      <p className="welcome-photo-hint">
        <CameraIcon size={16} />
        <span>
          {t('welcomePhotoHint')} {t('photoPrivacy')}
        </span>
      </p>
    </section>
  )
}

// Result of the backend's independent check of the final answer.
// verified: a quiet line; mismatch: a soft amber note (the expected answer is
// never shown); unsupported or missing: nothing, as most replies cannot be checked.
function VerificationNote({ verification }) {
  const { t } = useLanguage()

  if (verification?.status === 'verified') {
    return (
      <p className="verification verification-verified" title={t('verifiedDetail')}>
        <CheckIcon size={15} />
        <span>{t('verifiedLabel')}</span>
        <span className="visually-hidden"> – {t('verifiedDetail')}</span>
      </p>
    )
  }
  if (verification?.status === 'mismatch') {
    return (
      <p className="verification verification-mismatch" role="note">
        <AlertIcon size={16} />
        <span>{t('mismatchNote')}</span>
      </p>
    )
  }
  return null
}

// Shows the welcome screen, the conversation and the "Thinking…" indicator.
// isChatOpen: the student opened a blank chat, so it stays empty until they write.
function ChatWindow({ messages, isLoading, mode, isChatOpen = false, onTopicSelect, disabled = false }) {
  const { t } = useLanguage()
  const showWelcome = messages.length === 0 && !isLoading && !isChatOpen
  const bottomRef = useRef(null)
  const lastReplyRef = useRef(null)
  const chatRef = useRef(null)
  const modeLabel = t(mode === 'socratic' ? 'modeSocratic' : 'modeDirect')
  const lastIndex = messages.length - 1

  // Follow the conversation: a new tutor reply is shown from its first line
  // (long solutions are read top-down); otherwise scroll to the bottom.
  useEffect(() => {
    if (messages.length === 0 && !isLoading) {
      // New conversation: start from the top.
      if (chatRef.current) chatRef.current.scrollTop = 0
      return
    }
    const newReply = !isLoading && messages[messages.length - 1]?.role === 'assistant'
    const target = newReply ? lastReplyRef.current : bottomRef.current
    target?.scrollIntoView({ behavior: 'smooth', block: newReply ? 'start' : 'end' })
  }, [messages, isLoading])

  return (
    <main className="chat" aria-live="polite" ref={chatRef}>
      <div className="chat-inner">
        {showWelcome && (
          <Welcome mode={mode} onTopicSelect={onTopicSelect} disabled={disabled} />
        )}

        {messages.map((message, index) =>
          message.role === 'assistant' ? (
            <article
              key={message.id}
              ref={index === lastIndex ? lastReplyRef : undefined}
              className="bubble bubble-assistant"
            >
              <header className="bubble-header">
                <span className="bubble-author">{t('tutor')}</span>
                <span className="mode-chip">{modeLabel}</span>
              </header>
              {/* Tutor replies: Markdown + LaTeX. User messages stay plain text. */}
              <div className="bubble-text bubble-markdown">
                <MathMarkdown text={message.content} questionLabel={t('yourTurn')} />
              </div>
              {message.incomplete && (
                <p className="reply-incomplete" role="note">
                  <AlertIcon size={16} />
                  <span>{t('replyIncomplete')}</span>
                </p>
              )}
              <VerificationNote verification={message.verification} />
            </article>
          ) : (
            <div key={message.id} className="bubble bubble-user">
              <span className="visually-hidden">{t('you')}: </span>
              <p className="bubble-text">{message.content}</p>
            </div>
          ),
        )}

        {isLoading && (
          <div className="bubble bubble-assistant bubble-thinking">
            <span className="thinking-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <p className="bubble-text">{t('thinking')}</p>
          </div>
        )}

        <div ref={bottomRef} />
      </div>
    </main>
  )
}

export default ChatWindow
