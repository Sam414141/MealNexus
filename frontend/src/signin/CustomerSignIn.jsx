import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import utensils from './assets/utensils.svg'
import './signin.css'

export default function CustomerSignIn() {
  const navigate = useNavigate()
  const location = useLocation()
  const [notice, setNotice] = useState(location.state?.registered ? 'Account created. Sign in to continue.' : '')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setNotice('')
    try {
      const { data } = await api.post('/auth/signin', {
        identifier: fields.get('identifier'), password: fields.get('password'),
        remember: fields.has('remember'),
      })
      navigate(data.role === 'admin' ? '/admin/dashboard' : '/customer/dashboard', { replace: true })
    } catch (error) {
      setNotice(authError(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="signin">
      <div className="signin-panel">
        <div className="signin-brand">
          <span className="signin-mark"><img src={utensils} width="26" height="26" alt="" /></span>
          <h1>MealNexus</h1>
          <p>Integrated Mess Management · Annapurna Mess, Kothrud</p>
        </div>
        <section className="signin-card" aria-labelledby="signin-title">
          <div>
            <h2 id="signin-title">Sign in to your account</h2>
            <p>Access your Customer, Staff, or Admin workspace</p>
          </div>
          <form method="post" onSubmit={submit} onChange={() => setNotice('')}>
            <div className="signin-field">
              <label htmlFor="signin-identifier">Email or Mobile Number</label>
              <input id="signin-identifier" name="identifier" type="text" autoComplete="username" required
                autoCapitalize="none" spellCheck={false} placeholder="aditi.patil@mealnexus.in" />
            </div>
            <div className="signin-field">
              <div className="signin-row">
                <label htmlFor="signin-password">Password</label>
                <button className="signin-link" type="button" onClick={() => setNotice('Password recovery is not available yet.')}>Forgot password?</button>
              </div>
              <input id="signin-password" name="password" type="password" autoComplete="current-password" required placeholder="••••••••••" />
            </div>
            <label className="signin-remember"><input name="remember" type="checkbox" defaultChecked />Remember me on this device</label>
            <button className="signin-submit" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign In'}</button>
          </form>
          <div className="signin-info">
            <p>Your Customer, Staff, or Admin workspace opens automatically based on your verified account role.</p>
          </div>
          <div className="signin-notice" role="status">{notice}</div>
        </section>
        <p className="signin-footer">New to Annapurna Mess? <Link to="/register">Create account</Link></p>
      </div>
    </main>
  )
}
