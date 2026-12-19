import { NavLink } from 'react-router-dom'
import { CalendarDays, History, Monitor, ShoppingBag, Utensils } from 'lucide-react'
import brand from './icons/brand.svg'
import overview from './icons/dashboard.svg'
import activity from './icons/activity.svg'
import profile from './icons/profile.svg'

export default function CustomerSidebar({ customer, unread = 0 }) {
  return (
    <aside className="portal-sidebar">
      <div className="portal-brand">
        <span><img src={brand} width="20" height="20" alt="" /></span>
        <div>MealNexus<small>Customer Portal</small></div>
      </div>
      <nav aria-label="Customer navigation">
        <NavLink to="/customer/dashboard"><img src={overview} alt="" />Dashboard</NavLink>
        <NavLink to="/customer/plans"><Monitor size={20} aria-hidden="true" />Meal Plans</NavLink>
        <NavLink to="/customer/calendar"><CalendarDays size={20} aria-hidden="true" />Meal Calendar</NavLink>
        <NavLink to="/customer/menu"><Utensils size={20} aria-hidden="true" />Daily Menu</NavLink>
        <NavLink to="/customer/orders"><ShoppingBag size={20} aria-hidden="true" />Order Food</NavLink>
        <NavLink to="/customer/history"><History size={20} aria-hidden="true" />Meal History</NavLink>
        <NavLink to="/customer/notifications"><img src={activity} alt="" />Notifications
          {unread > 0 && <span className="unread-badge" aria-label={unread + ' unread notifications'}>{unread}</span>}</NavLink>
        <NavLink to="/customer/profile"><img src={profile} alt="" />Profile</NavLink>
      </nav>
      <div className="portal-identity">{customer.full_name}<small>Kothrud Mess</small></div>
    </aside>
  )
}
