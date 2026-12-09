import { useLanguage } from '../i18n/LanguageContext.jsx'

const MODES = [
  { id: 'direct', labelKey: 'modeDirect', hintKey: 'modeDirectHint' },
  { id: 'socratic', labelKey: 'modeSocratic', hintKey: 'modeSocraticHint' },
]

// Direct / Socratic buttons and the "New problem" button.
function ModeSelector({ mode, onModeChange, onNewProblem, disabled }) {
  const { t } = useLanguage()
  const activeMode = MODES.find((m) => m.id === mode)

  return (
    <div className="mode-bar">
      <div className="mode-buttons" role="group" aria-label={t('modeLabel')}>
        {MODES.map((m) => (
          <button
            key={m.id}
            type="button"
            className={m.id === mode ? 'active' : ''}
            aria-pressed={m.id === mode}
            disabled={disabled}
            onClick={() => onModeChange(m.id)}
          >
            {t(m.labelKey)}
          </button>
        ))}
      </div>
      <p className="mode-hint">{t(activeMode.hintKey)}</p>
      <button type="button" className="new-problem" disabled={disabled} onClick={onNewProblem}>
        ↺ {t('newProblem')}
      </button>
    </div>
  )
}

export default ModeSelector
