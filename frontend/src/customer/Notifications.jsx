import { useState } from 'react'
import { Bell, CalendarCheck, Clock3, CreditCard, ShoppingBag } from 'lucide-react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { useToast } from '../feedback/ToastProvider'
import CustomerSidebar from './CustomerSidebar'
import './profile.css'

const icons = { reminder: Clock3, plan: CreditCard, skip: CalendarCheck, credit: CreditCard, order: ShoppingBag }

export function NoticeList({ items }) {
  return items.length ? <ul className="notice-list">{items.map(item => {
    const Icon = icons[item.kind] || Bell
    return <li key={item.id} className={item.read ? '' : 'notice-unread'}>
      <span className={'notice-icon notice-' + item.kind}><Icon size={19} aria-hidden="true" /></span>
      <div><b>{!item.read && <span className="notice-dot" aria-label="Unread" />}{item.title}</b><p>{item.message}</p></div>
      <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata',
        day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })}</time>
    </li>
  })}</ul> : <p>No notifications yet.</p>
}

export default function Notifications() {
  const { notify } = useToast()
  const { data, error, handleError, setError, refresh } = usePortalData('/customer/notifications')
  const [busy, setBusy] = useState(false)
  async function markRead() {
    setBusy(true)
    setError('')
    try {
      await api.post('/customer/notifications/read', { through_id: data.through_id })
      notify('Notifications marked as read.', 'success')
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  if (!data) return <main className="portal-loading"><h1>Notifications</h1><p role="status">{error || 'Loading notifications…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>
  return <div className="portal subscription-portal"><CustomerSidebar customer={data.customer} unread={data.unread} />
    <main className="portal-main profile-main">
      <div className="portal-heading"><div><h1>Notifications</h1><p>In-app alerts for cutoff reminders, credits, expiry and order updates.</p></div>
        <button className="action-outline" disabled={busy || !data.unread} onClick={markRead}>{busy ? 'Marking…' : 'Mark All as Read'}</button>
      </div>
      {error && <p className="profile-error">{error}</p>}
      <section className="notice-panel"><NoticeList items={data.notifications} /></section>
    </main>
  </div>
}
