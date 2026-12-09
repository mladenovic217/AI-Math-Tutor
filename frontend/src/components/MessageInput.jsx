import { useLanguage } from '../i18n/LanguageContext.jsx'

// Text box for the math problem. Enter sends, Shift+Enter adds a new line.
function MessageInput({ value, onChange, onSend, disabled }) {
  const { t } = useLanguage()

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault() // don't add a new line
      onSend()
    }
  }

  function handleSubmit(event) {
    event.preventDefault() // don't reload the page
    onSend()
  }

  return (
    <form className="input-bar" onSubmit={handleSubmit}>
      <div className="input-row">
        <textarea
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t('inputPlaceholder')}
          aria-label={t('inputPlaceholder')}
          rows={2}
          maxLength={4000}
          disabled={disabled}
        />
        <button type="submit" disabled={disabled || !value.trim()}>
          {t('send')}
        </button>
      </div>
      <p className="input-hint">{t('inputHint')}</p>
    </form>
  )
}

export default MessageInput
