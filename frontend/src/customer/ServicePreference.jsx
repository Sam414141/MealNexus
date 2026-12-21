import { Link } from 'react-router-dom'
import { serviceModeLabels } from './subscriptionUtils'

export default function ServicePreference({ value, onChange, delivery, disabled = false }) {
  return <>
    <fieldset className="checkout-options" disabled={disabled}>
      <legend className="visually-hidden">Service preference</legend>
      {Object.entries(serviceModeLabels).map(([mode, label]) => <label key={mode} className={mode === value ? 'option-selected' : ''}>
        <input type="radio" name="service" value={mode} checked={mode === value}
          disabled={mode === 'tiffin' && !delivery?.eligible} onChange={() => onChange(mode)} />{label}
      </label>)}
    </fieldset>
    {!disabled && !delivery?.eligible && <p>{delivery?.reason || 'Tiffin delivery requires an eligible address.'} <Link to="/customer/profile">Manage delivery address</Link></p>}
    {!disabled && value === 'tiffin' && delivery?.eligible && <p>Free demo delivery to {delivery.address}. <Link to="/customer/profile">Change address</Link></p>}
  </>
}
