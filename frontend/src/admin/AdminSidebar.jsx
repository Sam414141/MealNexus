import { CalendarDays, Clock, CreditCard, LayoutDashboard, ShoppingBag, Truck, Users, Utensils, WalletCards } from 'lucide-react'
import { NavLink, useLocation } from 'react-router-dom'
import PortalSidebar from '../PortalSidebar'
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
  const { pathname } = useLocation()
  return <PortalSidebar title="Admin Console" label="Administrator navigation" account={admin} role="Admin" className="admin-sidebar">
    {links.map(([path, label, Icon]) =>
      <NavLink key={path} to={path} className={path === '/admin/payments' && ['/admin/inventory', '/admin/reports', '/admin/refunds'].includes(pathname) ? 'admin-nav-active' : undefined}>
        <Icon size={18} aria-hidden="true" />{label}</NavLink>)}
  </PortalSidebar>
}
