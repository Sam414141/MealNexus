import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, LockKeyhole } from 'lucide-react'
import usePortalData from '../api/usePortalData'
import { api } from '../api/client'
import { formatDate, mealLabels } from './subscriptionUtils'
import AttendanceQr from './AttendanceQr'
import ServicePreference from './ServicePreference'
import './customer.css'
import './subscriptions.css'
import './food.css'

const timeLabel = value => new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit',
}).format(new Date(value)) + ' IST'

function DailyService({ meal, delivery, subscriptionId, onSaved, handleError }) {
  const [mode, setMode] = useState(meal.service_mode)
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  const addressChanged = mode === 'tiffin' && delivery?.eligible && meal.delivery_address !== delivery.address
  const changed = mode !== meal.service_mode || addressChanged
  async function save(event) {
    event.preventDefault()
    if (!meal.can_change_service || busy || !changed || (mode === 'tiffin' && !delivery?.eligible)) return
    setBusy(true)
    try {
      const { data } = await api.post('/customer/calendar/' + subscriptionId + '/service', { service_date: meal.date, service_mode: mode })
      onSaved(data)
      showNotice('Meal service preference saved.')
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  return <section className="checkout-card"><h2>Daily Service Preference</h2>
    {meal.delivery_address && <p>Recorded delivery address: {meal.delivery_address}</p>}
    <form onSubmit={save}>
      <ServicePreference value={mode} onChange={setMode} delivery={delivery} disabled={!meal.can_change_service || busy} />
      {meal.can_change_service ? <>
        <p>Changes are available until {timeLabel(meal.cutoff_at)}. One meal credit applies to every service mode.</p>
        <button className="action-primary" disabled={busy || !changed || (mode === 'tiffin' && !delivery?.eligible)}>{busy ? 'Saving…' : 'Save preference'}</button>
      </> : <p><LockKeyhole size={16} aria-hidden="true" /> Service preference is locked for this meal.</p>}
    </form>
    <Link className="action-outline" to="/customer/calendar">Back to calendar</Link>
  </section>
}

export default function MealDetails() {
  const { subscriptionId, date } = useParams()
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/customer/calendar')
  const plan = data?.subscriptions.find(item => String(item.id) === subscriptionId)
  const meal = plan?.days.find(day => day.date === date)
  function onSaved(updated) {
    setError('')
    setData(current => ({ ...current, subscriptions: current.subscriptions.map(item => String(item.id) !== subscriptionId ? item :
      { ...item, days: item.days.map(day => day.date === date ? { ...day, ...updated } : day) }) }))
  }
  return <div className="checkout-page"><header className="checkout-header">
    <Link className="checkout-back" aria-label="Back to calendar" to="/customer/calendar"><ArrowLeft size={20} /></Link>
    <div><h1>Meal Details &amp; Service Preference</h1><p>{meal ? (meal.booking_reference ? meal.booking_reference + ' · ' : '') + formatDate(date) : 'Your subscription lunch'}</p></div></header>
    <main className="checkout-main meal-detail-page">
      {!data ? <p role="status">{error || 'Loading meal details…'} {error && <button onClick={refresh}>Try again</button>}</p> :
        !meal ? <p role="alert">Meal date not found. <Link to="/customer/calendar">Back to calendar</Link></p> : <>
          <section className="checkout-card meal-detail-stats"><div><small>Meal date</small><b>{formatDate(date)}</b></div>
            <div><small>Meal status</small><b>{mealLabels[meal.status]}</b></div>
            <div><small>Service time</small><b>{timeLabel(meal.service_at)}{meal.service_end_at && ' – ' + timeLabel(meal.service_end_at)}</b></div>
            <div><small>Skip cutoff</small><b>{timeLabel(meal.cutoff_at)}</b></div></section>
          {error && <p className="checkout-error">{error}</p>}
          {meal.booking_reference && <section className="checkout-card"><h2>Meal verification</h2>
            {meal.date === data.today && meal.status === 'charged' && meal.service_mode === 'dine_in' ?
              <AttendanceQr key={meal.booking_reference} meal={meal} /> : <>
                <p>Booking code: <b>{meal.booking_reference}</b></p>
                {meal.attendance_verified_at && <p>Attendance verified.</p>}
              </>}
            {meal.pickup_code && <p>Pickup code: <b>{meal.pickup_code}</b></p>}
            {meal.handover_status && <p>Handover: {meal.handover_status.replaceAll('_', ' ')}</p>}
          </section>}
          <DailyService key={date + subscriptionId} meal={meal} delivery={data.delivery} subscriptionId={subscriptionId}
            onSaved={onSaved} handleError={handleError} /></>}
    </main></div>
}
