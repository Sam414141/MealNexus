import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, LockKeyhole } from 'lucide-react'
import usePortalData from '../api/usePortalData'
import { formatDate, mealLabels } from './subscriptionUtils'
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
    <div><h1>Meal Details &amp; Service Preference</h1><p>{meal ? formatDate(date) : 'Your subscription lunch'}</p></div></header>
    <main className="checkout-main meal-detail-page">
      {!data ? <p role="status">{error || 'Loading meal details…'} {error && <button onClick={refresh}>Try again</button>}</p> :
        !meal ? <p role="alert">Meal date not found. <Link to="/customer/calendar">Back to calendar</Link></p> : <>
          <section className="checkout-card meal-detail-stats"><div><small>Meal date</small><b>{formatDate(date)}</b></div>
            <div><small>Meal status</small><b>{mealLabels[meal.status]}</b></div>
            <div><small>Service time</small><b>{timeLabel(meal.service_at)}</b></div>
            <div><small>Skip cutoff</small><b>{timeLabel(meal.cutoff_at)}</b></div></section>
          <div className="checkout-warning"><LockKeyhole size={20} /><div><b>Policy under review</b>
            <p>Daily service overrides and delivery eligibility are pending approval.</p></div></div>
          <section className="checkout-card"><h2>Daily Service Preference</h2><p>Demo service default is dine-in.</p>
            <fieldset className="checkout-options" disabled><legend className="visually-hidden">Service preference</legend>
              {['Dine-in', 'Takeaway', 'Tiffin Delivery'].map((label, index) => <label className={index === 0 ? 'option-selected' : ''} key={label}>
                <input type="radio" name="service" defaultChecked={index === 0} />{label}</label>)}</fieldset>
            <Link className="action-outline" to="/customer/calendar">Back to calendar</Link></section></>}
    </main></div>
}
