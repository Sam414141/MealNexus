import { useRef, useState } from 'react'
import { useToast, useToastMessage, useToastState } from '../feedback/ToastProvider'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2, ClipboardCheck, PackageCheck, Utensils } from 'lucide-react'
import { api, authError } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import brand from '../customer/icons/brand.svg'
import AttendanceScanner from './AttendanceScanner'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import './staff.css'

const modes = { dine_in: 'Dine-in', takeaway: 'Takeaway', tiffin: 'Tiffin' }
const kitchenLabels = { pending: 'Pending', preparing: 'Preparing', ready: 'Ready', completed: 'Completed' }
const handoverLabels = { picked_up: 'Picked up', dispatched: 'Dispatched', delivered: 'Delivered', problem: 'Problem recorded' }

function StaffShell({ staff, children }) {
  const navigate = useNavigate()
  const { notify, clear } = useToast()
  const [error, setError] = useToastState()
  async function signOut() {
    try {
      await api.post('/auth/signout')
      clear()
      notify('Signed out successfully.', 'info')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }
  return <div className="portal staff-portal">
    <aside className="portal-sidebar staff-sidebar"><div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
      <div>MealNexus<small>Staff Console</small></div></div>
      <nav aria-label="Staff navigation">
        <NavLink to="/staff/kitchen"><Utensils size={20} aria-hidden="true" />Kitchen Orders</NavLink>
        <NavLink to="/staff/attendance"><ClipboardCheck size={20} aria-hidden="true" />Verify Meal</NavLink>
        <NavLink to="/staff/handover"><PackageCheck size={20} aria-hidden="true" />Handover</NavLink>
      </nav>
      <div className="portal-identity staff-identity"><div>{staff.full_name} (Staff)<small><Link to="/account/security">Change password</Link></small></div>
        <button onClick={signOut}>Sign out</button>{error && <p className="inline-error">{error}</p>}</div>
    </aside>
    <main className="staff-main">{children}</main>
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
  const showNotice = useToastMessage()
  const orders = data?.orders || []
  const subscriptionCount = orders.filter(row => row.kind === 'booking').length
  const waiting = orders.filter(row => ['pending', 'preparing'].includes(row.kitchen_status)).length
  const ready = orders.filter(row => row.kitchen_status === 'ready' && row.handover_status !== 'problem').length

  async function update(order, status) {
    setBusy(order.reference)
    setError('')
    try {
      const { data: result } = await api.post('/staff/kitchen/' + order.kind + '/' + order.id, { status })
      setData(current => ({ ...current, orders: current.orders.map(row => row.reference === order.reference ? { ...row, ...result } : row) }))
      showNotice(order.reference + ' · ' + kitchenLabels[result.kitchen_status])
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
      {error && <p className="staff-error">{error}</p>}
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
  invalid_qr: ['Invalid or expired QR', 'Ask the customer to generate a new attendance QR, or verify their booking manually.'],
}

export function AttendanceVerification() {
  const { data, error, setError, handleError, refresh } = usePortalData('/staff/profile', 'staff')
  const { notify } = useToast()
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [source, setSource] = useState('qr')
  const verificationLock = useRef(false)

  function reportResult(response) {
    setResult(response)
    const [title, detail] = results[response.result]
    const tone = response.result === 'verified' ? 'success' : response.result === 'already_verified' ? 'info' : 'warning'
    notify(title, tone, detail)
  }

  async function verifyRequest(path, body) {
    if (verificationLock.current) return
    verificationLock.current = true
    setSource(path.endsWith('/qr') ? 'qr' : 'manual')
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const { data: response } = await api.post(path, body)
      reportResult(response)
    } catch (err) {
      handleError(err)
    } finally {
      verificationLock.current = false
      setBusy(false)
    }
  }
  function verify(event) {
    event.preventDefault()
    verifyRequest('/staff/attendance/verify', Object.fromEntries(new FormData(event.currentTarget)))
  }
  function verifyQr(token) {
    if (verificationLock.current) return
    if (!/^MNQR-[A-Za-z0-9_-]{43}$/.test(token)) {
      setSource('qr')
      setError('')
      reportResult({ result: 'invalid_qr' })
      return
    }
    return verifyRequest('/staff/attendance/qr', { token })
  }
  function submitQr(event) {
    event.preventDefault()
    const form = event.currentTarget
    const token = new FormData(form).get('token').trim()
    form.reset()
    verifyQr(token)
  }
  if (!data) return <Loading title="Meal Attendance Verification" error={error} refresh={refresh} />
  const feedback = <>
    {busy && <p role="status">Verifying attendance…</p>}
    {error && <p className="staff-error">{error}</p>}
    {result && <section className={'staff-result ' + (result.result === 'verified' ? 'result-success' : result.result === 'already_verified' ? 'result-neutral' : 'result-error')}>
      {result.result === 'verified' ? <CheckCircle2 size={22} /> : <AlertCircle size={22} />}
      <div><h2>{results[result.result][0]}</h2>{result.customer_name && <p>{result.customer_name} · {result.reference} · {result.plan_name} · {formatDate(result.service_date)}</p>}
        <p>{results[result.result][1]}</p></div></section>}
  </>
  return <StaffShell staff={data.staff}><div><h1>Meal Attendance Verification</h1>
    <p>Verify customer meal eligibility at the dining counter. Attendance never deducts another meal credit.</p></div>
    <section className="staff-panel"><h2>Quick QR attendance</h2>
      <p>Scan the customer's attendance QR and confirm their identity in person.</p>
      <AttendanceScanner onScan={verifyQr} busy={busy} />
      <form className="staff-qr-input" onSubmit={submitQr}>
        <label>QR scanner input<input name="token" type="password" required maxLength={48} autoComplete="off" placeholder="Scan or paste attendance QR" disabled={busy} /></label>
        <button className="action-outline" disabled={busy}>Verify QR</button>
      </form>
    </section>
    {source === 'qr' && feedback}
    <section className="staff-panel"><h2>Manual booking verification</h2><form onSubmit={verify} onChange={() => setResult(null)}>
      <div className="staff-form-grid">
        <label>Customer name or phone<input name="customer" required maxLength={120} placeholder="Customer name or mobile" disabled={busy} /></label>
        <label>Booking code<input name="booking_code" required placeholder="MN-123" pattern="[Mm][Nn]-[1-9][0-9]{0,9}" disabled={busy} /></label>
        <label>Meal date<input name="service_date" type="date" required defaultValue={data.today} disabled={busy} /></label>
      </div>
      <p>Confirm the customer's identity in person before recording attendance.</p>
      <button className="action-primary" disabled={busy}>{busy ? 'Verifying…' : 'Verify Attendance'}</button>
    </form></section>
    {source === 'manual' && feedback}
  </StaffShell>
}

export function Handover() {
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/staff/queue', 'staff')
  const [codes, setCodes] = useState({})
  const [reasons, setReasons] = useState({})
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(null)
  const showNotice = useToastMessage()

  async function perform(order, action) {
    setBusy(order.reference)
    setError('')
    try {
      const { data: result } = await api.post('/staff/handover/' + order.kind + '/' + order.id, {
        action, pickup_code: action === 'pickup' ? codes[order.reference] || '' : '',
        reason: action === 'problem' ? reasons[order.reference] || '' : '',
      })
      setData(current => ({ ...current, orders: current.orders.map(row => row.reference === order.reference ? { ...row, ...result } : row) }))
      showNotice(order.reference + ' · ' + handoverLabels[result.handover_status], result.handover_status === 'problem' ? 'warning' : 'success')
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
    <p>Confirm counter pickups and record tiffin dispatch and delivery.</p></div>
    <button className="action-outline" disabled={!!busy} onClick={refresh}>Refresh</button></div>
    {error && <p className="staff-error">{error}</p>}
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
      {!tiffins.length ? <p>No committed tiffin deliveries today.</p> : <ul className="staff-orders">{tiffins.map(order => <li key={order.reference}>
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
