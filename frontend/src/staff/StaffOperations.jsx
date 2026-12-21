import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2 } from 'lucide-react'
import { api, authError } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import brand from '../customer/icons/brand.svg'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import './staff.css'

const modes = { dine_in: 'Dine-in', takeaway: 'Takeaway', tiffin: 'Tiffin' }
const kitchenLabels = { pending: 'Pending', preparing: 'Preparing', ready: 'Ready', completed: 'Completed' }
const handoverLabels = { picked_up: 'Picked up', dispatched: 'Dispatched', delivered: 'Delivered', problem: 'Problem recorded' }

function StaffShell({ staff, children }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  async function signOut() {
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }
  return <div className="staff-portal">
    <header className="staff-header"><div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
      <div>MealNexus Staff<small>Kitchen &amp; Counter Operations</small></div></div>
      <nav aria-label="Staff navigation"><NavLink to="/staff/kitchen">Kitchen Orders</NavLink>
        <NavLink to="/staff/attendance">Verify Meal</NavLink><NavLink to="/staff/handover">Handover</NavLink>
        <Link to="/account/security">Change password</Link><button onClick={signOut}>Sign out</button></nav></header>
    <main className="staff-main"><small className="staff-name">Signed in as {staff.full_name}</small>
      {error && <p role="alert">{error}</p>}{children}</main>
  </div>
}

function Loading({ title, error, refresh }) {
  return <main className="portal-loading"><h1>{title}</h1><p role="status">{error || 'Loading staff workspace…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>
}

function OrderSummary({ order }) {
  return <div className="staff-order-summary">
    <div className="staff-order-tags"><b>{order.reference}</b><span className="staff-mode">{order.kind === 'booking' ? 'Subscription' : 'Regular paid'} · {modes[order.service_mode]}</span>
      <span className={'staff-status status-' + order.kitchen_status}>{kitchenLabels[order.kitchen_status]}</span>
      {order.handover_status && <span className={'staff-status status-' + order.handover_status}>{handoverLabels[order.handover_status]}</span>}</div>
    <p>{order.customer_name} · {order.items.join(', ') || 'Lunch menu pending'}{order.total_rupees ? ' · ' + rupees(order.total_rupees) + ' paid' : ''}</p>
    {order.instructions && <small>Instructions: {order.instructions}</small>}
    {order.delivery_address && <small>{order.delivery_address}</small>}
    {order.problem_reason && <small>{order.problem_reason}</small>}
  </div>
}

export function KitchenQueue() {
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/staff/queue', 'staff')
  const [busy, setBusy] = useState(null)
  const [notice, setNotice] = useState('')
  const orders = data?.orders || []
  const subscriptionCount = orders.filter(row => row.kind === 'booking').length
  const waiting = orders.filter(row => ['pending', 'preparing'].includes(row.kitchen_status)).length
  const ready = orders.filter(row => row.kitchen_status === 'ready' && row.handover_status !== 'problem').length

  async function update(order, status) {
    setBusy(order.reference)
    setError('')
    setNotice('')
    try {
      const { data: result } = await api.post('/staff/kitchen/' + order.kind + '/' + order.id, { status })
      setData(current => ({ ...current, orders: current.orders.map(row => row.reference === order.reference ? { ...row, ...result } : row) }))
      setNotice(order.reference + ' · ' + kitchenLabels[result.kitchen_status])
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(null)
    }
  }

  if (!data) return <Loading title="Kitchen Preparation Queue" error={error} refresh={refresh} />
  return <StaffShell staff={data.staff}>
    <div className="staff-heading"><div><h1>Kitchen Preparation Queue</h1><p>Committed orders for {formatDate(data.today)} · Pending → Preparing → Ready → Completed</p>
      <p>Lunch service {data.service_time} – {data.service_end} IST · Cancellation cutoff {data.cutoff} IST</p></div>
      <button className="action-outline" onClick={refresh} disabled={busy !== null}>Refresh</button></div>
    {!data.menu_available && <div className="staff-warning"><AlertCircle size={18} />Subscription lunch menu is missing or unpublished. Committed orders remain visible.</div>}
    <div className="staff-stats">
      <section><small>Committed orders today</small><strong>{orders.length}</strong><p>{subscriptionCount} subscription · {orders.length - subscriptionCount} regular paid</p></section>
      <section><small>Pending / Preparing</small><strong>{waiting}</strong><p>Active in kitchen</p></section>
      <section><small>Ready for service / handover</small><strong>{ready}</strong><p>Dine-in, takeaway and tiffin</p></section>
      <section className="staff-forecast"><small>Tentative tomorrow forecast</small><strong>{data.tomorrow_forecast}</strong><p>Separate from committed queue</p></section>
    </div>
    <section className="staff-panel"><div className="staff-heading"><h2>Today's committed orders</h2><small>One entry per committed order</small></div>
      {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="staff-error">{error}</p>}
      {!orders.length ? <p>No committed orders yet.</p> : <ul className="staff-orders">
        {orders.map(order => <li key={order.reference}><OrderSummary order={order} />
          <div className="staff-order-action">
            {order.kitchen_status === 'pending' && <button className="action-primary" disabled={!!busy} onClick={() => update(order, 'preparing')}>Mark Preparing</button>}
            {order.kitchen_status === 'preparing' && <button className="action-primary" disabled={!!busy} onClick={() => update(order, 'ready')}>Mark Ready</button>}
            {order.kitchen_status === 'ready' && order.service_mode === 'dine_in' && <button className="action-primary" disabled={!!busy} onClick={() => update(order, 'completed')}>Mark Completed</button>}
            {order.kitchen_status === 'ready' && order.service_mode !== 'dine_in' && <Link className="action-outline" to="/staff/handover">Go to Handover</Link>}
          </div></li>)}
      </ul>}
    </section>
  </StaffShell>
}

const results = {
  verified: ['Eligible & Attendance Verified', 'Dine-in attendance recorded. No extra credit deducted.'],
  already_verified: ['Already verified', 'Attendance has already been recorded.'],
  cancelled: ['Cancelled booking', 'This booking was skipped and is ineligible.'],
  not_found: ['Booking not found', 'Check the booking code, customer identity and meal date.'],
  ineligible: ['Ineligible booking', 'Only a charged, eligible dine-in meal for today can be verified.'],
}

export function AttendanceVerification() {
  const { data, error, setError, handleError, refresh } = usePortalData('/staff/profile', 'staff')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  async function verify(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setResult(null)
    const fields = new FormData(event.currentTarget)
    try {
      const { data: response } = await api.post('/staff/attendance/verify', {
        customer: fields.get('customer'), booking_code: fields.get('booking_code'), service_date: fields.get('service_date'),
      })
      setResult(response)
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }
  if (!data) return <Loading title="Meal Attendance Verification" error={error} refresh={refresh} />
  return <StaffShell staff={data.staff}><div><h1>Meal Attendance Verification</h1>
    <p>Verify customer meal eligibility at the dining counter. Attendance never deducts another meal credit.</p></div>
    <section className="staff-panel"><form onSubmit={verify} onChange={() => setResult(null)}>
      <div className="staff-form-grid">
        <label>Customer name or phone<input name="customer" required maxLength={120} placeholder="Customer name or mobile" disabled={busy} /></label>
        <label>Booking code<input name="booking_code" required placeholder="MN-123" pattern="[Mm][Nn]-[1-9][0-9]{0,9}" disabled={busy} /></label>
        <label>Meal date<input name="service_date" type="date" required defaultValue={data.today} disabled={busy} /></label>
      </div>
      <p>Confirm the customer's identity in person before recording attendance.</p>
      <button className="action-primary" disabled={busy}>{busy ? 'Verifying…' : 'Verify Attendance'}</button>
      {error && <p className="staff-error" role="alert">{error}</p>}
    </form></section>
    {result && <section className={'staff-result ' + (result.result === 'verified' ? 'result-success' : result.result === 'already_verified' ? 'result-neutral' : 'result-error')} role="status">
      {result.result === 'verified' ? <CheckCircle2 size={22} /> : <AlertCircle size={22} />}
      <div><h2>{results[result.result][0]}</h2>{result.customer_name && <p>{result.customer_name} · {result.reference} · {result.plan_name} · {formatDate(result.service_date)}</p>}
        <p>{results[result.result][1]}</p></div></section>}
  </StaffShell>
}

export function Handover() {
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/staff/queue', 'staff')
  const [codes, setCodes] = useState({})
  const [reasons, setReasons] = useState({})
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(null)
  const [notice, setNotice] = useState('')

  async function perform(order, action) {
    setBusy(order.reference)
    setError('')
    setNotice('')
    try {
      const { data: result } = await api.post('/staff/handover/' + order.kind + '/' + order.id, {
        action, pickup_code: action === 'pickup' ? codes[order.reference] || '' : '',
        reason: action === 'problem' ? reasons[order.reference] || '' : '',
      })
      setData(current => ({ ...current, orders: current.orders.map(row => row.reference === order.reference ? { ...row, ...result } : row) }))
      setNotice(order.reference + ' · ' + handoverLabels[result.handover_status])
      setProblem(null)
      setCodes(current => ({ ...current, [order.reference]: '' }))
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(null)
    }
  }
  if (!data) return <Loading title="Takeaway &amp; Tiffin Handover" error={error} refresh={refresh} />
  const pickups = data.orders.filter(order => order.service_mode === 'takeaway')
  const tiffins = data.orders.filter(order => order.service_mode === 'tiffin')
  return <StaffShell staff={data.staff}><div className="staff-heading"><div><h1>Takeaway &amp; Tiffin Handover</h1>
    <p>Confirm counter pickups and record assigned tiffin deliveries. Mode changes require customer consent.</p></div>
    <button className="action-outline" disabled={!!busy} onClick={refresh}>Refresh</button></div>
    {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="staff-error">{error}</p>}
    <section className="staff-panel"><h2>Takeaway Counter Pickups</h2>
      {!pickups.length ? <p>No takeaway pickups for today.</p> : <ul className="staff-orders">{pickups.map(order => <li key={order.reference}>
        <OrderSummary order={order} />
        <div>{order.kitchen_status === 'ready' && !order.handover_status ? <form className="staff-pickup" onSubmit={e => { e.preventDefault(); perform(order, 'pickup') }}>
          <label>Pickup code<input aria-label={'Pickup code for ' + order.reference} required maxLength={32} value={codes[order.reference] || ''} onChange={e => setCodes({ ...codes, [order.reference]: e.target.value })} /></label>
          <button className="action-primary" disabled={!!busy || !codes[order.reference]?.trim()}>Confirm Pickup</button></form> :
          <small>{order.handover_status === 'picked_up' ? 'Pickup confirmed' : 'Available once kitchen is ready'}</small>}</div>
      </li>)}</ul>}
    </section>
    <section className="staff-panel"><h2>Tiffin Delivery Handover</h2>
      {!tiffins.length ? <p>No assigned tiffin deliveries today. Delivery eligibility policy is under review.</p> : <ul className="staff-orders">{tiffins.map(order => <li key={order.reference}>
        <OrderSummary order={order} /><div className="staff-order-action">
          {order.kitchen_status === 'ready' && !order.handover_status && <button className="action-primary" disabled={!!busy} onClick={() => perform(order, 'dispatch')}>Mark Dispatched</button>}
          {order.handover_status === 'dispatched' && <button className="action-primary" disabled={!!busy} onClick={() => perform(order, 'deliver')}>Mark Delivered</button>}
          {order.kitchen_status === 'ready' && [null, 'dispatched'].includes(order.handover_status) && <button className="action-outline" disabled={!!busy} onClick={() => setProblem(order.reference)}>Record Problem</button>}
          {problem === order.reference && <form onSubmit={e => { e.preventDefault(); perform(order, 'problem') }}><label>Problem reason<textarea required maxLength={300}
            value={reasons[order.reference] || ''} onChange={e => setReasons({ ...reasons, [order.reference]: e.target.value })} /></label>
            <button className="action-outline" disabled={!!busy || !reasons[order.reference]?.trim()}>Confirm problem</button></form>}
        </div></li>)}</ul>}
      <p>Delivery problems do not automatically restore credits.</p></section>
  </StaffShell>
}
