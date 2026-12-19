import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import utensils from '../signin/assets/utensils.svg'
import '../signin/signin.css'
import './customer.css'

export default function Register() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const password = fields.get('password')
    if (password !== fields.get('confirmation')) {
      setError('Your passwords do not match.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/register', {
        full_name: fields.get('full_name'), email: fields.get('email'),
        mobile: fields.get('mobile'), password,
      })
      navigate('/signin', { replace: true, state: { registered: true } })
    } catch (err) {
      setError(authError(err))
    } finally {
      setBusy(false)
    }
  }

  return <main className="signin"><div className="signin-panel">
    <div className="signin-brand">
      <span className="signin-mark"><img src={utensils} width="26" height="26" alt="" /></span>
      <h1>Create account</h1>
      <p>Join MealNexus for prepaid lunch subscriptions and daily menus</p>
    </div>
    <section className="signin-card" aria-label="Customer registration">
      <form method="post" onSubmit={submit} onChange={() => setError('')}>
        <label className="signin-field">Full Name
          <input name="full_name" autoComplete="name" placeholder="Kavita Deshpande" maxLength="120" required />
        </label>
        <label className="signin-field">Email Address
          <input name="email" type="email" autoComplete="email" placeholder="kavita.deshpande@example.com" maxLength="254" required />
        </label>
        <label className="signin-field">Mobile Number
          <input name="mobile" type="tel" autoComplete="tel" placeholder="+91 98230 11450" maxLength="24" required />
          <span>Used for customer identification and contact (lunch reminders are sent via in-app &amp; email)</span>
        </label>
        <div className="password-pair">
          <label className="signin-field">Password
            <input name="password" type="password" autoComplete="new-password" minLength="8" maxLength="128" required />
          </label>
          <label className="signin-field">Confirm Password
            <input name="confirmation" type="password" autoComplete="new-password" minLength="8" maxLength="128" required />
          </label>
        </div>
        <button className="signin-submit" disabled={busy}>{busy ? 'Creating account…' : 'Create Account'}</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </section>
    <p className="signin-footer">Already have an account? <Link to="/signin">Sign In</Link></p>
  </div></main>
}
