import { useEffect, useRef, useState } from 'react'
import { useLanguage } from '../i18n/LanguageContext.jsx'
import { CameraIcon, CloseIcon } from './Icons.jsx'

// The chosen photo above the text box, so the student can compare it with the text
// read from it: [thumbnail] [children: status or review note] [remove].
// Clicking the thumbnail enlarges it.
//   file: the photo as chosen by the student (it never leaves the browser from here)
//   isReading: the remove button also stops the reading
function PhotoPreview({ file, isReading, onRemove, children }) {
  const { t } = useLanguage()
  const imageRef = useRef(null)
  // The file is remembered, not true/false, so a new photo starts small and unbroken.
  const [largeFile, setLargeFile] = useState(null)
  const [brokenFile, setBrokenFile] = useState(null)
  const isLarge = largeFile === file
  const isBroken = brokenFile === file

  // Shows the photo through a temporary address. The address keeps the whole file in
  // memory, so it is released when the photo is removed or replaced.
  useEffect(() => {
    const objectUrl = URL.createObjectURL(file)
    if (imageRef.current) imageRef.current.src = objectUrl
    return () => URL.revokeObjectURL(objectUrl)
  }, [file])

  const removeLabel = t(isReading ? 'photoCancel' : 'photoRemove')

  return (
    <div className={`photo-card${isLarge ? ' photo-card-large' : ''}`}>
      {!isBroken ? (
        <button
          type="button"
          className="photo-thumb"
          aria-expanded={isLarge}
          aria-label={t(isLarge ? 'photoShrink' : 'photoEnlarge')}
          title={t(isLarge ? 'photoShrink' : 'photoEnlarge')}
          onClick={() => setLargeFile(isLarge ? null : file)}
        >
          <img ref={imageRef} alt={t('photoAlt')} onError={() => setBrokenFile(file)} />
        </button>
      ) : (
        <span className="photo-thumb photo-thumb-empty">
          <CameraIcon size={20} />
        </span>
      )}
      <div className="photo-card-text">{children}</div>
      <button
        type="button"
        className="photo-remove"
        aria-label={removeLabel}
        title={removeLabel}
        onClick={onRemove}
      >
        <CloseIcon size={18} />
      </button>
    </div>
  )
}

export default PhotoPreview
