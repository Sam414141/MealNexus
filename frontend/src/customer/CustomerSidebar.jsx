import { NavLink } from 'react-router-dom'
import { CalendarDays, History, Monitor, ShoppingBag, Utensils } from 'lucide-react'
import brand from './icons/brand.svg'
import overview from './icons/dashboard.svg'
import activity from './icons/activity.svg'
import profile from './icons/profile.svg'

export default function CustomerSidebar({ customer, dashboard = false }) {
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
        {dashboard && <>
          <a href="#activity"><img src={activity} alt="" />Recent activity</a>
          <a href="#account"><img src={profile} alt="" />My account</a>
        </>}
      </nav>
      <div className="portal-identity">{customer.full_name}<small>Kothrud Mess</small></div>
    </aside>
  )
}
