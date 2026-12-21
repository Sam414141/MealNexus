import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { formatDate, rupees, statusLabels } from '../customer/subscriptionUtils'
import { AdminShell, PanelHeading, Table, Tag } from './AdminShared'

export default function PlansAdmin() {
  const state = usePortalData('/admin/plans', 'admin')
  const { data, refresh, handleError, setError } = state
  const [editing, setEditing] = useState(null)
  const [filter, setFilter] = useState('all')
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  async function save(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await api.post('/admin/plans' + (editing.key ? '/' + editing.key : ''), {
        name: fields.get('name'), price_rupees: Number(fields.get('price_rupees')), credits: Number(fields.get('credits')),
        days: Number(fields.get('days')), active: fields.has('active'), version: editing.version || null,
        ...(!editing.key ? { request_id: editing.request_id } : {}),
      })
      showNotice('Meal plan saved.')
      setEditing(null)
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  const rows = data?.subscriptions.filter(row => filter === 'all' || row.status === filter) || []
  return <AdminShell {...state} title="Plans & Subscriptions" subtitle="Configure prepaid lunch plans and monitor customer subscriptions."
    action={<button className="action-primary" onClick={() => setEditing({ active: true, request_id: crypto.randomUUID() })}>Create Meal Plan</button>}>
    {editing && <section><h2>{editing.key ? 'Edit meal plan' : 'Create meal plan'}</h2>
      <form className="admin-form" key={editing.key || 'new'} onSubmit={save}>
        <label>Plan name<input name="name" required maxLength={64} defaultValue={editing.name} /></label>
        <label>Price (₹)<input name="price_rupees" type="number" required min="1" max="1000000" defaultValue={editing.price_rupees} /></label>
        <label>Lunch credits<input name="credits" type="number" required min="1" max="366" defaultValue={editing.credits} /></label>
        <label>Validity (days)<input name="days" type="number" required min="1" max="366" defaultValue={editing.days} /></label>
        <label className="admin-check"><input name="active" type="checkbox" defaultChecked={editing.active} />Available to customers</label>
        <div className="admin-actions"><button type="button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
          <button className="action-primary" disabled={busy}>{busy ? 'Saving…' : 'Save plan'}</button></div>
      </form></section>}
    <section><PanelHeading title="Meal Plans"><small>Edits apply to new purchases only. Existing subscriptions preserve their terms.</small></PanelHeading>
      <Table columns={['Plan Name', 'Price', 'Credits', 'Validity', 'Status', 'Action']} hasRows={data?.plans.length}>
        {data?.plans.map(plan => <tr key={plan.key}><td><b>{plan.name}</b></td><td>{rupees(plan.price_rupees)}</td>
          <td>{plan.credits} lunches</td><td>{plan.days} calendar days</td>
          <td><Tag tone={plan.active ? 'active' : 'closed'}>{plan.active ? 'Available' : 'Inactive'}</Tag></td>
          <td><button disabled={busy} onClick={() => setEditing(plan)}>Edit Plan</button></td></tr>)}</Table>
    </section>
    <section><PanelHeading title="Customer Subscriptions"><label>Status<select value={filter} onChange={event => setFilter(event.target.value)}>
      <option value="all">All statuses</option>{Object.entries(statusLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label></PanelHeading>
      <Table columns={['Customer', 'Plan', 'Start – Expiry', 'Remaining', 'Status']} hasRows={rows.length}>
        {rows.map(row => <tr key={row.id}><td>{row.customer_name}</td><td>{row.plan_name}</td><td>{formatDate(row.starts_on)} – {formatDate(row.ends_on)}</td>
          <td>{row.confirmed_at ? row.remaining_credits + ' / ' + row.credits : '—'}</td>
          <td><Tag tone={row.status === 'active' && row.remaining_credits === 0 ? 'pending' : row.status}>
            {row.status === 'active' && row.remaining_credits === 0 ? 'Exhausted' : statusLabels[row.status] || row.status}</Tag></td></tr>)}</Table>
    </section>
  </AdminShell>
}
