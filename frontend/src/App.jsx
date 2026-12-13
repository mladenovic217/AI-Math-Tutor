import { useEffect, useRef, useState } from 'react'
import { ApiError, checkHealth, OfflineError, sendChat, TimeoutError, transcribeImage } from './api.js'
import { createMessage, MAX_STUDENT_MESSAGE_CHARS } from './conversation.js'
import { ImageInputError, prepareImage } from './imageUpload.js'
import { appendPhotoText, findUnreadable } from './photoText.js'
import { useLanguage } from './i18n/LanguageContext.jsx'
import Header from './components/Header.jsx'
import ModeSelector from './components/ModeSelector.jsx'
import ChatWindow from './components/ChatWindow.jsx'
import MessageInput from './components/MessageInput.jsx'
import { AlertIcon } from './components/Icons.jsx'
import './App.css'

const HEALTH_CHECK_INTERVAL_MS = 15000

// Backend error code (see backend/main.py) -> translation key of the message.
const ERROR_MESSAGE_KEYS = {
  ai_not_configured: 'errorNotConfigured',
  ai_auth_failed: 'errorNotConfigured',
  rate_limited: 'errorRateLimited',
  ai_timeout: 'errorTimeout',
  ai_unavailable: 'errorUnavailable',
  invalid_ai_response: 'errorInvalidResponse',
  message_too_long: 'errorMessageTooLong',
  conversation_too_long: 'errorConversationTooLong',
  invalid_request: 'errorInvalidRequest',
  // Image input (POST /api/transcribe)
  no_math_found: 'errorNoMathFound',
  invalid_image: 'errorImageInvalid',
  image_too_large: 'errorImageTooLarge',
  image_not_supported: 'errorImageNotSupported',
}

// Photo that the browser itself refused (imageUpload.js) -> translation key.
const IMAGE_INPUT_ERROR_KEYS = {
  unsupported_type: 'errorImageType',
  too_large: 'errorImageTooLarge',
  unreadable: 'errorImageInvalid',
}

// The general messages talk about the tutor's answer; for a photo these fit better.
const PHOTO_MESSAGE_KEYS = {
  errorTimeout: 'errorPhotoTimeout',
  errorInvalidResponse: 'errorImageInvalid',
  errorInvalidRequest: 'errorImageInvalid',
}

// Error codes meaning the AI cannot work until the server is set up correctly.
const NOT_CONFIGURED_CODES = ['ai_not_configured', 'ai_auth_failed']

function App() {
  const { language, t } = useLanguage()

  // --- State: the data that changes while the app is running ---
  const [mode, setMode] = useState('direct') // "direct" | "socratic"
  // [{ id, role, content, incomplete?, verification? }]
  const [messages, setMessages] = useState([])
  // true: a blank chat was opened from a topic card, so an empty conversation shows
  // the chat instead of the welcome screen.
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [draft, setDraft] = useState('') // text currently in the input box
  const [isLoading, setIsLoading] = useState(false)
  // The photo being read (a File), or null.
  const [readingPhoto, setReadingPhoto] = useState(null)
  const readingController = useRef(null) // cancels that reading
  // { file, incomplete }: a photo whose text is in the input box to be checked, or null.
  const [photoReview, setPhotoReview] = useState(null)
  // true: the student pressed Send while the text still has an unreadable "[?]" mark.
  const [isConfirmingUnreadable, setIsConfirmingUnreadable] = useState(false)
  const isBusy = isLoading || readingPhoto !== null
  const inputRef = useRef(null) // the message text box
  const [errorKey, setErrorKey] = useState(null) // translation key of the error
  // "checking" | "online" | "notConfigured" (server reachable, AI not set up) | "offline"
  const [backendStatus, setBackendStatus] = useState('checking')

  // Check the backend when the page opens, then every 15 seconds.
  useEffect(() => {
    const updateStatus = async () => {
      const { online, aiConfigured } = await checkHealth()
      if (!online) setBackendStatus('offline')
      else setBackendStatus(aiConfigured ? 'online' : 'notConfigured')
    }
    updateStatus()
    const timer = setInterval(updateStatus, HEALTH_CHECK_INTERVAL_MS)
    return () => clearInterval(timer) // stop the timer if App is removed
  }, [])

  // Clears everything and returns to the welcome screen.
  function startNewConversation() {
    setIsChatOpen(false)
    setMessages([])
    setDraft('')
    setErrorKey(null)
    setPhotoReview(null)
    setIsConfirmingUnreadable(false)
  }

  // A topic card on the welcome screen: leaves it and opens a blank chat, ready to
  // type in. The example on the card is never sent.
  function handleTopicSelect() {
    startNewConversation()
    setIsChatOpen(true)
    inputRef.current?.focus()
  }

  // Shows the right message for a failed request and updates the status badge.
  // replacementKeys: messages to show instead of the general ones (PHOTO_MESSAGE_KEYS).
  function showError(error, replacementKeys = {}) {
    let key = 'errorGeneric'
    if (error instanceof OfflineError) {
      setBackendStatus('offline')
      key = 'errorOffline'
    } else if (error instanceof TimeoutError) {
      key = 'errorTimeout'
    } else if (error instanceof ImageInputError) {
      key = IMAGE_INPUT_ERROR_KEYS[error.code] ?? 'errorImageInvalid'
    } else if (error instanceof ApiError) {
      if (NOT_CONFIGURED_CODES.includes(error.code)) setBackendStatus('notConfigured')
      key = ERROR_MESSAGE_KEYS[error.code] ?? 'errorGeneric'
    }
    setErrorKey(replacementKeys[key] ?? key)
  }

  // Switching mode starts a new conversation, so tutoring styles never mix.
  function handleModeChange(newMode) {
    if (newMode === mode) return
    setMode(newMode)
    startNewConversation()
    // In a blank chat nothing has been sent yet: stay there, only the mode changes.
    setIsChatOpen(isChatOpen && messages.length === 0)
  }

  // Sends the text in the input box. If a photo left a "[?]" in it, the student is
  // asked first; sendUnreadable: true means they chose to send it anyway.
  async function handleSend({ sendUnreadable = false } = {}) {
    const text = draft.trim()
    if (!text || isBusy) return
    // Only possible with photo text (the box itself stops typing at the limit).
    if (text.length > MAX_STUDENT_MESSAGE_CHARS) {
      setErrorKey('errorMessageTooLong')
      return
    }
    const unreadable = findUnreadable(draft)
    if (unreadable && !sendUnreadable) {
      setIsConfirmingUnreadable(true)
      // Select the mark, so typing replaces it.
      inputRef.current?.focus()
      inputRef.current?.setSelectionRange(unreadable.start, unreadable.end)
      return
    }

    const newMessages = [...messages, createMessage('user', text)]
    setMessages(newMessages) // show the student's message immediately
    setDraft('')
    setPhotoReview(null) // the student has checked the text by sending it
    setIsConfirmingUnreadable(false)
    setErrorKey(null)
    setIsLoading(true)

    try {
      const { reply, incomplete, verification } = await sendChat({
        mode,
        uiLanguage: language,
        messages: newMessages,
      })
      const extra = {}
      if (incomplete) extra.incomplete = true
      if (verification) extra.verification = verification
      setMessages([...newMessages, createMessage('assistant', reply, extra)])
      setBackendStatus('online')
    } catch (error) {
      // Undo: remove the unsent message and put the text (and its photo) back.
      setMessages(messages)
      setDraft(text)
      setPhotoReview(photoReview)
      showError(error)
    } finally {
      setIsLoading(false)
    }
  }

  function handleDraftChange(text) {
    setDraft(text)
    setIsConfirmingUnreadable(false) // ask again about the new text
  }

  // Image input: photo -> text in the input box -> the student checks it -> Send.
  // The photo itself is never part of the conversation sent to the tutor.
  //
  // No photo action deletes text: a new photo's text goes after what is in the box,
  // and removing a photo leaves the text. If a new photo fails or is cancelled, the
  // earlier photo (photoReview) is still there to check its text against.
  async function handlePhotoSelect(file) {
    if (isBusy) return
    const controller = new AbortController()
    const { signal } = controller
    readingController.current = controller
    setErrorKey(null)
    setReadingPhoto(file)
    try {
      const image = await prepareImage(file)
      if (signal.aborted) return
      const { text, incomplete } = await transcribeImage(image, { signal })
      if (signal.aborted) return // a late result of a cancelled reading is dropped
      setDraft((current) => appendPhotoText(current, text))
      setIsConfirmingUnreadable(false)
      // Text of an earlier photo that may have a missing part is still in the box.
      setPhotoReview((earlier) => ({ file, incomplete: incomplete || earlier?.incomplete === true }))
      setBackendStatus('online')
    } catch (error) {
      if (!signal.aborted) showError(error, PHOTO_MESSAGE_KEYS)
    } finally {
      // After a cancel, another photo may already be being read: leave it alone.
      if (!signal.aborted) setReadingPhoto(null)
    }
  }

  // The remove button of the photo: stops a reading, or removes a photo already read.
  function handlePhotoRemove() {
    if (readingPhoto) {
      readingController.current?.abort()
      setReadingPhoto(null)
    } else {
      setPhotoReview(null)
      inputRef.current?.focus() // the button is gone; the text is still there to edit
    }
  }

  return (
    // mode-direct / mode-socratic sets the accent color (navy / sage) for the whole app.
    <div className={`app mode-${mode}`}>
      <Header backendStatus={backendStatus} onHome={startNewConversation} disabled={isBusy} />
      <ModeSelector
        mode={mode}
        onModeChange={handleModeChange}
        onNewProblem={startNewConversation}
        disabled={isBusy}
      />
      <ChatWindow
        messages={messages}
        isLoading={isLoading}
        mode={mode}
        isChatOpen={isChatOpen}
        onTopicSelect={handleTopicSelect}
        disabled={isBusy}
      />
      {errorKey && (
        <div className="error-banner" role="alert">
          <AlertIcon size={18} />
          <span>{t(errorKey)}</span>
        </div>
      )}
      <MessageInput
        inputRef={inputRef}
        value={draft}
        onChange={handleDraftChange}
        onSend={() => handleSend()}
        onSendUnreadable={() => handleSend({ sendUnreadable: true })}
        onPhotoSelect={handlePhotoSelect}
        onPhotoRemove={handlePhotoRemove}
        disabled={isBusy}
        readingPhoto={readingPhoto}
        photoReview={photoReview}
        hasUnreadable={findUnreadable(draft) !== null}
        isConfirmingUnreadable={isConfirmingUnreadable}
        mode={mode}
        hasConversation={messages.length > 0}
      />
    </div>
  )
}

export default App
