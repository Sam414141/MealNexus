import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError, roleHome } from '../api/client'
import usePortalData from '../api/usePortalData'
import CustomerSidebar from './CustomerSidebar'
import '../customer/customer.css'
import './profile.css'

export function PasswordForm() {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    if (fields.get('new_password') !== fields.get('confirm')) {
      setError('New passwords must match.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/password', { current_password: fields.get('current_password'), new_password: fields.get('new_password') })
      navigate('/signin', { replace: true, state: { notice: 'Password updated. Sign in again with your new password.' } })
    } catch (err) { setError(authError(err)) } finally { setBusy(false) }
  }
  return <form className="profile-form" onSubmit={submit}>
    <label>Current Password<input type="password" name="current_password" required maxLength={128} autoComplete="current-password" /></label>
    <label>New Password<input type="password" name="new_password" required minLength={8} maxLength={128} autoComplete="new-password" placeholder="At least 8 characters" /></label>
    <label>Confirm New Password<input type="password" name="confirm" required minLength={8} maxLength={128} autoComplete="new-password" placeholder="Re-enter new password" /></label>
    {error && <p role="alert" className="profile-error">{error}</p>}
    <button className="action-outline" disabled={busy}>{busy ? 'Updating…' : 'Update Password'}</button>
    <p>Updating your password signs you out of all devices.</p>
  </form>
}


function EmailPreferences({ customer, setData }) {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  async function requestVerification() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api.post('/customer/email/verify-request')
      setNotice('Check your registered email for the verification link.')
    } catch (err) { setError(authError(err)) } finally { setBusy(false) }
  }
  async function changePreference() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { data } = await api.post('/customer/email/preferences', { enabled: !customer.email_notifications_enabled })
      setData(current => ({ ...current, customer: { ...current.customer, ...data } }))
      setNotice(data.email_notifications_enabled ? 'Email alerts enabled.' : 'Email alerts disabled.')
    } catch (err) { setError(authError(err)) } finally { setBusy(false) }
  }
  return <section className="email-preferences">
    <h2>Email &amp; Notifications</h2>
    <p>Receive meal cutoff reminders, low-credit and expiry alerts, payment confirmations and order updates by email.</p>
    <div className="profile-form">
      <div className="email-status"><b>Email address</b><span className={'payment-status ' + (customer.email_verified ? 'paid' : 'pending')}>{customer.email_verified ? 'Verified' : 'Verification required'}</span></div>
      <p>{customer.email}</p>
      {!customer.email_verified && <button type="button" className="action-outline"
        disabled={busy || !customer.smtp_available} onClick={requestVerification}>Send verification email</button>}
      <div className="email-status"><b>Email notifications</b><span className={'payment-status ' + (customer.email_notifications_enabled ? 'paid' : '')}>
        {customer.email_notifications_enabled ? 'Enabled' : 'Disabled'}</span></div>
      <button type="button" className={customer.email_notifications_enabled ? 'action-outline' : 'action-primary'}
        disabled={busy || (!customer.email_notifications_enabled && (!customer.email_verified || !customer.email_notifications_available))}
        onClick={changePreference}>{customer.email_notifications_enabled ? 'Disable email alerts' : 'Enable email alerts'}</button>
      {!customer.smtp_available && <p>Email delivery is currently unavailable. In-app notifications continue to work.</p>}
      {customer.smtp_available && !customer.email_notifications_available && <p>The email notification service is currently unavailable.</p>}
      {notice && <p role="status">{notice}</p>}{error && <p className="profile-error" role="alert">{error}</p>}
    </div>
  </section>
}

export default function Profile() {
  const { data, setData, error, setError, handleError, refresh } = usePortalData('/customer/profile')
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  async function save(event) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await api.post('/customer/profile', Object.fromEntries(new FormData(form)))
      setData(result.data)
      form.elements.current_password.value = ''
      setNotice('Profile details saved.')
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  async function signOut() {
    setBusy(true)
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) { handleError(err) } finally { setBusy(false) }
  }
  if (!data) return <main className="portal-loading"><h1>Profile</h1><p role="status">{error || 'Loading profile…'}</p>
    {error && <button onClick={refresh}>Try again</button>}</main>
  const customer = data.customer
  return <div className="portal subscription-portal"><CustomerSidebar customer={customer} />
    <main className="portal-main profile-main"><div className="portal-heading"><div><h1>Profile</h1>
      <p>Manage your contact information, default tiffin delivery address and password.</p></div>
      <button onClick={signOut} disabled={busy}>Sign out</button></div>
      <div className="profile-grid">
        <section><h2>Personal &amp; Address Details</h2><form className="profile-form" onSubmit={save}>
          <label>Full Name<input name="full_name" defaultValue={customer.full_name} required maxLength={120} autoComplete="name" /></label>
          <label>Email Address<input name="email" type="email" defaultValue={customer.email} required maxLength={254} autoComplete="email" /></label>
          <label>Phone Number<input name="mobile" type="tel" defaultValue={customer.mobile || ''} required maxLength={24} autoComplete="tel" /></label>
          <label>Default Delivery Address (Single Address)<textarea name="delivery_address" defaultValue={customer.delivery_address || ''} maxLength={350} autoComplete="street-address" rows={2} /></label>
          <div className="profile-address-grid"><label>Locality<input name="delivery_locality" defaultValue={customer.delivery_locality || ''} maxLength={120} /></label>
            <label>PIN Code<input name="delivery_pincode" defaultValue={customer.delivery_pincode || ''} maxLength={6} pattern="[1-9][0-9]{5}" inputMode="numeric" autoComplete="postal-code" /></label></div>
          <p>Tiffin delivery is available in PIN codes approved by the mess. Changes to your profile apply to new delivery selections.</p>
          <label>Current Password to save profile<input name="current_password" required type="password" maxLength={128} autoComplete="current-password" /></label>
          {error && <p className="profile-error" role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <button className="action-primary" disabled={busy}>{busy ? 'Saving…' : 'Save Profile Details'}</button>
        </form></section>
        <div className="profile-side"><section><h2>Change Password</h2><PasswordForm /></section>
          <EmailPreferences customer={customer} setData={setData} /></div>
      </div>
    </main>
  </div>
}

export function AccountSecurity() {
  const { data, error, refresh } = usePortalData('/auth/session', 'account')
  return <main className="checkout-page"><header className="checkout-header"><div>
    <h1>Account security</h1><p>Change your MealNexus password.</p></div></header>
    <div className="checkout-main">{!data ? <p role="status">{error || 'Checking your session…'}
      {error && <button onClick={refresh}>Try again</button>}</p> : <section className="checkout-card">
      <h2>Change Password</h2><PasswordForm /><p><Link to={roleHome(data.role)}>Back to workspace</Link></p>
    </section>}</div></main>
}
