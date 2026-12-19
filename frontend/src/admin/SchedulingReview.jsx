import { useEffect, useState } from 'react'
import { CalendarDays, CreditCard, LayoutDashboard, ShoppingBag, Utensils } from 'lucide-react'
import { NavLink, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import { addDays, formatDate, mealLabels } from '../customer/subscriptionUtils'
import brand from '../customer/icons/brand.svg'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import '../customer/calendar.css'

export default function SchedulingReview() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [filter, setFilter] = useState('rolling')
  const [selected, setSelected] = useState(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    api.get('/admin/scheduling', { signal: controller.signal }).then(({ data: result }) => {
      if (!controller.signal.aborted) setData(result)
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) navigate('/customer/dashboard', { replace: true })
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [navigate, revision])

  async function signOut() {
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }

  async function restore(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api.post('/admin/scheduling/' + selected.id + '/reverse', { reason })
      setSelected(null)
      setReason('')
      setNotice('Credit restored. The correction was recorded.')
      setRevision(value => value + 1)
    } catch (err) {
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) navigate('/customer/dashboard', { replace: true })
      else setError(authError(err))
      setRevision(value => value + 1)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <main className="portal-loading"><h1>Scheduling &amp; Credit Review</h1>
    <p role="status">{error || 'Checking administrator access…'}</p>
    {error && <button onClick={() => { setError(''); setRevision(value => value + 1) }}>Try again</button>}
  </main>

  const rolling = data.bookings.filter(row => row.date >= data.today && row.date <= addDays(data.today, data.window_days - 1))
  const exceptions = data.bookings.filter(row => row.correction_allowed)
  const plannedSkips = data.bookings.filter(row => row.status === 'skipped' && row.date >= data.today)
  const chargedToday = data.bookings.filter(row => row.status === 'charged' && row.date === data.today)
  const visible = filter === 'rolling' ? rolling : filter === 'exceptions' ? exceptions :
    filter === 'skipped' ? plannedSkips : data.bookings

  return <div className="portal subscription-portal">
    <aside className="portal-sidebar">
      <div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
        <div>MealNexus<small>Admin Console</small></div></div>
      <nav aria-label="Administrator navigation">
        <NavLink to="/admin/dashboard"><LayoutDashboard size={20} />Overview</NavLink>
        <NavLink to="/admin/menu"><Utensils size={20} />Daily Menu Editor</NavLink>
        <NavLink to="/admin/orders"><ShoppingBag size={20} />Regular food orders</NavLink>
        <NavLink to="/admin/scheduling"><CalendarDays size={20} />Scheduling &amp; Credit Review</NavLink>
        <NavLink to="/admin/payments"><CreditCard size={20} />Payments &amp; Reports</NavLink>
      </nav>
      <div className="portal-identity payment-identity">{data.admin.full_name}<button onClick={signOut}>Sign out</button></div>
    </aside>
    <main className="portal-main credit-review">
      <div><h1>Scheduling &amp; Credit Review</h1><p>Review rolling lunch schedules, planned skips and credit deductions.</p></div>
      <div className="portal-stats">
        {[[rolling.filter(row => row.status === 'scheduled').length, 'Scheduled · next 7 days'],
          [plannedSkips.length, 'Planned skips'], [chargedToday.length, 'Credits used today'],
          [exceptions.length, 'Eligible corrections']].map(([count, label]) =>
          <article key={label}><h2>{label}</h2><strong>{count}</strong></article>)}
      </div>
      <section className="payment-panel">
        <div className="payment-heading"><h2>Meal Scheduling &amp; Credit Ledger</h2>
          <label>View <select value={filter} onChange={event => { setFilter(event.target.value); setSelected(null) }}>
            <option value="rolling">Rolling 7 days</option><option value="skipped">Planned skips</option>
            <option value="exceptions">Credit review</option><option value="all">Recent &amp; upcoming records</option>
          </select></label></div>
        <p>Demo lunch time {data.service_time} IST. Credits are deducted after the 4-hour cutoff.</p>
        {error && <p className="checkout-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        {visible.length ? <div className="payment-table-wrap"><table className="payment-table">
          <thead><tr><th>Customer</th><th>Meal date</th><th>Cutoff (IST)</th><th>Status</th><th>Balance</th><th>Action</th></tr></thead>
          <tbody>{visible.map(row => <tr key={row.id}><td>{row.customer_name} · MN-C{row.customer_id}</td>
            <td>{formatDate(row.date)}</td><td>{new Date(row.cutoff_at).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' })}</td>
            <td><span className={'meal-badge ' + row.status}>{mealLabels[row.status]}</span></td>
            <td>{row.remaining_credits}</td><td>{row.correction_allowed ?
              <button className="action-outline" disabled={busy} onClick={() => { setSelected(row); setReason('') }}>Review debit</button> :
              row.correction_reason || '—'}</td></tr>)}</tbody>
        </table></div> : <p>No records to display.</p>}
        {selected && <form className="credit-reason" onSubmit={restore}>
          <h2>Review credit deduction</h2><p>{selected.customer_name} · {formatDate(selected.date)}</p>
          <p>Recorded on-time skip, active plan and an existing debit qualify this transaction for a single credit restoration.</p>
          <label htmlFor="review-reason">Private administrator reason</label>
          <textarea id="review-reason" value={reason} required maxLength={500} onChange={event => setReason(event.target.value)} />
          <button type="button" disabled={busy} onClick={() => setSelected(null)}>Cancel</button>
          <button type="submit" className="action-primary" disabled={busy || !reason.trim()}>{busy ? 'Restoring…' : 'Restore one credit'}</button>
        </form>}
      </section>
    </main>
  </div>
}
