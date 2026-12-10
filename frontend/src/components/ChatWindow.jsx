import { useEffect, useRef } from 'react'
import { useLanguage } from '../i18n/LanguageContext.jsx'
import MathMarkdown from './MathMarkdown.jsx'

// Shows the welcome message, the chat bubbles and the "Thinking…" indicator.
function ChatWindow({ messages, isLoading }) {
  const { t } = useLanguage()
  const bottomRef = useRef(null)

  // Scroll to the newest message whenever the list changes.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  return (
    <main className="chat" aria-live="polite">
      {messages.length === 0 && !isLoading && (
        <div className="welcome">
          <h2>{t('welcomeTitle')}</h2>
          <p>{t('welcomeText')}</p>
          <p className="welcome-example">{t('welcomeExample')}</p>
        </div>
      )}

      {messages.map((message, index) => (
        <div key={index} className={`bubble bubble-${message.role}`}>
          <span className="bubble-author">
            {message.role === 'user' ? t('you') : t('tutor')}
          </span>
          {message.role === 'assistant' ? (
            // Tutor replies: Markdown + LaTeX. User messages stay plain text.
            <div className="bubble-text bubble-markdown">
              <MathMarkdown text={message.content} />
            </div>
          ) : (
            <p className="bubble-text">{message.content}</p>
          )}
        </div>
      ))}

      {isLoading && (
        <div className="bubble bubble-assistant bubble-thinking">
          <span className="bubble-author">{t('tutor')}</span>
          <p className="bubble-text">{t('thinking')}</p>
        </div>
      )}

      <div ref={bottomRef} />
    </main>
  )
}

export default ChatWindow
