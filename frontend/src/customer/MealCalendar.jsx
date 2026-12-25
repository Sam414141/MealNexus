import ResponsiveTable from '../ResponsiveTable'
import { useEffect, useRef, useState } from 'react'
import { useToastMessage, useToastState } from '../feedback/ToastProvider'
import { CalendarDays, ChevronLeft, ChevronRight, Info, Utensils } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError, redirectForbidden } from '../api/client'
import CustomerSidebar from './CustomerSidebar'
import { addDays, formatDate, mealLabels, serviceModeLabels } from './subscriptionUtils'
import './customer.css'
import './subscriptions.css'
import './calendar.css'

const compactMealLabels = {
  scheduled: 'Sch.', available: 'Next', skipped: 'Skip', charged: 'Used',
  reversed: 'Rest', unavailable: 'N/A', awaiting_charge: 'Late',
}

const timeLabel = value => new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit',
}).format(new Date(value)) + ' IST'

function shiftMonth(month, step) {
  const value = new Date(month + '-01T00:00:00Z')
  value.setUTCMonth(value.getUTCMonth() + step)
  return value.toISOString().slice(0, 7)
}

function initialPlan(subscriptions, today) {
  return subscriptions.find(plan => plan.status === 'active') ||
    [...subscriptions].reverse().find(plan => plan.starts_on > today) || subscriptions[0]
}

export default function MealCalendar() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [planId, setPlanId] = useState(null)
  const [month, setMonth] = useState('')
  const [selected, setSelected] = useState('')
  const [rangeEnd, setRangeEnd] = useState('')
  const [error, setError] = useToastState()
  const showNotice = useToastMessage()
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const skipDialog = useRef(null)

  function choosePlan(plan, today) {
    const day = today >= plan.starts_on && today <= plan.ends_on ? today : plan.starts_on
    setPlanId(plan.id)
    setMonth(day.slice(0, 7))
    setSelected(day)
    setRangeEnd(day)
  }

  useEffect(() => {
    const controller = new AbortController()
    api.get('/customer/calendar', { signal: controller.signal }).then(({ data: result }) => {
      if (controller.signal.aborted) return
      setData(result)
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) redirectForbidden(navigate)
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [navigate, revision])

  useEffect(() => {
    if (data && planId === null) {
      const initial = initialPlan(data.subscriptions, data.today)
      if (initial) choosePlan(initial, data.today)
    }
  }, [data, planId])

  const plan = data?.subscriptions.find(item => item.id === planId)
  const byDate = new Map(plan?.days.map(day => [day.date, day]))
  const chosen = byDate.get(selected)
  const history = plan?.days.filter(day => day.skip_requested_at) || []
  const rangeValid = chosen?.can_skip && rangeEnd >= selected && rangeEnd <= plan.ends_on &&
    plan.days.filter(day => day.date >= selected && day.date <= rangeEnd)
      .every(day => day.can_skip || day.status === 'skipped')

  function reviewSkip(event) {
    event.preventDefault()
    if (rangeValid && !busy) skipDialog.current.showModal()
  }

  async function saveSkipChange(action, payload, notice) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const { data: result } = await api.post(`/customer/calendar/${plan.id}/${action}`, payload)
      showNotice(notice(result))
    } catch (err) {
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) redirectForbidden(navigate)
      else setError(authError(err))
    } finally {
      setRevision(value => value + 1)
      setBusy(false)
    }
  }

  function submitSkip(event) {
    event.preventDefault()
    skipDialog.current.close()
    if (!rangeValid) return
    return saveSkipChange('skip', { starts_on: selected, ends_on: rangeEnd }, result =>
      result.skipped ? 'Skip recorded. Your eligible credits are preserved.' : 'This skip is already recorded.')
  }

  function undoSkip(event) {
    event.preventDefault()
    if (!chosen?.can_undo_skip) return
    return saveSkipChange('skip/undo', { service_date: selected }, result =>
      result.restored ? 'Skip undone. Lunch is back on your meal calendar.' : 'This skip has already been undone.')
  }

  if (!data) return <main className="portal-loading"><h1>Meal Calendar</h1>
    <p role="status">{error || 'Loading your meal calendar…'}</p>
    {error && <button onClick={() => { setError(''); setRevision(value => value + 1) }}>Try again</button>}
  </main>

  const firstDay = month ? month + '-01' : data.today
  const weekday = (new Date(firstDay + 'T00:00:00Z').getUTCDay() + 6) % 7
  const calendarDates = Array.from({ length: 42 }, (_, index) => addDays(firstDay, index - weekday))
  const title = new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(firstDay + 'T00:00:00Z'))

  function moveMonth(step) {
    const target = shiftMonth(month, step)
    const first = target === plan.starts_on.slice(0, 7) ? plan.starts_on : target + '-01'
    setMonth(target)
    setSelected(first)
    setRangeEnd(first)
  }

  return <div className="portal subscription-portal">
    <CustomerSidebar customer={data.customer} />
    <main className="portal-main meal-calendar">
      <div className="portal-heading"><div><h1>Meal Calendar</h1>
        <p>View scheduled lunches, plan your skips and manage meal credits.</p></div>
        {plan && <span>{plan.status === 'active' ? 'Active plan' : plan.status === 'scheduled' ? 'Upcoming plan' : 'Expired plan'}</span>}
      </div>
      {!plan ? <section><h2>No confirmed meal plan</h2><p>Choose and pay for a meal plan to use the calendar.</p>
        <Link to="/customer/plans">Browse meal plans</Link></section> : <>
        <div className="calendar-summary">
          <section><label htmlFor="calendar-plan">Meal subscription</label>
            <select id="calendar-plan" value={plan.id} disabled={busy} onChange={event => {
              choosePlan(data.subscriptions.find(item => item.id === Number(event.target.value)), data.today)
              setError('')
            }}>{data.subscriptions.map(item => <option key={item.id} value={item.id}>
              {item.plan_name} · {formatDate(item.starts_on)}</option>)}</select></section>
          <section><Utensils size={20} /><h2>Remaining Credits</h2><strong>{plan.remaining_credits} / {plan.credits}</strong></section>
          <section><CalendarDays size={20} /><h2>Plan Validity</h2><strong>{formatDate(plan.starts_on)} – {formatDate(plan.ends_on)}</strong></section>
        </div>
        <div className="calendar-info"><Info size={19} /><p>Lunch schedules up to {data.window_days} days ahead. Skip by the displayed cutoff, normally {data.cutoff_hours} hours before lunch, to preserve a credit. Plan validity stays the same.</p></div>
        <div className="calendar-layout">
          <section className="calendar-panel">
            <div className="calendar-heading"><h2>{title}</h2><div>
              <button aria-label="Previous month" disabled={busy || month <= plan.starts_on.slice(0, 7)} onClick={() => moveMonth(-1)}><ChevronLeft size={18} /></button>
              <button aria-label="Next month" disabled={busy || month >= plan.ends_on.slice(0, 7)} onClick={() => moveMonth(1)}><ChevronRight size={18} /></button>
            </div></div>
            <div className="calendar-grid">
              {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(day => <div className="calendar-weekday" key={day}>{day}</div>)}
              {calendarDates.map(date => {
                const meal = byDate.get(date)
                const withinMonth = date.startsWith(month)
                return <button type="button" key={date} disabled={!meal || !withinMonth || busy}
                  className={'calendar-day ' + (withinMonth && meal ? meal.status : 'outside')}
                  aria-pressed={selected === date} aria-label={formatDate(date) + (meal ? ', ' + mealLabels[meal.status] : ', outside plan')}
                  onClick={() => { setSelected(date); setRangeEnd(date); setError('') }}>
                  <strong>{Number(date.slice(-2))}</strong>
                  {withinMonth && meal && <small aria-hidden="true">
                    <span className="calendar-status-full">{mealLabels[meal.status]}</span>
                    <span className="calendar-status-compact">{compactMealLabels[meal.status]}</span>
                  </small>}
                </button>
              })}
            </div>
          </section>
          <section className="calendar-detail">
            <h2>{chosen ? formatDate(chosen.date) : 'Select a meal date'}</h2>
            {chosen && <><span className={'meal-badge ' + chosen.status}>{mealLabels[chosen.status]}</span>
              <dl><dt>Meal</dt><dd>Lunch</dd><dt>Service preference</dt><dd>{serviceModeLabels[chosen.service_mode]}</dd><dt>Service time</dt><dd>{timeLabel(chosen.service_at)}{chosen.service_end_at && ' – ' + timeLabel(chosen.service_end_at)}</dd>
                <dt>Skip cutoff</dt><dd>{timeLabel(chosen.cutoff_at)}</dd>
                <dt>Credits used</dt><dd>{chosen.status === 'charged' ? '1' : '0'}</dd></dl>
              <Link className="action-outline" to={'/customer/calendar/' + plan.id + '/' + chosen.date}>Meal details</Link>
              {chosen.can_skip ? <form onSubmit={reviewSkip}>
                <h2>Plan a skip</h2><p>Skip the selected lunch or a range of dates.</p>
                <label htmlFor="skip-end">Skip through (inclusive)</label>
                <input id="skip-end" type="date" min={selected} max={plan.ends_on} value={rangeEnd}
                  disabled={!chosen.can_skip || busy} onChange={event => setRangeEnd(event.target.value)} required />
                <button className="action-primary" disabled={!rangeValid || busy}>
                  {busy ? 'Recording…' : 'Review skip'}</button>
              </form> : chosen.can_undo_skip ? <form onSubmit={undoSkip}>
                <h2>Skipped lunch</h2><p>Undo this skip before {timeLabel(chosen.cutoff_at)}.</p>
                <button className="action-outline" disabled={busy}>{busy ? 'Restoring…' : 'Undo skip'}</button>
              </form> : <p className="calendar-skip-status">{chosen.status === 'skipped' ? 'Skip already recorded.' : 'This date is unavailable for skipping.'}</p>}
            </>}
            {error && <p className="checkout-error">{error}</p>}
          </section>
          <div className="calendar-legend" aria-label="Calendar status guide">
            {Object.entries(mealLabels).map(([status, label]) => <span key={status}><i className={status} />{label}</span>)}
          </div>
        </div>
        <section><h2>Skip history</h2>{history.length ? <ResponsiveTable columns={['Meal date', 'Requested', 'Status']}>{history.map(day => <tr key={day.date}><td>{formatDate(day.date)}</td>
              <td>{new Date(day.skip_requested_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</td>
              <td>{mealLabels[day.status]}</td></tr>)}</ResponsiveTable> : <p>No skipped meals yet.</p>}</section>
      </>}
      {rangeValid && <dialog ref={skipDialog} className="checkout-card skip-confirm-dialog"
        aria-labelledby="skip-confirm-title" aria-describedby="skip-confirm-dates skip-confirm-policy">
        <h2 id="skip-confirm-title">{selected === rangeEnd ? 'Skip this lunch?' : 'Skip lunches in this date range?'}</h2>
        <p id="skip-confirm-dates"><strong>{formatDate(selected)}{selected !== rangeEnd && ` – ${formatDate(rangeEnd)}`}</strong></p>
        <p id="skip-confirm-policy">Skipping eligible lunches preserves your meal credits. Your plan expires on its scheduled date.</p>
        <form className="skip-confirm-actions" onSubmit={submitSkip}>
          <button type="button" className="action-outline" onClick={() => skipDialog.current.close()}>Cancel</button>
          <button className="action-primary" disabled={busy}>Confirm skip</button>
        </form>
      </dialog>}
    </main>
  </div>
}
