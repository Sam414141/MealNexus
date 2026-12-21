import { useState } from 'react'
import { useToast, useToastState } from '../feedback/ToastProvider'
import { CalendarDays, Clock, CreditCard, LayoutDashboard, ShoppingBag, Truck, Users, Utensils, WalletCards } from 'lucide-react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import brand from '../customer/icons/brand.svg'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import './admin.css'

const links = [
  ['/admin/dashboard', 'Overview', LayoutDashboard],
  ['/admin/staff', 'Users & Staff', Users],
  ['/admin/plans', 'Plans & Subscriptions', WalletCards],
  ['/admin/menu', 'Daily Menu Editor', Utensils],
  ['/admin/scheduling', 'Scheduling & Credits', CalendarDays],
  ['/admin/timings', 'Service Timings', Clock],
  ['/admin/delivery', 'Delivery Settings', Truck],
  ['/admin/payments', 'Payments & Reports', CreditCard],
  ['/admin/orders', 'Regular food orders', ShoppingBag],
]

export default function AdminSidebar({ admin }) {
  const navigate = useNavigate()
  const { notify, clear } = useToast()
  const { pathname } = useLocation()
  const [error, setError] = useToastState()
  async function signOut() {
    try {
      await api.post('/auth/signout')
      clear()
      notify('Signed out successfully.', 'info')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }
  return <aside className="portal-sidebar admin-sidebar">
    <div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
      <div>MealNexus<small>Admin Console</small></div></div>
    <nav aria-label="Administrator navigation">{links.map(([path, label, Icon]) =>
      <NavLink key={path} to={path} className={path === '/admin/payments' && ['/admin/inventory', '/admin/reports'].includes(pathname) ? 'admin-nav-active' : undefined}>
        <Icon size={18} aria-hidden="true" />{label}</NavLink>)}</nav>
    <div className="portal-identity payment-identity"><div>{admin.full_name} (Admin)<small><Link to="/account/security">Change password</Link></small></div><button onClick={signOut}>Sign out</button>
      {error && <p className="inline-error">{error}</p>}</div>
  </aside>
}
