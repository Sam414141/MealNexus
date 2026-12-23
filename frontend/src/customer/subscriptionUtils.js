export const rupees = amount => new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
}).format(amount)

export function addDays(value, days) {
  const date = new Date(value + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + days)
  return Number.isFinite(date.valueOf()) ? date.toISOString().slice(0, 10) : ''
}

export function formatDate(value) {
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(value + 'T00:00:00Z'))
}

export const statusLabels = {
  active: 'Active',
  scheduled: 'Confirmed · Activation pending',
  expired: 'Expired',
  pending_payment: 'Pending payment',
  payment_window_closed: 'Payment window closed',
  payment_review: 'Payment requires review',
  refund_pending: 'Refund approved · awaiting settlement',
  refunded: 'Refunded',
}

export const mealLabels = {
  scheduled: 'Scheduled', available: 'Upcoming', skipped: 'Skipped',
  charged: 'Credit used', reversed: 'Credit restored', unavailable: 'Unavailable',
  awaiting_charge: 'Cutoff passed',
}

export const serviceModeLabels = { dine_in: 'Dine-in', takeaway: 'Takeaway', tiffin: 'Tiffin Delivery' }

export function conflictingSubscription(subscriptions, start, end) {
  return subscriptions.find(item =>
    !['expired', 'refunded'].includes(item.status) &&
    item.starts_on <= end && item.ends_on >= start
  )
}
