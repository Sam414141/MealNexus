import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Info, Search } from 'lucide-react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from './subscriptionUtils'
import { payWithRazorpay } from './razorpayCheckout'
import CustomerSidebar from './CustomerSidebar'
import CartQuantityControl from './CartQuantityControl'
import MobileCartBar from './MobileCartBar'
import FoodPhoto, { foodPhotoUrl } from './FoodPhoto'
import './customer.css'
import './subscriptions.css'
import './food.css'

const emptyDraft = { cart: {}, method: 'counter', fulfillment: 'dine_in', instructions: '' }

export function FoodCard({ item, children, subscription = false }) {
  const photoStyle = item.category === 'Breads & Sides' ? 'food-side-photo' : subscription ? 'food-visual-thali' : ''
  return <article className="food-card">
    <FoodPhoto source={foodPhotoUrl(item.photo_id)} className={photoStyle} />
    <div className="food-card-body">
      <div className="food-card-meta"><small>{item.category}</small>
        <span className={'payment-status ' + (item.available ? 'active' : 'closed')}>{item.available ? 'Available' : 'Unavailable'}</span></div>
      <h3>{item.name}</h3><p>{item.description}</p>
    </div>
    {!subscription && <div className="food-card-bottom"><b>{rupees(item.price_rupees)}</b>{children}</div>}
  </article>
}

export default function FoodMenu() {
  const navigate = useNavigate()
  const { data, error, setError, handleError, refresh } = usePortalData('/customer/menu')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('All items')
  const [draft, setDraft] = useState(emptyDraft)
  const [busy, setBusy] = useState(false)
  const lastOrderRequest = useRef(null)
  const scope = data ? data.customer.id + ':' + data.today : null
  const { cart, method, fulfillment, instructions } = draft.scope === scope ? draft : emptyDraft
  const [cartInView, setCartInView] = useState(false)
  const [checkoutInView, setCheckoutInView] = useState(false)
  const cartHeading = useRef(null)
  const cartSection = useRef(null)
  const checkoutForm = useRef(null)
  const checkoutButton = useRef(null)
  const items = data?.items || []
  const categories = ['All items', ...new Set(items.map(item => item.category))]
  const visible = items.filter(item => (category === 'All items' || item.category === category) &&
    (item.name + ' ' + item.description).toLowerCase().includes(query.trim().toLowerCase()))
  const byId = new Map(items.map(item => [item.id, item]))
  const cartItems = Object.entries(cart).map(([id, quantity]) => ({ item: byId.get(Number(id)), quantity, id: Number(id) }))
  const validCart = data?.ordering_open && cartItems.length > 0 && cartItems.every(({ item }) => item?.available)
  const total = cartItems.reduce((sum, { item, quantity }) => sum + (item?.price_rupees || 0) * quantity, 0)
  const cartCount = cartItems.reduce((sum, { quantity }) => sum + quantity, 0)
  const checkoutDisabled = busy || !validCart || (method === 'razorpay' && !data?.razorpay_available)
  const cartActionLabel = checkoutInView ? 'Place regular order' : cartInView ? 'Review checkout' : 'View cart & checkout'

  useEffect(() => {
    const cart = cartSection.current
    const submit = checkoutButton.current
    if (!cart || !submit || typeof IntersectionObserver === 'undefined') return
    // Count the submit button as visible only above the fixed mobile cart bar.
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (entry.target === cart) setCartInView(entry.isIntersecting)
        else setCheckoutInView(entry.intersectionRatio >= 0.5)
      }
    }, { rootMargin: '0px 0px -140px 0px', threshold: [0, 0.5] })
    observer.observe(cart)
    observer.observe(submit)
    return () => observer.disconnect()
  }, [data?.published])

  function updateDraft(update) {
    lastOrderRequest.current = null
    setDraft(previous => {
      const current = previous.scope === scope ? previous : emptyDraft
      return { ...current, ...update(current), scope }
    })
  }

  function changeQuantity(id, amount) {
    updateDraft(current => {
      const next = { ...current.cart }
      const quantity = Math.max(0, Math.min(20, (next[id] || 0) + amount))
      if (quantity) next[id] = quantity
      else delete next[id]
      return { cart: next }
    })
  }

  function changeCheckoutField(field, value) {
    updateDraft(() => ({ [field]: value }))
  }

  async function place(event) {
    event.preventDefault()
    if (checkoutDisabled) return
    setBusy(true)
    setError('')
    const payload = {
      service_date: data.today,
      lines: cartItems.map(({ id, quantity }) => ({ food_item_id: id, quantity })),
      expected_total_rupees: total, fulfillment, instructions, payment_method: method,
    }
    const requestKey = JSON.stringify([scope, payload])
    if (lastOrderRequest.current?.key !== requestKey) {
      lastOrderRequest.current = { key: requestKey, id: crypto.randomUUID() }
    }
    try {
      const { data: order } = await api.post('/customer/orders', {
        ...payload, request_id: lastOrderRequest.current.id,
      }, { timeout: 30000 })
      setDraft(emptyDraft)
      lastOrderRequest.current = null
      let notice = order.payment_status === 'paid' ? 'Order payment confirmed.' : 'Order submitted. Complete payment from your history.'
      let noticeTone = order.payment_status === 'paid' ? 'success' : 'info'
      if (order.checkout) {
        try {
          const verified = await payWithRazorpay(order, 'orders')
          if (verified?.payment_status === 'review') {
            notice = 'Payment requires administrator refund review.'
            noticeTone = 'warning'
          } else {
            notice = verified ? 'Test payment confirmed.' : 'Checkout closed. Resume from your order history.'
            noticeTone = verified ? 'success' : 'info'
          }
        } catch {
          notice = 'Payment needs verification. Check your order history before paying again.'
          noticeTone = 'warning'
        }
      }
      navigate('/customer/history', { state: { notice, noticeTone } })
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <main className="portal-loading"><h1>Menu</h1><p role="status">{error || 'Loading menu…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>

  function handleMobileCartAction() {
    if (checkoutInView) {
      if (checkoutForm.current?.requestSubmit) checkoutForm.current.requestSubmit()
      else checkoutForm.current?.scrollIntoView({ block: 'center' })
      return
    }
    const target = cartInView ? checkoutForm.current : cartHeading.current
    target?.focus({ preventScroll: true })
    target?.scrollIntoView({ block: 'start' })
  }

  return <div className="portal subscription-portal"><CustomerSidebar customer={data.customer} />
    <main className={'portal-main food-portal' + (cartCount > 0 ? ' has-cart-bar' : '')}>
      <header className="portal-heading"><div><h1>Menu</h1>
        <p>{formatDate(data.today)} · Service {data.service_time} – {data.service_end} IST</p>
      </div></header>
      {data.subscription_meal && <section className="food-menu-group" aria-labelledby="subscription-meal-heading">
        <div className="food-menu-group-heading"><h2 id="subscription-meal-heading">Today's Subscription Meal</h2>
          <p>{data.subscription_meal.scheduled ? 'Your scheduled lunch is covered by one meal credit.' :
            'You have no subscription lunch scheduled today.'}</p>
        </div>
        <div className="food-grid">{data.subscription_meal.items.map(item => <FoodCard key={item.id} item={item} subscription />)}</div>
      </section>}
      <section className="food-menu-group" aria-labelledby="regular-menu-heading">
        <div className="food-menu-group-heading"><h2 id="regular-menu-heading">Regular Menu</h2>
          <p>Pay separately for dishes ordered here.</p>
        </div>
        {!data.ordering_open && data.published && <div className="food-notice" role="status"><Info size={18} />
          <p>Regular food ordering closed at {data.service_end} IST. Check your history for existing orders.</p>
        </div>}
        {!data.published ? <div><p>Today's regular menu is not published yet.</p>
          <button onClick={refresh}>Refresh menu</button></div> : <>
          <div className="food-filters"><label className="food-search"><Search size={18} /><input aria-label="Search dishes" placeholder="Search dishes..." value={query} onChange={e => setQuery(e.target.value)} /></label>
            <div className="food-categories">{categories.map(value => <button type="button" key={value} aria-pressed={category === value} onClick={() => setCategory(value)}>{value}</button>)}</div></div>
          <div className="food-order-layout">
            <div className="food-grid order-grid">
              {visible.map(item => <FoodCard item={item} key={item.id}>
                <button className="action-primary" type="button" disabled={!data.ordering_open || !item.available || busy || (cart[item.id] || 0) >= 20}
                  onClick={() => changeQuantity(item.id, 1)}>Add to cart</button>
              </FoodCard>)}
              {!visible.length && <p>No matching dishes.</p>}
            </div>
            <section className="food-cart" ref={cartSection}><h2 tabIndex={-1} ref={cartHeading}>Your cart</h2><p>Regular order</p>
              {cartItems.length ? <ul>{cartItems.map(({ id, item, quantity }) => <li key={id}>
                <div className="cart-item-info">
                  <b>{item?.name || 'Unavailable dish'}</b>
                  <small>{item ? rupees(item.price_rupees) + ' × ' + quantity + ' = ' + rupees(item.price_rupees * quantity) : 'Unavailable'}</small>
                </div>
                <CartQuantityControl
                  name={item?.name || 'dish'}
                  quantity={quantity}
                  disabled={busy}
                  canAdd={Boolean(data.ordering_open && item?.available)}
                  onDecrease={() => changeQuantity(id, -1)}
                  onIncrease={() => changeQuantity(id, 1)}
                />
              </li>)}</ul> : <p>Your cart is empty.</p>}
              <form ref={checkoutForm} tabIndex={-1} onSubmit={place}>
                <label>Special instructions<textarea maxLength={300} value={instructions} disabled={busy} onChange={e => changeCheckoutField('instructions', e.target.value)} placeholder="Optional" /></label>
                <label>Fulfillment method<select value={fulfillment} disabled={busy} onChange={e => changeCheckoutField('fulfillment', e.target.value)}>
                  <option value="dine_in">Dine-in at mess hall</option><option value="takeaway">Takeaway at counter</option></select></label>
                <label>Payment method<select value={method} disabled={busy} onChange={e => changeCheckoutField('method', e.target.value)}>
                  <option value="counter">Pay at mess counter</option><option value="razorpay" disabled={!data.razorpay_available}>Razorpay Test Mode</option></select></label>
                <div className="food-total"><b>Total payable</b><strong>{rupees(total)}</strong></div>
                <button ref={checkoutButton} className="action-primary" disabled={checkoutDisabled}>{busy ? 'Processing…' : 'Place regular order'}</button>
                {error && <p className="checkout-error">{error} <button type="button" disabled={busy} onClick={refresh}>Refresh menu</button></p>}
              </form>
            </section>
          </div>
          {cartCount > 0 && <MobileCartBar
            itemCount={cartCount}
            totalRupees={total}
            actionLabel={checkoutInView && busy ? 'Processing…' : cartActionLabel}
            disabled={checkoutInView && checkoutDisabled}
            onAction={handleMobileCartAction}
          />}
        </>}
      </section>
    </main>
  </div>
}
