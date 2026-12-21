import { useState } from 'react'
import { useToastMessage } from '../feedback/ToastProvider'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { AdminShell, AdminTabs, PanelHeading, Table, Tag } from './AdminShared'

export default function InventoryAdmin() {
  const state = usePortalData('/admin/inventory', 'admin')
  const { data, refresh, setError, handleError } = state
  const [editing, setEditing] = useState(null)
  const [busy, setBusy] = useState(false)
  const showNotice = useToastMessage()
  async function save(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api.post('/admin/inventory' + (editing.id ? '/' + editing.id : ''),
        editing.id ? { ...fields, version: editing.version } : fields)
      showNotice('Ingredient stock saved.')
      setEditing(null)
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  return <AdminShell {...state} title="Payments, Inventory & Reports" subtitle="Review transactions, basic ingredient stock levels and operational summaries.">
    <AdminTabs />
    {editing && <section><h2>{editing.id ? 'Edit stock · ' + editing.name : 'Add ingredient'}</h2>
      <form className="admin-form" key={editing.id || 'new'} onSubmit={save}>
        {!editing.id && <><label>Ingredient<input name="name" required maxLength={100} /></label>
          <label>Unit<input name="unit" required maxLength={20} placeholder="kg, L, pieces" /></label></>}
        <label>Current quantity<input name="quantity" type="number" required min="0" max="999999999.999" step="0.001" defaultValue={editing.quantity} /></label>
        <label>Reorder level<input name="reorder_level" type="number" required min="0" max="999999999.999" step="0.001" defaultValue={editing.reorder_level} /></label>
        <label>Reason<input name="reason" required maxLength={300} placeholder="Stock received or stock count" /></label>
        <div className="admin-actions"><button type="button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
          <button className="action-primary" disabled={busy}>{busy ? 'Saving…' : 'Save stock'}</button></div>
      </form></section>}
    <section><PanelHeading title="Basic Ingredient Stock"><button className="action-primary" onClick={() => setEditing({})}>Add Ingredient</button></PanelHeading>
      <Table columns={['Ingredient', 'Current Qty', 'Unit', 'Reorder Level', 'Stock Status', 'Last Updated', 'Action']} hasRows={data?.items.length}
        empty="No ingredients added. Add your first ingredient to track stock.">
        {data?.items.map(item => <tr key={item.id}><td><b>{item.name}</b></td><td>{Number(item.quantity)}</td><td>{item.unit}</td>
          <td>{Number(item.reorder_level)} {item.unit}</td><td><Tag tone={item.low_stock ? 'closed' : 'active'}>{item.low_stock ? 'Low Stock' : 'Sufficient Stock'}</Tag></td>
          <td>{new Date(item.updated_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })}</td>
          <td><button disabled={busy} onClick={() => setEditing(item)}>Edit Stock</button></td></tr>)}</Table>
    </section>
  </AdminShell>
}
