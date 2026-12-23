import { Link } from 'react-router-dom'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees } from '../customer/subscriptionUtils'
import { AdminShell, Metric, PanelHeading, Tag } from './AdminShared'

export default function AdminDashboard() {
  const state = usePortalData('/admin/overview', 'admin')
  const { data } = state
  return <AdminShell {...state} title="Admin Overview Dashboard"
    subtitle={data ? 'Operational summary for ' + formatDate(data.today) : 'Operational summary'}
    action={data && <span className="admin-date">Today {formatDate(data.today)}</span>}>
    {data && <>
      <div className="admin-metrics overview-metrics">
        <Metric label="Customers / Active Plans" value={data.customers + ' / ' + data.active_plans} detail="Enabled customers and current plans" />
        <Metric label="Scheduled / Charged Today" value={data.scheduled + ' / ' + data.charged} detail={data.attended + ' verified attendances'} />
        <Metric label="Pending Kitchen Orders" value={data.pending_kitchen} detail="Subscription + regular combined" />
        <Metric label="Net Revenue (MTD)" value={rupees(data.total_revenue)} detail={rupees(data.subscription_revenue) + ' plans · ' + rupees(data.regular_revenue) + ' regular'} />
      </div>
      <div className="admin-grid">
        <section><PanelHeading title="Low-Stock Alerts" link={['/admin/inventory', 'Manage stock']} />
          {data.low_stock.length ? <ul className="admin-list">{data.low_stock.map(item => <li key={item.id}>
            <b>{item.name}</b><Tag tone="closed">{item.quantity} {item.unit} (min {item.reorder_level})</Tag></li>)}</ul> : <p>No low-stock alerts.</p>}
        </section>
        <section><PanelHeading title="Operational Notifications" link={['/admin/scheduling', 'Review scheduling']} />
          <ul className="admin-list"><li><Link to="/admin/scheduling">{data.eligible_corrections} eligible credit corrections</Link></li><li><Link to="/admin/payments">{data.pending_subscriptions} subscription payments awaiting confirmation</Link></li>
            <li><Link to="/admin/reports">{data.charged} lunches charged today · {data.attended} verified attendances</Link></li>
            <li><Link to="/admin/orders">{data.pending_kitchen} committed kitchen orders awaiting completion</Link></li></ul>
        </section>
      </div>
    </>}
  </AdminShell>
}
