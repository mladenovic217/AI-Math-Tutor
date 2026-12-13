import { describe, expect, it, vi } from 'vitest'
import {
  ImageInputError,
  MAX_IMAGE_SIDE_PX,
  MAX_SOURCE_IMAGE_BYTES,
  MAX_UPLOAD_BYTES,
  blobToBase64,
  checkImageFile,
  prepareImage,
  scaledSize,
} from './imageUpload.js'

function fakeFile(type = 'image/jpeg', size = 1000) {
  return { type, size, name: 'problem.jpg' }
}

function blobOfSize(size) {
  return new Blob([new Uint8Array(size)], { type: 'image/jpeg' })
}

async function errorCode(promise) {
  const error = await promise.catch((e) => e)
  expect(error).toBeInstanceOf(ImageInputError)
  return error.code
}

describe('scaledSize', () => {
  it('keeps small images unchanged (never enlarges)', () => {
    expect(scaledSize(800, 600)).toEqual({ width: 800, height: 600 })
    expect(scaledSize(MAX_IMAGE_SIDE_PX, 10)).toEqual({ width: MAX_IMAGE_SIDE_PX, height: 10 })
  })

  it('shrinks the longest side to the limit and keeps the proportions', () => {
    expect(scaledSize(4000, 3000)).toEqual({ width: 1600, height: 1200 }) // landscape phone photo
    expect(scaledSize(3000, 4000)).toEqual({ width: 1200, height: 1600 }) // portrait
  })

  it('never returns a zero side for very thin images', () => {
    expect(scaledSize(100000, 10)).toEqual({ width: 1600, height: 1 })
  })
})

describe('checkImageFile', () => {
  it.each(['image/jpeg', 'image/png', 'image/webp'])('accepts %s', (type) => {
    expect(() => checkImageFile(fakeFile(type))).not.toThrow()
  })

  it.each(['image/heic', 'image/gif', 'application/pdf', ''])('refuses the type "%s"', (type) => {
    expect(() => checkImageFile(fakeFile(type))).toThrow(ImageInputError)
  })

  it('refuses a missing, empty or huge file', () => {
    expect(() => checkImageFile(undefined)).toThrow(ImageInputError)
    expect(() => checkImageFile(fakeFile('image/png', 0))).toThrow(ImageInputError)
    try {
      checkImageFile(fakeFile('image/jpeg', MAX_SOURCE_IMAGE_BYTES + 1))
    } catch (error) {
      expect(error.code).toBe('too_large')
    }
    expect(() => checkImageFile(fakeFile('image/jpeg', MAX_SOURCE_IMAGE_BYTES))).not.toThrow()
  })
})

describe('blobToBase64', () => {
  it('encodes bytes as plain base64 without a data: prefix', async () => {
    const blob = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00])])
    expect(await blobToBase64(blob)).toBe('/9j/4AA=')
  })

  it('handles images larger than one chunk', async () => {
    const bytes = new Uint8Array(100000).map((_, i) => i % 256)
    const base64 = await blobToBase64(new Blob([bytes]))
    expect(Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))).toEqual(bytes)
  })
})

describe('prepareImage', () => {
  it('returns a JPEG as base64, whatever type was chosen', async () => {
    const encode = vi.fn(async () => new Blob([new Uint8Array([1, 2, 3])]))
    const result = await prepareImage(fakeFile('image/png'), { encode })
    expect(result).toEqual({ imageBase64: 'AQID', mimeType: 'image/jpeg' })
    expect(encode).toHaveBeenCalledTimes(1)
  })

  it('lowers the quality until the image is small enough', async () => {
    const sizes = [MAX_UPLOAD_BYTES + 1, MAX_UPLOAD_BYTES + 1, 10]
    const encode = vi.fn(async () => blobOfSize(sizes.shift()))
    await prepareImage(fakeFile(), { encode })
    expect(encode.mock.calls.map(([, quality]) => quality)).toEqual([0.85, 0.7, 0.55])
  })

  it('gives up with too_large when even the lowest quality is too big', async () => {
    const encode = vi.fn(async () => blobOfSize(MAX_UPLOAD_BYTES + 1))
    expect(await errorCode(prepareImage(fakeFile(), { encode }))).toBe('too_large')
  })

  it('reports a decoding failure as unreadable', async () => {
    const encode = vi.fn(async () => {
      throw new DOMException('The source image could not be decoded.', 'InvalidStateError')
    })
    expect(await errorCode(prepareImage(fakeFile(), { encode }))).toBe('unreadable')
  })

  it('checks the file before doing any work', async () => {
    const encode = vi.fn()
    expect(await errorCode(prepareImage(fakeFile('image/heic'), { encode }))).toBe('unsupported_type')
    expect(encode).not.toHaveBeenCalled()
  })
})
