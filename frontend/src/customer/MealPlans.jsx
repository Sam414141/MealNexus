import { useState } from 'react'
import { useToastMessage, useToastState } from '../feedback/ToastProvider'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { CalendarCheck, CalendarClock, Check, Clock3, Info, Monitor } from 'lucide-react'
import CustomerSidebar from './CustomerSidebar'
import useMealPlans from './useMealPlans'
import { formatDate, rupees, serviceModeLabels, statusLabels } from './subscriptionUtils'
import { api, authError, redirectForbidden } from '../api/client'
import { payWithRazorpay } from './razorpayCheckout'
import './subscriptions.css'

const descriptions = {
  starter: 'Ideal for short stays or flexible weekday schedules.',
  standard: 'Balanced monthly lunch plan for regular dine-in.',
  extended: 'Best per-meal value for regular semester members.',
}

export default function MealPlans() {
  const { data, error, refresh } = useMealPlans()
  const navigate = useNavigate()
  const location = useLocation()
  const showNotice = useToastMessage('success', location.state?.notice || '', location.state?.noticeTone || 'success')
  const [paymentError, setPaymentError] = useToastState()
  const [busy, setBusy] = useState(false)

  async function resumePayment(item) {
    setBusy(true)
    setPaymentError('')
    try {
      const { data: result } = await api.post('/customer/subscriptions/' + item.id + '/resume-payment', {}, { timeout: 60000 })
      const verified = result.checkout ? await payWithRazorpay(result) : result
      if (verified?.confirmed_at) showNotice('Test payment confirmed.')
      else if (verified?.status === 'payment_review') setPaymentError('Payment captured. Contact the mess administrator to review the payment request.')
      else if (result.checkout) showNotice('Checkout closed. You can resume payment later.', 'info')
      else showNotice('Payment window has closed. Any captured payment will be reconciled when you check again.', 'warning')
    } catch (err) {
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) redirectForbidden(navigate)
      else setPaymentError(authError(err))
    } finally {
      setBusy(false)
      refresh()
    }
  }
  if (!data) return <main className="portal-loading">
    <h1>Meal Subscription Plans</h1><p role="status">{error || 'Loading meal plans…'}</p>
  </main>

  const active = data.subscriptions.find(item => item.status === 'active' ||
    (item.status === 'refund_pending' && item.starts_on <= data.today && item.ends_on >= data.today))
  return (
    <div className="portal subscription-portal">
      <CustomerSidebar customer={data.customer} />
      <main className="portal-main">
        <div>
          <h1>Meal Subscription Plans</h1>
          <p>Prepaid lunch subscriptions for Annapurna Mess, Kothrud. Select a start date before payment. Activation follows payment confirmation.</p>
        </div>
        <div className="subscription-banner">
          <Info size={20} aria-hidden="true" />
          <p>{active?.status === 'refund_pending' ? 'Your plan is on refund hold. A new plan can be purchased after settlement.' : active ? <>
            Your <b>{active.plan_name}</b> is active for {active.credits} lunch credits and expires on <b>{formatDate(active.ends_on)}</b>.
            You can purchase another plan after it expires.
          </> : 'Choose a meal plan to get started.'}</p>
          {active && (active.status === 'refund_pending' ? <Link to="/customer/purchase-history">View purchase history</Link> : <Link to="/customer/dashboard">View active plan</Link>)}
        </div>
        <div className="plan-grid">
          {Object.entries(data.plans).map(([key, plan]) => (
            <article key={key} className={'plan-card' + (key === 'standard' ? ' plan-featured' : '')}>
              <div className="plan-intro">
                {key === 'standard' && <span className="plan-badge">Most Popular</span>}
                <h2>{plan.name}</h2>
                <p>{descriptions[key] || "Prepaid lunch credits with fixed validity."}</p>
              </div>
              <div className="plan-price"><strong>{rupees(plan.price_rupees)}</strong>
                <span>{rupees(plan.price_rupees / plan.credits)} / lunch</span>
              </div>
              <dl className="plan-facts">
                <div><dt>Lunches</dt><dd>{plan.credits} credits</dd></div>
                <div><dt>Validity</dt><dd>{plan.days} days</dd></div>
              </dl>
              <ul className="plan-benefits">
                <li><Check size={16} />{plan.credits} lunch credits valid for {plan.days} calendar days</li>
                <li><Check size={16} />Choose your preferred activation date</li>
                <li><Check size={16} />Fixed duration from activation</li>
              </ul>
              <div className="plan-action">
                {active ? <button type="button" className="action-outline" disabled>Active plan exists</button> :
                  <Link className={key === 'standard' ? 'action-primary' : 'action-outline'} to={'/customer/checkout/' + key}>Subscribe</Link>}
              </div>
            </article>
          ))}
        </div>
        <section className="plan-rules">
          <h2>Plan Rules &amp; Benefits</h2>
          <div className="rules-grid">
            <div><CalendarCheck size={20} /><div><b>Start Date &amp; Fixed Validity</b><p>Choose when the confirmed plan begins. Validity starts on that date.</p></div></div>
            <div><Clock3 size={20} /><div><b>Cancellation Cutoff</b><p>Skip by the displayed cutoff, normally two hours before lunch, to preserve your credit.</p></div></div>
            <div><CalendarClock size={20} /><div><b>Meal Scheduling</b><p>Meals are scheduled on a rolling seven-day window in Meal Calendar.</p></div></div>
            <div><Monitor size={20} /><div><b>Renewal Without Top-Ups</b><p>Purchase a new plan after your active plan expires, without overlapping confirmed dates.</p></div></div>
          </div>
        </section>
        <section className="subscription-history">
          <h2>My subscriptions</h2>
          {(error || paymentError) && <p className="checkout-error">{paymentError || error}</p>}
          {data.subscriptions.length === 0 ? <p>No subscriptions yet.</p> :
            <ul className="subscription-list">
              {data.subscriptions.map(item => <li key={item.id}>
                <div><b>{item.plan_name}</b><p>{formatDate(item.starts_on)} – {formatDate(item.ends_on)} · {rupees(item.price_rupees)} · {serviceModeLabels[item.default_service_mode]} · {item.payment_method === 'razorpay' ? 'Razorpay (Test)' : 'Counter'}</p></div>
                <div>
                  <span className={'payment-status ' + item.status}>{statusLabels[item.status]}</span>
                </div>
              </li>)}
            </ul>}
        </section>
        {!!data.payment_requests?.length && <section className="subscription-history">
          <h2>Payment requests</h2>
          <p>A subscription is created after payment is confirmed.</p>
          <ul className="subscription-list">{data.payment_requests.map(item => <li key={item.id}>
            <div><b>{item.plan_name}</b><p>{formatDate(item.starts_on)} – {formatDate(item.ends_on)} · {rupees(item.price_rupees)} · {serviceModeLabels[item.default_service_mode]} · {item.payment_method === 'razorpay' ? 'Razorpay (Test)' : 'Counter'}</p></div>
            <div><span className={'payment-status ' + item.status}>{statusLabels[item.status]}</span>
              {item.payment_method === 'razorpay' && !['payment_review', 'refunded'].includes(item.status) &&
                <button type="button" disabled={busy} onClick={() => resumePayment(item)}>
                  {active || item.status === 'payment_window_closed' ? 'Check payment status' : 'Resume / check payment'}
                </button>}
            </div>
          </li>)}</ul>
        </section>}
      </main>
    </div>
  )
}
