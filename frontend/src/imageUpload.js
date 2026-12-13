// Image input: prepares a photo of a problem for POST /api/transcribe.
//
// Every photo is redrawn on a canvas and saved again as JPEG before upload:
// - it becomes small (at most MAX_IMAGE_SIDE_PX on its longest side), so the
//   request is fast and far below the backend limit, even for 12 MP phone photos;
// - metadata such as the GPS location in a phone photo's EXIF data is dropped,
//   because only the pixels are redrawn.

// Types the file picker offers and this file accepts (backend/schemas.py).
export const ACCEPTED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp']
// Largest photo the student may choose (before resizing). Phone photos are 2–8 MB.
export const MAX_SOURCE_IMAGE_BYTES = 20 * 1024 * 1024
// Largest image sent to the backend; must not exceed MAX_IMAGE_BYTES in backend/schemas.py.
export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024
// Longest side after resizing: enough to read handwriting on a full page.
export const MAX_IMAGE_SIDE_PX = 1600
// JPEG qualities tried in order until the image is small enough.
const JPEG_QUALITIES = [0.85, 0.7, 0.55]

// A photo that cannot be used. code: "unsupported_type" | "too_large" | "unreadable".
export class ImageInputError extends Error {
  constructor(code) {
    super(`Image cannot be used: ${code}`)
    this.code = code
  }
}

// Width and height that fit within maxSide, keeping the proportions. Never enlarges.
export function scaledSize(width, height, maxSide = MAX_IMAGE_SIDE_PX) {
  const longest = Math.max(width, height)
  if (longest <= maxSide) return { width, height }
  const scale = maxSide / longest
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  }
}

// Throws ImageInputError if the chosen file cannot be used at all.
export function checkImageFile(file) {
  if (!file || !ACCEPTED_IMAGE_TYPES.includes(file.type)) throw new ImageInputError('unsupported_type')
  if (file.size === 0) throw new ImageInputError('unreadable')
  if (file.size > MAX_SOURCE_IMAGE_BYTES) throw new ImageInputError('too_large')
}

// Base64 text of a Blob (no "data:" prefix), as the backend expects.
export async function blobToBase64(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ''
  const CHUNK = 0x8000 // String.fromCharCode cannot take millions of arguments at once
  for (let i = 0; i < bytes.length; i += CHUNK) {
    binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK))
  }
  return btoa(binary)
}

// Redraws the photo as a JPEG Blob of at most maxSide pixels on its longest side.
// createImageBitmap applies the photo's EXIF orientation, so it is upright.
async function encodeJpeg(file, quality, maxSide = MAX_IMAGE_SIDE_PX) {
  let bitmap
  try {
    bitmap = await createImageBitmap(file)
  } catch {
    throw new ImageInputError('unreadable')
  }
  try {
    const { width, height } = scaledSize(bitmap.width, bitmap.height, maxSide)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d')
    if (!context) throw new ImageInputError('unreadable')
    context.fillStyle = '#ffffff' // transparent PNG areas become white, not black
    context.fillRect(0, 0, width, height)
    context.drawImage(bitmap, 0, 0, width, height)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
    if (!blob) throw new ImageInputError('unreadable')
    return blob
  } finally {
    bitmap.close?.()
  }
}

// Returns { imageBase64, mimeType } ready for transcribeImage(), or throws ImageInputError.
// encode can be replaced in tests (jsdom has no canvas).
export async function prepareImage(file, { encode = encodeJpeg } = {}) {
  checkImageFile(file)
  for (const quality of JPEG_QUALITIES) {
    let blob
    try {
      blob = await encode(file, quality)
    } catch (error) {
      // A canvas or decoding failure means the browser cannot read this photo.
      throw error instanceof ImageInputError ? error : new ImageInputError('unreadable')
    }
    if (blob.size <= MAX_UPLOAD_BYTES) {
      return { imageBase64: await blobToBase64(blob), mimeType: 'image/jpeg' }
    }
  }
  throw new ImageInputError('too_large')
}
