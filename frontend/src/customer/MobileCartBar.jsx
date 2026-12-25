import { ShoppingBag } from 'lucide-react'
import { rupees } from './subscriptionUtils'

export default function MobileCartBar({
  itemCount,
  totalRupees,
  actionLabel = 'View cart & checkout',
  disabled = false,
  onAction,
}) {
  const itemText = itemCount + ' ' + (itemCount === 1 ? 'item' : 'items')

  return <div className="food-cart-bar" role="region" aria-label="Cart total and checkout">
    <div className="food-cart-bar-summary" aria-live="polite">
      <small className="food-cart-bar-label">Order total · {itemText}</small>
      <strong>{rupees(totalRupees)}</strong>
    </div>
    <button
      className="action-primary"
      type="button"
      disabled={disabled}
      onClick={onAction}
    >
      <ShoppingBag size={18} aria-hidden="true" />
      {actionLabel}
    </button>
  </div>
}
