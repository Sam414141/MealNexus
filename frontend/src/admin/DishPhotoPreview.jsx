import { useState } from 'react'
import { ImagePlus, RotateCcw, Trash2 } from 'lucide-react'
import FoodPhoto from '../customer/FoodPhoto'
import { rupees } from '../customer/subscriptionUtils'

const STATUS_COPY = {
  saved: { label: 'Saved photo', note: 'Matches the current customer-facing crop.' },
  new: { label: 'New photo (unsaved)', note: 'Save this dish and publish or republish to show it to customers.' },
  replaced: { label: 'Replacement ready (unsaved)', note: 'Save this dish and publish or republish to update the photo.' },
  removed: { label: 'Removed (unsaved)', note: 'Customers will see the placeholder icon after you save and republish.' },
  empty: { label: 'No photo', note: 'Optional. Customers see a clean placeholder icon until you upload a photo.' },
}

const FRAMING_NOTES = {
  portrait: 'Portrait photo detected: shown full and centered (not cropped) on customer menus.',
  landscape: 'Landscape photo detected: fills the 16:10 desktop and 4:3 mobile frames; keep the dish centered.',
  square: 'Square photo detected: fills both customer frames with centered cropping.',
  error: 'This photo preview could not load. Replace or remove it before publishing.',
}

export default function DishPhotoPreview({
  source,
  name = '',
  category = 'Thali',
  priceRupees = '',
  subscriptionLunch = false,
  status = 'empty',
  busy = false,
  onReplace,
  onRemove,
  onUndo,
}) {
  const [detected, setDetected] = useState({ source: '', orientation: '' })
  const info = STATUS_COPY[status] || STATUS_COPY.empty
  const visualClass = subscriptionLunch ? 'food-visual-thali' : ''
  const dishTitle = name.trim() || 'Untitled dish'
  const numericPrice = Number(priceRupees)
  const priceLabel = numericPrice > 0 ? rupees(numericPrice) : '₹—'
  const isSide = category === 'Breads & Sides'
  const badgeTone = status === 'removed' ? 'closed' : status === 'new' || status === 'replaced' ? 'pending' : 'active'
  const orientation = source && detected.source === source ? detected.orientation : ''
  const framingNote = isSide && (orientation === 'landscape' || orientation === 'square')
    ? 'Daily Menu shows the full add-on photo. Order Food cards use a centered crop.'
    : FRAMING_NOTES[orientation]

  function handleOrientation(photoSource, nextOrientation) {
    setDetected(current => current.source === photoSource && current.orientation === nextOrientation
      ? current
      : { source: photoSource, orientation: nextOrientation })
  }

  return <div className="dish-preview-panel">
    <div className="dish-preview-head">
      <div>
        <strong>Customer-facing crop preview</strong>
        <p role="status">{info.note}</p>
      </div>
      <span className={'payment-status ' + badgeTone}>{info.label}</span>
    </div>

    <div className="dish-preview-grid">
      <figure className="dish-crop-card">
        <figcaption>Desktop menu card (16:10)</figcaption>
        <div className="dish-crop-sample">
          <FoodPhoto
            source={source}
            className={['dish-crop-desktop', visualClass].filter(Boolean).join(' ')}
            onOrientation={handleOrientation}
          />
          <div className="dish-crop-meta">
            <small>{subscriptionLunch ? 'Subscription lunch' : category}</small>
            <b>{dishTitle}</b>
            <span>{subscriptionLunch && numericPrice > 0 ? '1 credit · ' + priceLabel + ' regular' : priceLabel}</span>
          </div>
        </div>
      </figure>

      <figure className="dish-crop-card">
        <figcaption>{isSide ? 'Daily Menu add-on (4:3)' : 'Mobile menu crop (4:3)'}</figcaption>
        <FoodPhoto source={source} className={['dish-crop-mobile', isSide && 'dish-crop-addon', visualClass].filter(Boolean).join(' ')} iconSize={28} />
        <p className="dish-crop-hint">
          {source
            ? (isSide ? 'The full photo stays visible in the Daily Menu add-on tile.' : 'Used on Order Food and phone/tablet screens up to 850px.')
            : 'Compact placeholder keeps dish names, prices, and Add to cart visible on phones.'}
        </p>
      </figure>
    </div>

    {framingNote && <p className={'dish-framing-note' + (orientation === 'error' ? ' is-error' : '')} role="status">{framingNote}</p>}

    {(onReplace || onRemove || onUndo) && <div className="dish-preview-actions">
      {onReplace && <button type="button" className="action-outline" disabled={busy} onClick={onReplace}>
        <ImagePlus size={16} aria-hidden="true" />
        {source ? 'Replace photo' : 'Choose photo'}
      </button>}
      {source && onRemove && <button type="button" className="action-outline dish-photo-remove" disabled={busy} onClick={onRemove}>
        <Trash2 size={16} aria-hidden="true" />
        Remove photo
      </button>}
      {onUndo && <button type="button" className="action-outline" disabled={busy} onClick={onUndo}>
        <RotateCcw size={16} aria-hidden="true" />
        Restore saved photo
      </button>}
    </div>}
  </div>
}
