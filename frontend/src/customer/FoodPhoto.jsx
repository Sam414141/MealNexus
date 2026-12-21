import { useState } from 'react'
import { Utensils } from 'lucide-react'
import { api } from '../api/client'

export function foodPhotoUrl(photoId) {
  return photoId ? api.getUri({ url: '/menu/photos/' + photoId }) : ''
}

export default function FoodPhoto({ source, className = '', iconSize = 32 }) {
  const [failed, setFailed] = useState('')
  return <div className={'food-visual ' + className}>
    {source && source !== failed
      ? <img src={source} alt="" loading="lazy" onError={() => setFailed(source)} />
      : <Utensils aria-hidden="true" size={iconSize} />}
  </div>
}
