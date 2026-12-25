import { useState } from 'react'
import { Utensils } from 'lucide-react'
import { api } from '../api/client'

export function foodPhotoUrl(photoId) {
  return photoId ? api.getUri({ url: '/menu/photos/' + photoId }) : ''
}

export default function FoodPhoto({ source, className = '', iconSize = 32 }) {
  const [failed, setFailed] = useState('')
  const [portrait, setPortrait] = useState('')
  const hasPhoto = Boolean(source && source !== failed)
  const classes = [
    'food-visual',
    className,
    !hasPhoto ? 'food-photo-missing' : '',
    hasPhoto && portrait === source ? 'food-photo-portrait' : '',
  ].filter(Boolean).join(' ')

  function handleLoad(event) {
    const { naturalWidth, naturalHeight } = event.currentTarget
    if (naturalHeight > naturalWidth) setPortrait(source)
    else if (portrait === source) setPortrait('')
  }

  return <div className={classes}>
    {hasPhoto
      ? <img src={source} alt="" loading="lazy" onLoad={handleLoad} onError={() => setFailed(source)} />
      : <Utensils aria-hidden="true" size={iconSize} />}
  </div>
}
