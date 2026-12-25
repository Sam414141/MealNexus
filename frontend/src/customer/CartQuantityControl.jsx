export default function CartQuantityControl({
  name = 'dish',
  quantity,
  disabled = false,
  canAdd = true,
  max = 20,
  onDecrease,
  onIncrease,
}) {
  return <div className="cart-quantity" role="group" aria-label={'Quantity for ' + name}>
    <button
      type="button"
      className="cart-qty-button"
      aria-label={'Remove one ' + name}
      disabled={disabled || quantity <= 0}
      onClick={onDecrease}
    >
      <span aria-hidden="true">−</span>
    </button>
    <span className="cart-qty-value" aria-live="polite">{quantity}</span>
    <button
      type="button"
      className="cart-qty-button"
      aria-label={'Add one ' + name}
      disabled={disabled || !canAdd || quantity >= max}
      onClick={onIncrease}
    >
      <span aria-hidden="true">+</span>
    </button>
  </div>
}
