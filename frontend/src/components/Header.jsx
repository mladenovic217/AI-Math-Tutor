import { useLanguage } from '../i18n/LanguageContext.jsx'
import { SUPPORTED_LANGUAGES } from '../i18n/translations.js'

const STATUS_TEXT_KEYS = {
  checking: 'backendChecking',
  online: 'backendOnline',
  notConfigured: 'backendNotConfigured',
  offline: 'backendOffline',
}

// Wordmark (also the Home button), backend status and the EN | SL language switcher.
// onHome: returns to the welcome screen, exactly like "New problem".
function Header({ backendStatus, onHome, disabled = false }) {
  const { language, setLanguage, t } = useLanguage()

  return (
    <header className="header">
      <div className="header-inner">
        {/* The button is inside the h1, so the page keeps its heading for screen readers. */}
        <h1 className="brand-heading">
          <button
            type="button"
            className="brand"
            onClick={onHome}
            disabled={disabled}
            aria-label={`${t('appTitle')} – ${t('home')}`}
            title={t('home')}
          >
            <span className="brand-mark" aria-hidden="true">∑</span>
            <span className="brand-text">
              <span className="brand-title">{t('appTitle')}</span>
              <span className="brand-tagline">{t('appTagline')}</span>
            </span>
          </button>
        </h1>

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
