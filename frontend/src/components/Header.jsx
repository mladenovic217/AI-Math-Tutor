import { useLanguage } from '../i18n/LanguageContext.jsx'
import { SUPPORTED_LANGUAGES } from '../i18n/translations.js'

const STATUS_TEXT_KEYS = {
  checking: 'backendChecking',
  online: 'backendOnline',
  notConfigured: 'backendNotConfigured',
  offline: 'backendOffline',
}

// Title, backend status dot and the EN | SL language switcher.
function Header({ backendStatus }) {
  const { language, setLanguage, t } = useLanguage()

  return (
    <header className="header">
      <h1 className="header-title">
        <span className="header-logo" aria-hidden="true">∑</span>
        {t('appTitle')}
      </h1>

      <div className="header-right">
        <span className={`status status-${backendStatus}`}>
          <span className="status-dot" aria-hidden="true" />
          {t(STATUS_TEXT_KEYS[backendStatus])}
        </span>

        <div className="language-switcher" role="group" aria-label={t('languageLabel')}>
          {SUPPORTED_LANGUAGES.map((code) => (
            <button
              key={code}
              type="button"
              className={code === language ? 'active' : ''}
              aria-pressed={code === language}
              onClick={() => setLanguage(code)}
            >
              {code.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
    </header>
  )
}

export default Header
