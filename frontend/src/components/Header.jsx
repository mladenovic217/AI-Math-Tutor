import { useLanguage } from '../i18n/LanguageContext.jsx'
import { SUPPORTED_LANGUAGES } from '../i18n/translations.js'

const STATUS_TEXT_KEYS = {
  checking: 'backendChecking',
  online: 'backendOnline',
  notConfigured: 'backendNotConfigured',
  offline: 'backendOffline',
}

// Wordmark, backend status and the EN | SL language switcher.
function Header({ backendStatus }) {
  const { language, setLanguage, t } = useLanguage()

  return (
    <header className="header">
      <div className="header-inner">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">∑</span>
          <div className="brand-text">
            <h1 className="brand-title">{t('appTitle')}</h1>
            <span className="brand-tagline">{t('appTagline')}</span>
          </div>
        </div>

        <div className="header-right">
          <span className={`status status-${backendStatus}`} role="status">
            <span className="status-dot" aria-hidden="true" />
            <span className="status-text">{t(STATUS_TEXT_KEYS[backendStatus])}</span>
          </span>

          <div className="segmented language-switcher" role="group" aria-label={t('languageLabel')}>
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
      </div>
    </header>
  )
}

export default Header
