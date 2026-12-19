import { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { CalendarDays, CreditCard, LayoutDashboard, ShoppingBag, Utensils } from 'lucide-react'
import { api, authError } from '../api/client'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import brand from '../customer/icons/brand.svg'
import '../customer/subscriptions.css'

const paymentLabels = { paid: 'Paid', pending: 'Pending', closed: 'Window closed' }

export default function CounterPayments() {
  const navigate = useNavigate()
  const [admin, setAdmin] = useState(null)
  const [payments, setPayments] = useState([])
  const [filter, setFilter] = useState('all')
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api.get('/admin/dashboard', { signal: controller.signal }),
      api.get('/admin/counter-payments', { params: { include_history: true }, signal: controller.signal }),
    ]).then(([profile, records]) => {
      if (!controller.signal.aborted) {
        setAdmin(profile.data)
        setPayments(records.data)
      }
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) navigate('/customer/dashboard', { replace: true })
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [navigate])

  async function confirmPayment(item) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { data } = await api.post('/admin/counter-payments/' + item.id + '/confirm')
      setPayments(previous => previous.map(row => row.id === item.id ? {
        ...row, ...data, payment_status: 'paid',
      } : row))
      setSelected(null)
      setNotice('Counter payment confirmed.')
    } catch (err) {
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) navigate('/customer/dashboard', { replace: true })
      else setError(authError(err))
    } finally {
      setBusy(false)
    }
  }

  async function signOut() {
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }

  if (!admin) return <main className="portal-loading">
    <h1>Counter payments</h1><p role="status">{error || 'Checking administrator access…'}</p>
  </main>

  const visible = payments.filter(item => filter === 'all' || item.payment_status === filter)
  return (
    <div className="portal subscription-portal">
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
        <div className="portal-identity payment-identity">{admin.full_name}<button onClick={signOut}>Sign out</button></div>
      </aside>
      <main className="portal-main">
        <div><h1>Payments, Inventory &amp; Reports</h1><p>Review subscription payments and recorded receipts.</p></div>
        <div className="section-tabs"><span className="action-primary">Payments</span><span>Inventory · Pending</span><span>Reports · Pending</span></div>
        <section className="payment-panel">
          <div className="payment-heading"><h2>Recent Transactions</h2>
            <label>Payment status <select value={filter} onChange={event => setFilter(event.target.value)}>
              <option value="all">All transactions</option>
              <option value="pending">Pending</option>
              <option value="paid">Paid</option>
              <option value="closed">Window closed</option>
            </select></label>
          </div>
          {notice && <p role="status" className="payment-notice">{notice}</p>}
          {error && <p role="alert" className="checkout-error">{error}</p>}
          {visible.length === 0 ? <p>No transactions to display.</p> : (
            <div className="payment-table-wrap">
              <table className="payment-table">
                <thead><tr><th>Reference</th><th>Customer</th><th>Plan</th><th>Start date</th><th>Payment date</th><th>Amount</th><th>Method</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>{visible.map(item => (
                  <tr key={item.id}>
                    <td>SUB-{item.id}</td><td>{item.customer_name}</td><td>{item.plan_name}</td>
                    <td>{formatDate(item.starts_on)}</td>
                    <td>{item.confirmed_at ? new Date(item.confirmed_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—'}</td>
                    <td>{rupees(item.price_rupees)}</td>
                    <td>{item.payment_method === 'razorpay' ? 'Razorpay (Test)' : 'Counter'}</td>
                    <td><span className={'payment-status ' + item.payment_status}>{paymentLabels[item.payment_status]}</span></td>
                    <td>{item.payment_status === 'pending' && item.payment_method === 'counter' && <button className="action-outline" disabled={busy}
                      onClick={() => setSelected(item)}>Confirm payment</button>}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          <p>Record payment only after the amount has been received at the mess counter.</p>
          {selected && (
            <div className="payment-confirm" role="group" aria-label="Confirm counter payment">
              <b>Confirm receipt of {rupees(selected.price_rupees)} for {selected.customer_name}?</b>
              <div><button disabled={busy} className="action-outline" onClick={() => setSelected(null)}>Cancel</button>
                <button disabled={busy} className="action-primary" onClick={() => confirmPayment(selected)}>{busy ? 'Confirming…' : 'Confirm receipt'}</button></div>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
