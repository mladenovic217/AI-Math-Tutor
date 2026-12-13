import { describe, expect, it } from 'vitest'
import { SUPPORTED_LANGUAGES, translations } from './translations.js'

describe('translations', () => {
  it('has the same keys in every language', () => {
    const englishKeys = Object.keys(translations.en).sort()
    for (const language of SUPPORTED_LANGUAGES) {
      expect(Object.keys(translations[language]).sort()).toEqual(englishKeys)
    }
  })

  it('has no empty text', () => {
    for (const language of SUPPORTED_LANGUAGES) {
      for (const [key, value] of Object.entries(translations[language])) {
        if (typeof value === 'string') expect(value.trim(), `${language}.${key}`).not.toBe('')
      }
    }
  })
})
