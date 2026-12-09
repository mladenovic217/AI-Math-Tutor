import { createContext, useContext, useEffect, useState } from 'react'
import { DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, translations } from './translations.js'

const STORAGE_KEY = 'ai-math-tutor-language'

// Read the saved choice from the browser; fall back to English.
function getInitialLanguage() {
  const saved = localStorage.getItem(STORAGE_KEY)
  return SUPPORTED_LANGUAGES.includes(saved) ? saved : DEFAULT_LANGUAGE
}

// A "context" shares a value with every component inside the provider,
// so we don't have to pass the language through each component by hand.
const LanguageContext = createContext(null)

export function LanguageProvider({ children }) {
  const [language, setLanguage] = useState(getInitialLanguage)

  // Whenever the language changes: remember it and update <html lang="...">.
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, language)
    document.documentElement.lang = language
  }, [language])

  // t("send") -> "Send" or "Pošlji". Falls back to English, then to the key itself.
  const t = (key) => translations[language][key] ?? translations.en[key] ?? key

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  )
}

// Shortcut hook: const { language, setLanguage, t } = useLanguage()
// (The comment below silences a dev-only "fast refresh" lint warning about
// exporting a hook from the same file as a component. It is safe here.)
// eslint-disable-next-line react-refresh/only-export-components
export function useLanguage() {
  return useContext(LanguageContext)
}
