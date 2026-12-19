import { useState } from 'react'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import { AdminShell, Table, Tag } from './AdminShared'

export default function StaffAccounts() {
  const state = usePortalData('/admin/users', 'admin')
  const { data, setError, handleError, refresh } = state
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('all')
  const [editing, setEditing] = useState(null)
  const [statusTarget, setStatusTarget] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  async function save(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api.post(editing.id ? '/admin/users/' + editing.id : '/admin/staff', fields)
      setNotice(editing.id ? 'Account details saved.' : 'Staff account created.')
      setEditing(null)
      refresh()
    } catch (err) {
      handleError(err)
    } finally { setBusy(false) }
  }
  async function changeStatus() {
    setBusy(true)
    setError('')
    try {
      await api.post('/admin/users/' + statusTarget.id + '/status', { active: !statusTarget.active })
      setNotice(statusTarget.active ? 'Account deactivated and sessions revoked.' : 'Account reactivated.')
      setStatusTarget(null)
      refresh()
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  const rows = data?.users.filter(user => (role === 'all' || role === user.role) &&
    [user.full_name, user.email, user.mobile || ''].some(value => value.toLowerCase().includes(search.toLowerCase()))) || []
  return <AdminShell {...state} title="User & Staff Management"
    subtitle="Manage customer, staff and administrator accounts. Create staff accounts and control access."
    action={<button className="action-primary" onClick={() => setEditing({})}>Create Staff Account</button>}>
    {notice && <p role="status">{notice}</p>}
    {editing && <section><h2>{editing.id ? 'Edit account' : 'Create staff account'}</h2>
      <form className="admin-form" key={editing.id || 'new'} onSubmit={save}>
        <label>Full name<input name="full_name" required maxLength={120} defaultValue={editing.full_name} /></label>
        <label>Email<input name="email" required type="email" maxLength={254} defaultValue={editing.email} /></label>
        <label>Mobile number<input name="mobile" required={!editing.id} type="tel" maxLength={24} defaultValue={editing.mobile || ''} /></label>
        {!editing.id && <label>Initial password<input name="password" required type="password" minLength={8} maxLength={128} autoComplete="new-password" /></label>}
        <div className="admin-actions"><button type="button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button>
          <button className="action-primary" disabled={busy}>{busy ? 'Saving…' : editing.id ? 'Save account' : 'Create Staff Account'}</button></div>
      </form></section>}
    <section className="admin-filter"><label>Search accounts<input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search by name, email or phone" /></label>
      <label>Role<select value={role} onChange={event => setRole(event.target.value)}>{['all', 'customer', 'staff', 'admin'].map(value =>
        <option key={value} value={value}>{value === 'all' ? 'All Roles' : value}</option>)}</select></label></section>
    <section><Table columns={['Name', 'Email & Phone', 'Role', 'Status', 'Actions']} hasRows={rows.length}>
      {rows.map(user => <tr key={user.id}><td><b>{user.full_name}</b></td><td>{user.email}<small>{user.mobile || '—'}</small></td>
        <td><Tag tone={user.role === 'admin' ? 'active' : user.role === 'staff' ? 'pending' : ''}>{user.role}</Tag></td>
        <td><Tag tone={user.active ? 'active' : 'closed'}>{user.active ? 'Active' : 'Inactive'}</Tag></td>
        <td>{user.role === 'admin' ? 'Protected' : <div className="admin-actions"><button disabled={busy} onClick={() => setEditing(user)}>Edit</button>
          <button disabled={busy} className={user.active ? 'admin-danger' : ''} onClick={() => setStatusTarget(user)}>{user.active ? 'Deactivate' : 'Reactivate'}</button></div>}</td></tr>)}
    </Table>
      {statusTarget && <div className="payment-confirm"><b>{statusTarget.active ? 'Deactivate' : 'Reactivate'} {statusTarget.full_name}?</b>
        <div className="admin-actions"><button disabled={busy} onClick={() => setStatusTarget(null)}>Cancel</button>
          <button className="action-primary" disabled={busy} onClick={changeStatus}>Confirm</button></div></div>}
    </section>
  </AdminShell>
}
