import { useEffect, useState } from 'react'
import { checkHealth, OfflineError, sendChat } from './api.js'
import { useLanguage } from './i18n/LanguageContext.jsx'
import Header from './components/Header.jsx'
import ModeSelector from './components/ModeSelector.jsx'
import ChatWindow from './components/ChatWindow.jsx'
import MessageInput from './components/MessageInput.jsx'
import './App.css'

const HEALTH_CHECK_INTERVAL_MS = 15000

function App() {
  const { language, t } = useLanguage()

  // --- State: the data that changes while the app is running ---
  const [mode, setMode] = useState('direct') // "direct" | "socratic"
  const [messages, setMessages] = useState([]) // [{ role, content }]
  const [draft, setDraft] = useState('') // text currently in the input box
  const [isLoading, setIsLoading] = useState(false)
  const [errorKey, setErrorKey] = useState(null) // translation key of the error
  const [backendStatus, setBackendStatus] = useState('checking') // "checking" | "online" | "offline"

  // Check the backend when the page opens, then every 15 seconds.
  useEffect(() => {
    const updateStatus = async () => {
      setBackendStatus((await checkHealth()) ? 'online' : 'offline')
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

  async function handleSend() {
    const text = draft.trim()
    if (!text || isLoading) return

    const newMessages = [...messages, { role: 'user', content: text }]
    setMessages(newMessages) // show the student's message immediately
    setDraft('')
    setErrorKey(null)
    setIsLoading(true)

    try {
      const reply = await sendChat({ mode, uiLanguage: language, messages: newMessages })
      setMessages([...newMessages, { role: 'assistant', content: reply }])
      setBackendStatus('online')
    } catch (error) {
      // Undo: remove the unsent message and put the text back in the input box.
      setMessages(messages)
      setDraft(text)
      if (error instanceof OfflineError) {
        setBackendStatus('offline')
        setErrorKey('errorOffline')
      } else {
        setErrorKey('errorGeneric')
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="app">
      <Header backendStatus={backendStatus} />
      <ModeSelector
        mode={mode}
        onModeChange={handleModeChange}
        onNewProblem={startNewConversation}
        disabled={isLoading}
      />
      <ChatWindow messages={messages} isLoading={isLoading} />
      {errorKey && (
        <div className="error-banner" role="alert">
          {t(errorKey)}
        </div>
      )}
      <MessageInput
        value={draft}
        onChange={setDraft}
        onSend={handleSend}
        disabled={isLoading}
      />
    </div>
  )
}

export default App
