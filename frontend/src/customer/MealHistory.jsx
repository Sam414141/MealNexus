import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { useLocation } from 'react-router-dom'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { addDays, formatDate, mealLabels, rupees, serviceModeLabels } from './subscriptionUtils'
import { payWithRazorpay } from './razorpayCheckout'
import CustomerSidebar from './CustomerSidebar'
import './food.css'
import './customer.css'
import './subscriptions.css'

export default function MealHistory() {
  const location = useLocation()
  const { data, error, setError, handleError, refresh } = usePortalData('/customer/history')
  const [range, setRange] = useState('30')
  const [status, setStatus] = useState('all')
  const showNotice = useToastMessage('success', location.state?.notice || '', location.state?.noticeTone || 'success')
  const [busy, setBusy] = useState(null)
  const earliest = data && range !== 'all' ? addDays(data.today, -Number(range) + 1) : ''
  const meals = data?.meals.filter(row => (!earliest || row.date >= earliest) && (status === 'all' || row.status === status)) || []
  const orders = data?.orders.filter(row => !earliest || row.service_date >= earliest) || []

  async function resume(order) {
    setBusy(order.id)
    setError('')
    try {
      const { data: resumed } = await api.post('/customer/orders/' + order.id + '/resume-payment', {}, { timeout: 45000 })
      if (resumed.payment_status === 'paid') showNotice('Payment confirmed.')
      else if (resumed.checkout) {
        const result = await payWithRazorpay(resumed, 'orders')
        showNotice(result ? 'Test payment confirmed.' : 'Checkout closed.', result ? 'success' : 'info')
      } else showNotice('The service date has passed. Payment status is pending review.', 'warning')
      refresh()
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(null)
    }
  }

  if (!data) return <main className="portal-loading"><h1>Meal &amp; Order History</h1><p role="status">{error || 'Loading history…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>

  return <div className="portal subscription-portal"><CustomerSidebar customer={data.customer} />
    <main className="portal-main food-portal"><header><h1>Meal &amp; Order History</h1>
      <p>Subscription credit activity, corrections and regular food orders.</p></header>
      <section className="food-history-filters"><label>Meal status<select value={status} onChange={e => setStatus(e.target.value)}>
        <option value="all">All records</option>{Object.entries(mealLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label>Date range<select value={range} onChange={e => setRange(e.target.value)}><option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option><option value="all">All dates</option></select></label></section>
      <section><h2>Subscription lunch ledger</h2>{meals.length ? <div className="payment-table-wrap">
        <table className="payment-table"><thead><tr><th>Date &amp; reference</th><th>Meal status</th><th>Credit charge</th><th>Attendance / handover</th><th>Correction outcome</th></tr></thead>
          <tbody>{meals.map(row => <tr key={row.id}><td>{formatDate(row.date)} · MN-{row.id}</td><td>{mealLabels[row.status]}<small>{serviceModeLabels[row.service_mode]}</small></td>
            <td>{row.credit_delta === -1 ? '−1 credit' : row.corrected ? '0 net' : '0'}</td>
            <td>{row.attendance_verified_at ? 'Verified' : row.handover_status?.replaceAll('_', ' ') || '—'}{row.pickup_code && <small>Pickup code: {row.pickup_code}</small>}</td>
            <td>{row.corrected ? '1 credit restored' : '—'}</td></tr>)}</tbody></table></div> : <p>No subscription records in this range.</p>}</section>
      <section><h2>Regular paid food orders</h2>{error && <p className="inline-error">{error}</p>}
        {!orders.length ? <div className="food-empty">No regular food orders found.</div> : <div className="payment-table-wrap">
          <table className="payment-table"><thead><tr><th>Order &amp; date</th><th>Items</th><th>Fulfillment</th><th>Total</th><th>Payment</th><th>Action</th></tr></thead>
            <tbody>{orders.map(order => <tr key={order.id}><td>ORD-{order.id} · {formatDate(order.service_date)}</td>
              <td>{order.lines.map(line => line.name + ' × ' + line.quantity).join(', ')}</td><td>{order.fulfillment === 'dine_in' ? 'Dine-in' : 'Takeaway'}</td>
              <td>{rupees(order.total_rupees)}</td><td><span className={'payment-status ' + order.payment_status}>{order.payment_status === 'paid' ? 'Paid' : 'Pending payment'}</span>
                {order.kitchen_status && <small>Kitchen: {order.kitchen_status}</small>}
                {order.handover_status && <small>Handover: {order.handover_status.replaceAll('_', ' ')}</small>}
                {order.pickup_code && <small>Pickup code: {order.pickup_code}</small>}</td>
              <td>{order.payment_status === 'pending' && order.payment_method === 'razorpay' && <button disabled={busy !== null} className="action-outline" onClick={() => resume(order)}>Check / resume payment</button>}</td></tr>)}</tbody></table></div>}
      </section>
    </main>
  </div>
}
