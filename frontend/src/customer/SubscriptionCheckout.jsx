import { useEffect, useState } from 'react'
import { useToast, useToastState } from '../feedback/ToastProvider'
import { ArrowLeft, AlertTriangle } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, authError, redirectForbidden } from '../api/client'
import useMealPlans from './useMealPlans'
import { addDays, conflictingSubscription, formatDate, rupees, serviceModeLabels } from './subscriptionUtils'
import ServicePreference from './ServicePreference'
import { payWithRazorpay } from './razorpayCheckout'
import './subscriptions.css'

function CheckoutForm({ data, planKey, plan }) {
  const navigate = useNavigate()
  const { notify } = useToast()
  const [start, setStart] = useState(data.today)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useToastState()
  const [method, setMethod] = useState(data.razorpay_available ? 'razorpay' : 'counter')
  const [serviceMode, setServiceMode] = useState('dine_in')
  const serviceUnavailable = serviceMode === 'tiffin' && !data.delivery?.eligible
  const end = addDays(start, plan.days - 1)
  const conflict = end && conflictingSubscription(data.subscriptions, start, end)
  const conflictId = conflict?.id
  useEffect(() => {
    if (conflictId) notify('The selected dates overlap a confirmed subscription.', 'warning')
  }, [conflictId, notify])

  async function submit(event) {
    event.preventDefault()
    if (busy || conflict || !end || start < data.today || serviceUnavailable) return
    setBusy(true)
    setError('')
    try {
      const { data: subscription } = await api.post('/customer/subscriptions', {
        plan: planKey, starts_on: start, payment_method: method, expected_version: plan.version, service_mode: serviceMode,
      }, { timeout: 30000 })
      if (method === 'counter') {
        navigate('/customer/plans', { replace: true, state: { notice: 'Counter payment request submitted.' } })
        return
      }
      try {
        const verified = subscription.checkout ? await payWithRazorpay(subscription) : subscription
        navigate('/customer/plans', { replace: true, state: { notice: verified?.confirmed_at
          ? 'Test payment confirmed.' : verified?.status === 'payment_review'
          ? 'Payment captured. Contact the mess administrator to review the payment request.'
          : 'Checkout closed. Resume payment from your payment requests.',
          noticeTone: verified?.confirmed_at ? 'success' : verified?.status === 'payment_review' ? 'warning' : 'info' } })
      } catch {
        navigate('/customer/plans', { replace: true, state: { notice: 'Payment could not be verified. Check its status in your payment requests before retrying.', noticeTone: 'warning' } })
      }
    } catch (err) {
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) redirectForbidden(navigate)
      else setError(authError(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="checkout-grid" onSubmit={submit}>
      <div className="checkout-fields">
        <section className="checkout-card">
          <h2>1. Select Activation Start Date</h2>
          <label className="checkout-date">Preferred Start Date
            <input type="date" min={data.today} max={addDays('9999-12-31', -plan.days)} value={start} required disabled={busy}
              onChange={event => { setStart(event.target.value); setError('') }} />
          </label>
          <p>Subscription activates on your selected date after payment confirmation.</p>
          {conflict && <div className="checkout-warning">
            <AlertTriangle size={20} aria-hidden="true" />
            <div><b>Activation date conflicts with an existing subscription.</b>
              <p>{conflict.plan_name} reserves dates through {formatDate(conflict.ends_on)}. Choose a start date on or after {formatDate(addDays(conflict.ends_on, 1))} and outside any other reserved period.</p></div>
          </div>}
        </section>
        <section className="checkout-card">
          <div className="checkout-section-heading"><h2>2. Default Service Preference</h2></div>
          <ServicePreference value={serviceMode} onChange={setServiceMode} delivery={data.delivery} disabled={busy} />
          <p>Each lunch uses one credit. Change the preference for an individual meal before its two-hour cutoff.</p>
        </section>
        <section className="checkout-card">
          <h2>3. Payment Method</h2>
          <fieldset className="checkout-options payment-options" disabled={busy}>
            <legend className="visually-hidden">Payment method</legend>
            <label className={method === 'razorpay' ? 'option-selected' : ''}>
              <input type="radio" name="payment" checked={method === 'razorpay'} disabled={!data.razorpay_available}
                onChange={() => setMethod('razorpay')} />Razorpay Test Mode
            </label>
            <label className={method === 'counter' ? 'option-selected' : ''}>
              <input type="radio" name="payment" checked={method === 'counter'} onChange={() => setMethod('counter')} />Pay at Mess Counter
            </label>
          </fieldset>
          <p>{method === 'razorpay'
            ? 'Use the available simulated payment methods in Razorpay checkout. No real money is charged.'
            : 'Your subscription is created after an administrator confirms receipt at the mess counter.'}</p>
          {!data.razorpay_available && <p>Razorpay Test Mode is currently unavailable.</p>}
        </section>
      </div>
      <section className="checkout-card checkout-summary">
        <h2>Plan Summary</h2>
        <dl>
          <div><dt>Selected Plan</dt><dd>{plan.name}</dd></div>
          <div><dt>Meal Credits</dt><dd>{plan.credits} lunches</dd></div>
          <div><dt>Validity</dt><dd>{plan.days} calendar days</dd></div>
          <div><dt>Calculated Expiry</dt><dd>{end ? formatDate(end) : '—'}</dd></div>
          <div><dt>Default service</dt><dd>{serviceModeLabels[serviceMode]}</dd></div>
          {serviceMode === 'tiffin' && <div><dt>Demo delivery</dt><dd>Free</dd></div>}
        </dl>
        <div className="checkout-payment-bar">
          <div className="checkout-total"><b>Total Payable</b><strong>{rupees(plan.price_rupees)}</strong></div>
          <button className="action-primary" disabled={busy || !!conflict || !end || start < data.today || serviceUnavailable}>
            {busy ? 'Processing…' : method === 'razorpay' ? 'Pay with Razorpay (Test)' : 'Confirm counter payment request'}
          </button>
        </div>
        {error && <p className="checkout-error">{error}</p>}
        <p>Skipping eligible meals does not extend this plan’s fixed validity.</p>
      </section>
    </form>
  )
}

export default function SubscriptionCheckout() {
  const { planKey } = useParams()
  const { notify } = useToast()
  const { data, error } = useMealPlans()
  const plan = data?.plans[planKey]
  const active = data?.subscriptions.find(item => item.status === 'active' ||
    (item.status === 'refund_pending' && item.starts_on <= data.today && item.ends_on >= data.today))
  const activeId = active?.id
  const unavailable = !!data && !plan && !active
  useEffect(() => {
    if (activeId) notify('You already have an active subscription.', 'warning')
    else if (unavailable) notify('This meal plan is unavailable.', 'warning')
  }, [activeId, unavailable, notify])
  return (
    <div className="checkout-page">
      <header className="checkout-header"><Link className="checkout-back" aria-label="Back to meal plans" to="/customer/plans"><ArrowLeft size={20} /></Link>
        <div><h1>Subscription Checkout</h1><p>{data?.customer.full_name ? data.customer.full_name + ' · ' : ''}Annapurna Mess, Kothrud</p></div>
      </header>
      <main className="checkout-main">
        {!data ? <p role="status">{error || 'Loading plan…'}</p> : active
          ? active.status === 'refund_pending' ? <p>Your subscription is on refund hold. <Link to="/customer/purchase-history">View purchase history</Link></p>
            : <p>You already have an active subscription through {formatDate(active.ends_on)}. You can purchase another after it expires. <Link to="/customer/dashboard">View active plan</Link></p> : plan
          ? <CheckoutForm key={planKey} data={data} planKey={planKey} plan={plan} />
          : <p>This meal plan is unavailable. <Link to="/customer/plans">View meal plans</Link></p>}
      </main>
    </div>
  )
}
