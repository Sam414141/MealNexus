import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../api/client'
import { useToast } from './ToastProvider'

function notificationTone(item) {
  if (item.kind === 'reminder' || /low meal credits|credits exhausted|expiry reminder|problem/i.test(item.title + ' ' + item.message)) return 'warning'
  return item.kind === 'credit' && item.title === 'Lunch credit used' ? 'info' : 'success'
}

export default function CustomerNotificationToasts() {
  const active = useLocation().pathname.startsWith('/customer/')
  const { notify } = useToast()

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    let timer
    let running = false
    let latestId = null
    let customerId = null

    async function poll() {
      if (running || controller.signal.aborted) return
      clearTimeout(timer)
      if (!document.hidden) {
        running = true
        try {
          const { data } = await api.get('/customer/notifications', { signal: controller.signal })
          if (controller.signal.aborted) return
          if (data.customer.id === customerId && latestId !== null) {
            const arrivals = data.notifications.filter(item => !item.read && item.id > latestId)
            for (const item of arrivals.slice(0, 3).reverse()) notify(item.title, notificationTone(item), item.message)
            if (arrivals.length > 3) notify(`${arrivals.length - 3} more new notifications.`, 'info', 'Open Notifications to view all updates.')
          }
          customerId = data.customer.id
          latestId = data.through_id
        } catch {
          // Page-level requests handle session expiry and user-visible network failures.
        } finally { running = false }
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, 30000)
    }
    poll()
    function onVisibility() { if (!document.hidden) poll() }
    document.addEventListener('visibilitychange', onVisibility)
    return () => { controller.abort(); clearTimeout(timer); document.removeEventListener('visibilitychange', onVisibility) }
  }, [active, notify])
  return null
}
