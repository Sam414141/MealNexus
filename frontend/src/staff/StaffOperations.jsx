import { useId, useRef, useState } from 'react'
import { useToast, useToastMessage } from '../feedback/ToastProvider'
import { NavLink } from 'react-router-dom'
import { AlertCircle, CheckCircle2, ClipboardCheck, PackageCheck, Utensils } from 'lucide-react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import PortalSidebar from '../PortalSidebar'
import AttendanceScanner from './AttendanceScanner'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import './staff.css'

const modes = { dine_in: 'Dine-in', takeaway: 'Takeaway', tiffin: 'Tiffin' }
const handoverLabels = { picked_up: 'Picked up', dispatched: 'Dispatched', delivered: 'Delivered', problem: 'Problem recorded' }

function StaffShell({ staff, children }) {
  return <div className="portal staff-portal">
    <PortalSidebar title="Staff Console" label="Staff navigation" account={staff} role="Staff">
        <NavLink to="/staff/kitchen"><Utensils size={20} aria-hidden="true" />Kitchen Orders</NavLink>
        <NavLink to="/staff/attendance"><ClipboardCheck size={20} aria-hidden="true" />Verify Meal</NavLink>
        <NavLink to="/staff/handover"><PackageCheck size={20} aria-hidden="true" />Handover</NavLink>
    </PortalSidebar>
    <main className="staff-main">{children}</main>
  </div>
}

function Loading({ title, error, refresh }) {
  return <main className="portal-loading"><h1>{title}</h1><p role="status">{error || 'Loading staff workspace…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>
}

function OrderSummary({ order, showPreparation = false }) {
  return <div className="staff-order-summary">
    <div className="staff-order-tags"><b>{order.reference}</b><span className="staff-mode">{order.kind === 'booking' ? 'Subscription' : 'Regular paid'} · {modes[order.service_mode]}</span>
      {showPreparation && <span className={'staff-status ' + (order.prepared ? 'status-prepared' : 'status-to-prepare')}>
        {order.prepared ? 'Prepared' : 'To prepare'}</span>}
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
  const readyDialog = useRef(null)
  const readyDialogTitle = useId()
  const showNotice = useToastMessage()
  const orders = data?.orders || []
  const subscriptionCount = orders.filter(row => row.kind === 'booking').length
  const prepared = orders.filter(row => row.prepared).length
  const remaining = orders.length - prepared

  async function markPrepared(order) {
    setBusy(order.reference)
    setError('')
    try {
      const { data: result } = await api.post('/staff/kitchen/' + order.kind + '/' + order.id, { status: 'ready' })
      setData(current => ({ ...current, orders: current.orders.map(row => row.reference === order.reference ? { ...row, ...result } : row) }))
      showNotice(order.reference + ' marked prepared.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(null)
    }
  }

  async function markAllReady(event) {
    event.preventDefault()
    if (!remaining || busy !== null) return
    readyDialog.current.close()
    setBusy('all')
    setError('')
    try {
      const { data: result } = await api.post('/staff/kitchen/ready', { service_date: data.today }, { timeout: 30000 })
      const count = result.marked_ready
      showNotice(count ? count + (count === 1 ? ' meal marked ready.' : ' meals marked ready.') : 'No meals left to prepare.')
      refresh()
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(null)
    }
  }

  if (!data) return <Loading title="Kitchen Preparation Queue" error={error} refresh={refresh} />
  return <StaffShell staff={data.staff}>
    <div className="staff-heading staff-kitchen-heading"><div><h1>Kitchen Preparation Queue</h1><p>Confirmed meals for {formatDate(data.today)}</p>
      <p>Lunch service {data.service_time} – {data.service_end} IST · Cancellation cutoff {data.cutoff} IST</p></div>
      <button className="action-outline" onClick={refresh} disabled={busy !== null}>Refresh</button></div>
    {subscriptionCount > 0 && !data.menu_available && <div className="staff-warning"><AlertCircle size={18} />Today's subscription lunch menu is missing or unpublished.</div>}
    <div className="staff-stats">
      <section><small>Confirmed today</small><strong>{orders.length}</strong><p>{subscriptionCount} subscription · {orders.length - subscriptionCount} regular paid</p></section>
      <section><small>To prepare</small><strong>{remaining}</strong></section>
      <section><small>Prepared</small><strong>{prepared}</strong></section>
    </div>
    <section className="staff-panel">
      <div className="staff-heading staff-queue-heading"><div><h2>Today's confirmed meals</h2>
        {orders.length > 0 && <p>Check Prepared once each meal is ready.</p>}</div>
        <button type="button" className="action-primary" disabled={!remaining || busy !== null}
          onClick={() => readyDialog.current.showModal()}>{busy === 'all' ? 'Marking meals ready…' : 'Mark all as ready'}</button>
      </div>
      {error && <p className="staff-error">{error}</p>}
      {!orders.length ? <p>No confirmed meals yet.</p> : <ul className="staff-orders">
        {orders.map(order => <li key={order.reference}><OrderSummary order={order} />
          <label className="staff-prepared">
            <input type="checkbox" aria-label={'Prepared for ' + order.reference} checked={order.prepared}
              disabled={busy !== null || order.prepared} onChange={() => markPrepared(order)} />
            {busy === order.reference ? 'Saving…' : 'Prepared'}
          </label></li>)}
      </ul>}
      <dialog className="checkout-card staff-ready-dialog" ref={readyDialog} aria-labelledby={readyDialogTitle}
        aria-describedby={readyDialogTitle + '-description'}>
        <h2 id={readyDialogTitle}>Mark all meals ready?</h2>
        <p id={readyDialogTitle + '-description'}>This marks today's remaining confirmed meals as prepared.</p>
        <form onSubmit={markAllReady}>
          <button type="button" className="action-outline" autoFocus onClick={() => readyDialog.current.close()}>Cancel</button>
          <button className="action-primary">Mark all as ready</button>
        </form>
      </dialog>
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
  const methodsId = useId()
  const [methodsOpen, setMethodsOpen] = useState(false)
  const [source, setSource] = useState('camera')
  const verificationLock = useRef(false)

  function reportResult(response) {
    setResult(response)
    const [title, detail] = results[response.result]
    const tone = response.result === 'verified' ? 'success' : response.result === 'already_verified' ? 'info' : 'warning'
    notify(title, tone, detail)
  }

  async function verifyRequest(path, body, method) {
    if (verificationLock.current) return
    verificationLock.current = true
    setSource(method)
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
    verifyRequest('/staff/attendance/verify', Object.fromEntries(new FormData(event.currentTarget)), 'manual')
  }
  function verifyQr(token, method = 'camera') {
    if (verificationLock.current) return
    if (!/^MNQR-[A-Za-z0-9_-]{43}$/.test(token)) {
      setSource(method)
      setError('')
      reportResult({ result: 'invalid_qr' })
      return
    }
    return verifyRequest('/staff/attendance/qr', { token }, method)
  }
  function submitQr(event) {
    event.preventDefault()
    const form = event.currentTarget
    const token = new FormData(form).get('token').trim()
    form.reset()
    verifyQr(token, 'scanner')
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
    </section>
    {source === 'camera' && feedback}
    <button className="staff-methods-toggle action-outline" type="button" aria-expanded={methodsOpen} aria-controls={methodsId}
      onClick={() => setMethodsOpen(value => !value)}>{methodsOpen ? 'Hide other verification methods' : 'Other verification methods'}</button>
    <div className="staff-methods" id={methodsId} data-open={methodsOpen}>
    <section className="staff-panel"><h2>External QR scanner</h2>
      <form className="staff-qr-input" onSubmit={submitQr}>
        <label>QR scanner input<input name="token" type="password" required maxLength={48} autoComplete="off" placeholder="Scan or paste attendance QR" disabled={busy} /></label>
        <button className="action-outline" disabled={busy}>Verify QR</button>
      </form>
    </section>
    {source === 'scanner' && feedback}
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
    </div>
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
        <OrderSummary order={order} showPreparation />
        <div>{order.prepared && !order.handover_status ? <form className="staff-pickup" onSubmit={e => { e.preventDefault(); perform(order, 'pickup') }}>
          <label>Pickup code<input aria-label={'Pickup code for ' + order.reference} required maxLength={32} value={codes[order.reference] || ''} onChange={e => setCodes({ ...codes, [order.reference]: e.target.value })} /></label>
          <button className="action-primary" disabled={!!busy || !codes[order.reference]?.trim()}>Confirm Pickup</button></form> :
          <small>{order.handover_status === 'picked_up' ? 'Pickup confirmed' : 'Available once kitchen is ready'}</small>}</div>
      </li>)}</ul>}
    </section>
    <section className="staff-panel"><h2>Tiffin Delivery Handover</h2>
      {!tiffins.length ? <p>No committed tiffin deliveries today.</p> : <ul className="staff-orders">{tiffins.map(order => <li key={order.reference}>
        <OrderSummary order={order} showPreparation /><div className="staff-order-action">
          {order.prepared && !order.handover_status && <button className="action-primary" disabled={!!busy} onClick={() => perform(order, 'dispatch')}>Mark Dispatched</button>}
          {order.handover_status === 'dispatched' && <button className="action-primary" disabled={!!busy} onClick={() => perform(order, 'deliver')}>Mark Delivered</button>}
          {order.prepared && [null, 'dispatched'].includes(order.handover_status) && <button className="action-outline" disabled={!!busy} onClick={() => setProblem(order.reference)}>Record Problem</button>}
          {problem === order.reference && <form onSubmit={e => { e.preventDefault(); perform(order, 'problem') }}><label>Problem reason<textarea required maxLength={300}
            value={reasons[order.reference] || ''} onChange={e => setReasons({ ...reasons, [order.reference]: e.target.value })} /></label>
            <button className="action-outline" disabled={!!busy || !reasons[order.reference]?.trim()}>Confirm problem</button></form>}
        </div></li>)}</ul>}
      <p>Delivery problems do not automatically restore credits.</p></section>
  </StaffShell>
}
