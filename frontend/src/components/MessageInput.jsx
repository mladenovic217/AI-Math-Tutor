import { useEffect, useLayoutEffect, useRef } from 'react'
import { MAX_STUDENT_MESSAGE_CHARS } from '../conversation.js'
import { useLanguage } from '../i18n/LanguageContext.jsx'
import { ACCEPTED_IMAGE_TYPES } from '../imageUpload.js'
import { AlertIcon, CameraIcon, SendIcon } from './Icons.jsx'
import PhotoPreview from './PhotoPreview.jsx'

const MAX_TEXTAREA_HEIGHT_PX = 180

// The message composer. Enter sends, Shift+Enter adds a new line.
// Layout: [text box] [photo] [send].
//
// Image input: the photo button opens the camera or the file picker. The problem
// read from the photo is put into the text box (by App), where the student checks
// and corrects it; nothing is sent until they press Send.
//   inputRef: gives App access to the text box (to move the cursor there)
//   readingPhoto: the photo (File) being read, or null
//   photoReview: { file, incomplete } while the text from a photo waits to be checked, else null
//   hasUnreadable: the text has a "[?]" mark, a symbol that could not be read in a photo
//   isConfirmingUnreadable: the student pressed Send with such a mark in the text; now
//     they can correct it or choose "Send anyway" (onSendUnreadable)
function MessageInput({
  inputRef,
  value,
  onChange,
  onSend,
  onSendUnreadable,
  onPhotoSelect,
  onPhotoRemove,
  disabled,
  readingPhoto = null,
  photoReview = null,
  hasUnreadable = false,
  isConfirmingUnreadable = false,
  mode,
  hasConversation,
}) {
  const { t } = useLanguage()
  const ownRef = useRef(null)
  const textareaRef = inputRef ?? ownRef
  const fileInputRef = useRef(null)
  const wasDisabled = useRef(disabled)

  const shownPhoto = readingPhoto ?? photoReview?.file ?? null

  // In a Socratic conversation the student answers the tutor's question.
  const placeholder =
    mode === 'socratic' && hasConversation ? t('inputPlaceholderAnswer') : t('inputPlaceholder')

  // Grow with the text, up to a limit (then the box scrolls).
  useLayoutEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`
  }, [value, textareaRef])

  // When a reply has arrived (the box is enabled again), put the cursor back in it.
  useEffect(() => {
    if (wasDisabled.current && !disabled) textareaRef.current?.focus()
    wasDisabled.current = disabled
  }, [disabled, textareaRef])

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

  function handleFileChange(event) {
    const file = event.target.files?.[0]
    event.target.value = '' // choosing the same photo again must work too
    if (file) onPhotoSelect(file)
  }

  return (
    <div className="composer-bar">
      {shownPhoto && (
        <PhotoPreview file={shownPhoto} isReading={readingPhoto !== null} onRemove={onPhotoRemove}>
          {readingPhoto ? (
            <p className="photo-status" role="status">
              <span className="thinking-dots" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
              <span>{t('photoReading')}</span>
            </p>
          ) : (
            // Without text there is nothing to check; the photo stays to type from.
            value.trim() && (
              <p className="photo-status photo-review" role="status">
                {t('photoReview')}
                {photoReview.incomplete && ` ${t('photoReviewIncomplete')}`}
              </p>
            )
          )}
        </PhotoPreview>
      )}
      {hasUnreadable && !disabled && (
        // key: a new element, so screen readers announce the question after Send.
        <div
          key={isConfirmingUnreadable ? 'confirm' : 'warning'}
          className="unreadable-warning"
          role={isConfirmingUnreadable ? 'alert' : 'status'}
        >
          <AlertIcon size={18} />
          <span>{t(isConfirmingUnreadable ? 'unreadableConfirm' : 'unreadableWarning')}</span>
          {isConfirmingUnreadable && (
            <button type="button" className="send-anyway" onClick={onSendUnreadable}>
              {t('sendAnyway')}
            </button>
          )}
        </div>
      )}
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
          maxLength={MAX_STUDENT_MESSAGE_CHARS}
          disabled={disabled}
        />
        <div className="composer-actions">
          {onPhotoSelect && (
            <>
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_IMAGE_TYPES.join(',')}
                className="visually-hidden"
                tabIndex={-1}
                aria-hidden="true"
                onChange={handleFileChange}
                data-testid="photo-file-input"
              />
              <button
                type="button"
                className="photo-button"
                disabled={disabled}
                aria-label={t('addPhoto')}
                title={`${t('addPhoto')}. ${t('photoPrivacy')}`}
                onClick={() => fileInputRef.current?.click()}
              >
                <CameraIcon size={19} />
              </button>
            </>
          )}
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
