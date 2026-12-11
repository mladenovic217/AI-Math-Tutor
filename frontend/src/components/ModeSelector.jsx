import { useLanguage } from '../i18n/LanguageContext.jsx'
import { PlusIcon, QuestionIcon, StepsIcon } from './Icons.jsx'

const MODES = [
  { id: 'direct', labelKey: 'modeDirect', hintKey: 'modeDirectHint', Icon: StepsIcon },
  { id: 'socratic', labelKey: 'modeSocratic', hintKey: 'modeSocraticHint', Icon: QuestionIcon },
]

// Direct / Socratic choice and the "New problem" button.
// Each mode has its own color (navy / sage), also when it is not selected.
function ModeSelector({ mode, onModeChange, onNewProblem, disabled }) {
  const { t } = useLanguage()

  return (
    <div className="mode-bar">
      <div className="mode-bar-inner">
        <div className="mode-switch" role="group" aria-label={t('modeLabel')}>
          {MODES.map(({ id, labelKey, hintKey, Icon }) => (
            <button
              key={id}
              type="button"
              className={`mode-option mode-option-${id}${id === mode ? ' active' : ''}`}
              aria-pressed={id === mode}
              disabled={disabled}
              onClick={() => onModeChange(id)}
            >
              <span className="mode-option-icon">
                <Icon size={18} />
              </span>
              <span className="mode-option-text">
                <span className="mode-option-label">{t(labelKey)}</span>
                <span className="mode-option-hint">{t(hintKey)}</span>
              </span>
            </button>
          ))}
        </div>

        <button
          type="button"
          className="new-problem"
          disabled={disabled}
          onClick={onNewProblem}
          aria-label={t('newProblem')}
          title={t('newProblem')}
        >
          <PlusIcon size={16} />
          <span className="new-problem-text" aria-hidden="true">
            {t('newProblem')}
          </span>
        </button>
      </div>
    </div>
  )
}

export default ModeSelector
