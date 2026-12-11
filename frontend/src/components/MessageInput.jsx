import { useEffect, useLayoutEffect, useRef } from 'react'
import { useLanguage } from '../i18n/LanguageContext.jsx'
import { SendIcon } from './Icons.jsx'

const MAX_TEXTAREA_HEIGHT_PX = 180

// The message composer. Enter sends, Shift+Enter adds a new line.
// Layout: [text box] [actions]. Future photo / voice buttons go into
// .composer-actions next to Send; the CSS already lays them out in a row.
function MessageInput({ value, onChange, onSend, disabled, mode, hasConversation }) {
  const { t } = useLanguage()
  const textareaRef = useRef(null)
  const wasDisabled = useRef(disabled)

  // In a Socratic conversation the student answers the tutor's question.
  const placeholder =
    mode === 'socratic' && hasConversation ? t('inputPlaceholderAnswer') : t('inputPlaceholder')

  // Grow with the text, up to a limit (then the box scrolls).
  useLayoutEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`
  }, [value])

  // When a reply has arrived (the box is enabled again), put the cursor back in it.
  useEffect(() => {
    if (wasDisabled.current && !disabled) textareaRef.current?.focus()
    wasDisabled.current = disabled
  }, [disabled])

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault() // don't add a new line
      onSend()
    }
  }

  function handleSubmit(event) {
    event.preventDefault() // don't reload the page
    onSend()
  }

  return (
    <div className="composer-bar">
      <form className="composer" onSubmit={handleSubmit}>
        <label htmlFor="message-input" className="visually-hidden">
          {t('inputLabel')}
        </label>
        <textarea
          id="message-input"
          ref={textareaRef}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={1}
          maxLength={4000}
          disabled={disabled}
        />
        <div className="composer-actions">
          <button
            type="submit"
            className="send-button"
            disabled={disabled || !value.trim()}
            aria-label={t('send')}
          >
            <span className="send-button-text" aria-hidden="true">
              {t('send')}
            </span>
            <SendIcon size={17} />
          </button>
        </div>
      </form>
      <p className="composer-hint">
        <span className="composer-hint-keys">{t('inputHint')} · </span>
        {t('aiDisclaimer')}
      </p>
    </div>
  )
}

export default MessageInput
