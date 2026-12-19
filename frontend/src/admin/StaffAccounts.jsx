import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import usePortalData from '../api/usePortalData'
import '../customer/customer.css'
import '../customer/subscriptions.css'
import '../staff/staff.css'

export default function StaffAccounts() {
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/admin/staff', 'admin')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  async function create(event) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { data: staff } = await api.post('/admin/staff', {
        full_name: fields.get('full_name'), email: fields.get('email'),
        mobile: fields.get('mobile'), password: fields.get('password'),
      })
      setData(current => ({ ...current, staff: [...current.staff, staff] }))
      form.reset()
      setNotice('Staff account created. They can sign in with their assigned credentials.')
    } catch (err) {
      handleError(err)
    } finally {
      setBusy(false)
    }
  }
  if (!data) return <main className="portal-loading"><h1>Staff Accounts</h1>
    <p role="status">{error || 'Loading staff accounts…'}</p>{error && <button onClick={refresh}>Try again</button>}</main>
  return <div className="staff-portal"><header className="staff-header"><Link to="/admin/dashboard">Back to admin dashboard</Link></header>
    <main className="staff-main"><div><h1>Staff Accounts</h1><p>Administrator-only provisioning for kitchen and counter staff.</p></div>
      <section className="staff-panel"><h2>Create staff account</h2><form onSubmit={create}>
        <div className="staff-account-form">
          <label>Full name<input name="full_name" required maxLength={120} /></label>
          <label>Email<input name="email" required type="email" maxLength={254} /></label>
          <label>Mobile number<input name="mobile" required type="tel" maxLength={24} /></label>
          <label>Initial password<input name="password" required type="password" minLength={8} maxLength={128} autoComplete="new-password" /></label>
        </div><button className="action-primary" disabled={busy}>{busy ? 'Creating…' : 'Create Staff Account'}</button>
        {notice && <p role="status">{notice}</p>}{error && <p className="staff-error" role="alert">{error}</p>}
      </form></section>
      <section className="staff-panel"><h2>Staff directory</h2>{data.staff.length ? <div className="payment-table-wrap"><table className="payment-table">
        <thead><tr><th>Name</th><th>Email</th><th>Mobile</th></tr></thead>
        <tbody>{data.staff.map(row => <tr key={row.id}><td>{row.full_name}</td><td>{row.email}</td><td>{row.mobile || '—'}</td></tr>)}</tbody></table></div> :
        <p>No staff accounts provisioned.</p>}</section></main></div>
}
