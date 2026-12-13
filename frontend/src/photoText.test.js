import { describe, expect, it } from 'vitest'
import { appendPhotoText, findUnreadable } from './photoText.js'

describe('findUnreadable', () => {
  it.each([
    ['2x + [?] = 7', { start: 5, end: 8 }],
    ['[?]x = [?]', { start: 0, end: 3 }],
    ['x = [ ? ]', { start: 4, end: 9 }],
    ['x = [??]', { start: 4, end: 8 }],
  ])('finds the first mark in %s', (text, expected) => {
    expect(findUnreadable(text)).toEqual(expected)
  })

  it.each(['', '2x + 3 = 7', 'What is x?', '[1, 2]', 'x ∈ [0, 5]?', '(?)'])('finds none in "%s"', (text) => {
    expect(findUnreadable(text)).toBeNull()
  })
})

describe('appendPhotoText', () => {
  it('fills an empty box', () => {
    expect(appendPhotoText('  \n', '2x = 8')).toBe('2x = 8')
  })

  it('keeps existing text unchanged and adds the photo text on a new line', () => {
    expect(appendPhotoText('a) 3x = 9\n\n', 'b) 2x = 8')).toBe('a) 3x = 9\nb) 2x = 8')
  })
})
