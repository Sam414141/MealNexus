import { useEffect, useState } from 'react'
import { useToast, useToastState } from '../feedback/ToastProvider'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError, redirectForbidden } from '../api/client'
import CustomerSidebar from './CustomerSidebar'
import AttendanceQr from './AttendanceQr'
import { NoticeList } from './Notifications'
import { formatDate, mealLabels, rupees, serviceModeLabels, statusLabels } from './subscriptionUtils'
import credits from './icons/credits.svg'
import duration from './icons/duration.svg'
import dates from './icons/dates.svg'
import remaining from './icons/remaining.svg'
import './customer.css'
import './subscriptions.css'

function inclusiveDays(start, end) {
  return (Date.parse(end) - Date.parse(start)) / 86400000 + 1
}

export default function Dashboard() {
  const navigate = useNavigate()
  const { notify, clear } = useToast()
  const [customer, setCustomer] = useState(null)
  const [plan, setPlan] = useState(null)
  const [upcoming, setUpcoming] = useState([])
  const [today, setToday] = useState('')
  const [nextMeal, setNextMeal] = useState(null)
  const [attendanceMeal, setAttendanceMeal] = useState(null)
  const [todayMeal, setTodayMeal] = useState(null)
  const [activity, setActivity] = useState([])
  const [notifications, setNotifications] = useState([])
  const [unread, setUnread] = useState(0)
  const [error, setError] = useToastState()
  const [attempt, setAttempt] = useState(0)
  const [signingOut, setSigningOut] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get('/customer/dashboard', { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) {
        setCustomer(data.customer)
        setPlan(data.subscription)
        setUpcoming(data.upcoming_subscriptions || [])
        setToday(data.today)
        setNextMeal(data.next_meal)
        setAttendanceMeal(data.attendance_meal)
        setTodayMeal(data.today_meal)
        setActivity(data.meal_activity || [])
        setNotifications(data.notifications || [])
        setUnread(data.unread_notifications || 0)
      }
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) redirectForbidden(navigate)
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [attempt, navigate])

  async function signOut() {
    setSigningOut(true)
    try {
      await api.post('/auth/signout')
      clear()
      notify('Signed out successfully.', 'info')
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

  const nextPlan = upcoming[0]
  const featured = plan || nextPlan
  const summary = [
    [plan ? 'Remaining Credits' : nextPlan ? 'Credits at Activation' : 'Remaining Credits',
      featured?.remaining_credits ?? featured?.credits ?? 0, credits],
    ['Plan Validity', featured ? inclusiveDays(featured.starts_on, featured.ends_on) : '—', duration],
    ['Validity Dates', featured ? formatDate(featured.starts_on) + ' – ' + formatDate(featured.ends_on) : '—', dates],
    [nextPlan && !plan ? 'Days Until Activation' : 'Days Remaining',
      plan ? inclusiveDays(today, plan.ends_on) : nextPlan ? inclusiveDays(today, nextPlan.starts_on) - 1 : '—', remaining],
  ]
  return <div className="portal">
    <CustomerSidebar customer={customer} unread={unread} />
    <main className="portal-main" id="overview">
      <div className="portal-heading"><div><h1>Welcome back, {customer.full_name}</h1>
        <p>Customer ID #MN-C{customer.id} · Annapurna Mess, Kothrud</p></div>
        <span>
          {featured ? featured.plan_name + ' · ' + (featured.status === 'scheduled' ? 'Upcoming' : statusLabels[featured.status]) : 'No active plan'}
        </span>
      </div>
      <div className="portal-stats">{summary.map(([label, value, icon]) =>
        <article key={label}><img src={icon} width="20" height="20" alt="" /><h2>{label}</h2><strong>{value}</strong></article>)}</div>
      {upcoming.length > 0 && <section className="dashboard-subscriptions">
        <h2>Upcoming Subscriptions</h2>
        {!plan && nextPlan && <p>Payment confirmed. Your next plan activates on {formatDate(nextPlan.starts_on)}.</p>}
        <ul className="subscription-list">
          {upcoming.map(item => <li key={item.id}>
            <div><b>{item.plan_name}</b>
              <p>{formatDate(item.starts_on)} – {formatDate(item.ends_on)} · {item.credits} credits · {rupees(item.price_rupees)}</p></div>
            <span className={'payment-status ' + item.status}>{statusLabels[item.status]}</span>
          </li>)}
        </ul>
        <Link to="/customer/plans">View subscriptions and payment status</Link>
      </section>}
      <div className="portal-columns">
        <section><h2>Next Scheduled Lunch</h2><p>{nextMeal ? formatDate(nextMeal.date) + ' · ' +
          new Date(nextMeal.service_at).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' }) +
          (nextMeal.service_end_at ? ' – ' + new Date(nextMeal.service_end_at).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' }) : '') + ' IST' : 'You have no scheduled lunches.'}</p>
          <p><Link to={plan || nextPlan ? '/customer/calendar' : '/customer/plans'}>{plan || nextPlan ? 'Open meal calendar' : 'Browse meal plans'}</Link></p></section>
        <section id="account"><h2>My account</h2><p>{customer.full_name}</p>
          <p><Link to="/customer/profile">Manage profile</Link></p>
          <button onClick={signOut} disabled={signingOut}>{signingOut ? 'Signing out…' : 'Sign out'}</button>
          {error && <p className="inline-error">{error}</p>}</section>
      </div>
      {plan && todayMeal && <section><h2>Today's meal</h2>
        <p>{serviceModeLabels[todayMeal.service_mode]} · {mealLabels[todayMeal.status]}</p>
        {attendanceMeal ? <AttendanceQr key={attendanceMeal.booking_reference} meal={attendanceMeal} /> : <>
          {todayMeal.service_mode === 'dine_in' && todayMeal.can_change_service && <p>Attendance QR becomes available after the meal credit is charged.</p>}
          {todayMeal.pickup_code && <p>Pickup code: <b>{todayMeal.pickup_code}</b></p>}
          {todayMeal.handover_status && <p>Handover: {todayMeal.handover_status.replaceAll('_', ' ')}</p>}
          {todayMeal.delivery_address && <p>Delivery address: {todayMeal.delivery_address}</p>}
        </>}
        <p><Link to={'/customer/calendar/' + plan.id + '/' + todayMeal.date}>View meal details</Link></p>
      </section>}
      <section id="activity"><h2>Recent Activity &amp; Notifications</h2>
        {notifications.length ? <NoticeList items={notifications} /> : activity.length ? <ul className="subscription-list">{activity.map(day => <li key={day.date}>
          <b>{formatDate(day.date)}</b><span>{day.status === 'charged' ? '1 credit used' : day.status === 'reversed' ? 'Credit restored' : 'Lunch skipped'}</span>
        </li>)}</ul> : <p>No meal activity yet.</p>}
        <p><Link to="/customer/notifications">View all notifications</Link></p>
      </section>
    </main>
  </div>
}
