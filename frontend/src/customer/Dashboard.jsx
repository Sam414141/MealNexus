import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import brand from './icons/brand.svg'
import overview from './icons/dashboard.svg'
import activity from './icons/activity.svg'
import profile from './icons/profile.svg'
import credits from './icons/credits.svg'
import duration from './icons/duration.svg'
import dates from './icons/dates.svg'
import remaining from './icons/remaining.svg'
import './customer.css'

const summary = [
  ['Remaining Credits', '0', credits], ['Plan Validity', '—', duration],
  ['Validity Dates', '—', dates], ['Days Remaining', '—', remaining],
]

export default function Dashboard() {
  const navigate = useNavigate()
  const [customer, setCustomer] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [signingOut, setSigningOut] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get('/customer/dashboard', { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setCustomer(data.customer)
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [attempt, navigate])

  async function signOut() {
    setSigningOut(true)
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
      setSigningOut(false)
    }
  }

  if (!customer) return <main className="portal-loading"><h1>Customer dashboard</h1>
    <p role="status">{error || 'Checking your session…'}</p>
    {error && <button onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button>}
  </main>

  return <div className="portal">
    <aside className="portal-sidebar">
      <div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
        <div>MealNexus<small>Customer Portal</small></div></div>
      <nav aria-label="Customer navigation">
        <a href="#overview"><img src={overview} alt="" />Dashboard</a>
        <a href="#activity"><img src={activity} alt="" />Recent activity</a>
        <a href="#account"><img src={profile} alt="" />My account</a>
      </nav>
      <div className="portal-identity">{customer.full_name}<small>Kothrud Mess</small></div>
    </aside>
    <main className="portal-main" id="overview">
      <div className="portal-heading"><div><h1>Welcome back, {customer.full_name}</h1>
        <p>Customer ID #MN-C{customer.id} · Annapurna Mess, Kothrud</p></div><span>No active plan</span></div>
      <div className="portal-stats">{summary.map(([label, value, icon]) =>
        <article key={label}><img src={icon} width="20" height="20" alt="" /><h2>{label}</h2><strong>{value}</strong></article>)}</div>
      <div className="portal-columns">
        <section><h2>Next Scheduled Lunch</h2><p>You have no scheduled lunches.</p></section>
        <section id="account"><h2>My account</h2><p>{customer.full_name}</p>
          <button onClick={signOut} disabled={signingOut}>{signingOut ? 'Signing out…' : 'Sign out'}</button>
          {error && <p role="alert">{error}</p>}</section>
      </div>
      <section id="activity"><h2>Recent Activity &amp; Notifications</h2><p>No meal activity yet.</p></section>
    </main>
  </div>
}
