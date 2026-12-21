import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, LockKeyhole } from 'lucide-react'
import usePortalData from '../api/usePortalData'
import { formatDate, mealLabels } from './subscriptionUtils'
import AttendanceQr from './AttendanceQr'
import './customer.css'
import './subscriptions.css'
import './food.css'

const timeLabel = value => new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit',
}).format(new Date(value)) + ' IST'

export default function MealDetails() {
  const { subscriptionId, date } = useParams()
  const { data, error, refresh } = usePortalData('/customer/calendar')
  const plan = data?.subscriptions.find(item => String(item.id) === subscriptionId)
  const meal = plan?.days.find(day => day.date === date)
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
          <div className="checkout-warning"><LockKeyhole size={20} /><div><b>Policy under review</b>
            <p>Daily service overrides and delivery eligibility are pending approval.</p></div></div>
          {meal.booking_reference && <section className="checkout-card"><h2>Meal verification</h2>
            {meal.date === data.today && meal.status === 'charged' && meal.service_mode === 'dine_in' ?
              <AttendanceQr key={meal.booking_reference} meal={meal} /> : <>
                <p>Booking code: <b>{meal.booking_reference}</b></p>
                {meal.attendance_verified_at && <p>Attendance verified.</p>}
              </>}
            {meal.pickup_code && <p>Pickup code: <b>{meal.pickup_code}</b></p>}
            {meal.handover_status && <p>Handover: {meal.handover_status.replaceAll('_', ' ')}</p>}
          </section>}
          <section className="checkout-card"><h2>Daily Service Preference</h2><p>Current recorded service mode.</p>
            <fieldset className="checkout-options" disabled><legend className="visually-hidden">Service preference</legend>
              {[['dine_in', 'Dine-in'], ['takeaway', 'Takeaway'], ['tiffin', 'Tiffin Delivery']].map(([mode, label]) => <label className={mode === meal.service_mode ? 'option-selected' : ''} key={mode}>
                <input type="radio" name="service" checked={mode === meal.service_mode} readOnly />{label}</label>)}</fieldset>
            <Link className="action-outline" to="/customer/calendar">Back to calendar</Link></section></>}
    </main></div>
}
