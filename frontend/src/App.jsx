import { useEffect, useState } from 'react'
import { ApiError, checkHealth, OfflineError, sendChat, TimeoutError } from './api.js'
import { createMessage } from './conversation.js'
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
}

// Error codes meaning the AI cannot work until the server is set up correctly.
const NOT_CONFIGURED_CODES = ['ai_not_configured', 'ai_auth_failed']

function App() {
  const { language, t } = useLanguage()

  // --- State: the data that changes while the app is running ---
  const [mode, setMode] = useState('direct') // "direct" | "socratic"
  const [messages, setMessages] = useState([]) // [{ id, role, content, incomplete? }]
  const [draft, setDraft] = useState('') // text currently in the input box
  const [isLoading, setIsLoading] = useState(false)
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

  function startNewConversation() {
    setMessages([])
    setDraft('')
    setErrorKey(null)
  }

  // Switching mode starts a new conversation, so tutoring styles never mix.
  function handleModeChange(newMode) {
    if (newMode === mode) return
    setMode(newMode)
    startNewConversation()
  }

  // Sends the text in the input box, or `problemText` when given
  // (a clicked example problem on the welcome screen).
  async function handleSend(problemText) {
    const fromExample = typeof problemText === 'string'
    const text = (fromExample ? problemText : draft).trim()
    if (!text || isLoading) return

    const newMessages = [...messages, createMessage('user', text)]
    setMessages(newMessages) // show the student's message immediately
    if (!fromExample) setDraft('') // an example leaves the student's own draft alone
    setErrorKey(null)
    setIsLoading(true)

    try {
      const { reply, incomplete } = await sendChat({ mode, uiLanguage: language, messages: newMessages })
      setMessages([...newMessages, createMessage('assistant', reply, incomplete ? { incomplete } : {})])
      setBackendStatus('online')
    } catch (error) {
      // Undo: remove the unsent message and put the text back in the input box.
      setMessages(messages)
      setDraft(text)
      if (error instanceof OfflineError) {
        setBackendStatus('offline')
        setErrorKey('errorOffline')
      } else if (error instanceof TimeoutError) {
        setErrorKey('errorTimeout')
      } else if (error instanceof ApiError) {
        if (NOT_CONFIGURED_CODES.includes(error.code)) setBackendStatus('notConfigured')
        setErrorKey(ERROR_MESSAGE_KEYS[error.code] ?? 'errorGeneric')
      } else {
        setErrorKey('errorGeneric')
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    // mode-direct / mode-socratic sets the accent color (navy / sage) for the whole app.
    <div className={`app mode-${mode}`}>
      <Header backendStatus={backendStatus} />
      <ModeSelector
        mode={mode}
        onModeChange={handleModeChange}
        onNewProblem={startNewConversation}
        disabled={isLoading}
      />
      <ChatWindow
        messages={messages}
        isLoading={isLoading}
        mode={mode}
        onExampleSelect={handleSend}
      />
      {errorKey && (
        <div className="error-banner" role="alert">
          <AlertIcon size={18} />
          <span>{t(errorKey)}</span>
        </div>
      )}
      <MessageInput
        value={draft}
        onChange={setDraft}
        onSend={handleSend}
        disabled={isLoading}
        mode={mode}
        hasConversation={messages.length > 0}
      />
    </div>
  )
}

export default App
