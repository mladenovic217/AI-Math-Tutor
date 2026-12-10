// All user interface text, in English (default) and Slovenian.
// Components never contain text directly: they call t("key") instead.
export const translations = {
  en: {
    appTitle: 'AI Math Tutor',
    backendOnline: 'Online',
    backendOffline: 'Offline',
    backendNotConfigured: 'AI not configured',
    backendChecking: 'Connecting…',
    languageLabel: 'Interface language',
    modeLabel: 'Tutoring mode',
    modeDirect: 'Direct solution',
    modeSocratic: 'Socratic mode',
    modeDirectHint: 'Shows the full solution step by step.',
    modeSocraticHint: 'Guides you with questions and hints.',
    newProblem: 'New problem',
    welcomeTitle: 'Hi! What are we solving today?',
    welcomeText:
      'Type a math problem below and choose a mode. You can write in English or Slovenian.',
    welcomeExample: 'Example: Solve 2x + 3 = 7',
    you: 'You',
    tutor: 'Tutor',
    thinking: 'Thinking…',
    inputPlaceholder: 'Type your math problem…',
    inputHint: 'Enter to send · Shift+Enter for a new line',
    send: 'Send',
    errorOffline:
      'Cannot reach the server. Make sure the backend is running and try again.',
    errorGeneric: 'Something went wrong. Please try again.',
    errorNotConfigured:
      'The AI tutor is not set up on the server yet. Please ask the administrator to configure it.',
    errorRateLimited:
      'The tutor is receiving too many requests right now. Please wait a minute and try again.',
    errorTimeout:
      'The tutor took too long to answer. Please try again, or ask a shorter question.',
    errorUnavailable: 'The AI tutor is temporarily unavailable. Please try again in a moment.',
    errorInvalidResponse:
      'The tutor could not answer this question. Please try rephrasing it.',
  },
  sl: {
    appTitle: 'AI Math Tutor',
    backendOnline: 'Povezano',
    backendOffline: 'Ni povezave',
    backendNotConfigured: 'UI ni nastavljena',
    backendChecking: 'Povezujem …',
    languageLabel: 'Jezik vmesnika',
    modeLabel: 'Način učenja',
    modeDirect: 'Neposredna rešitev',
    modeSocratic: 'Sokratski način',
    modeDirectHint: 'Prikaže celotno rešitev po korakih.',
    modeSocraticHint: 'Vodi te z vprašanji in namigi.',
    newProblem: 'Nova naloga',
    welcomeTitle: 'Živjo! Kaj bomo rešili danes?',
    welcomeText:
      'Spodaj vpiši matematično nalogo in izberi način. Pišeš lahko v slovenščini ali angleščini.',
    welcomeExample: 'Primer: Reši 2x + 3 = 7',
    you: 'Ti',
    tutor: 'Inštruktor',
    thinking: 'Razmišljam …',
    inputPlaceholder: 'Vpiši matematično nalogo …',
    inputHint: 'Enter za pošiljanje · Shift+Enter za novo vrstico',
    send: 'Pošlji',
    errorOffline:
      'Strežnik ni dosegljiv. Preveri, ali backend teče, in poskusi znova.',
    errorGeneric: 'Prišlo je do napake. Poskusi znova.',
    errorNotConfigured:
      'Inštruktor z umetno inteligenco na strežniku še ni nastavljen. Prosi skrbnika, naj ga nastavi.',
    errorRateLimited:
      'Inštruktor trenutno prejema preveč zahtev. Počakaj minuto in poskusi znova.',
    errorTimeout:
      'Inštruktor je za odgovor potreboval predolgo. Poskusi znova ali postavi krajše vprašanje.',
    errorUnavailable: 'Inštruktor z umetno inteligenco trenutno ni na voljo. Poskusi znova čez trenutek.',
    errorInvalidResponse:
      'Inštruktor na to vprašanje ni mogel odgovoriti. Poskusi ga zastaviti drugače.',
  },
}

export const SUPPORTED_LANGUAGES = ['en', 'sl']
export const DEFAULT_LANGUAGE = 'en'
