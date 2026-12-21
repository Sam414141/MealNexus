import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { api, authError, roleHome } from '../api/client'
import utensils from './assets/utensils.svg'
import './signin.css'

export default function CustomerSignIn() {
  const navigate = useNavigate()
  const location = useLocation()
  const [notice, setNotice] = useState(location.state?.notice || (location.state?.registered ? 'Account created. Sign in to continue.' : ''))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setNotice('')
    setError('')
    try {
      const { data } = await api.post('/auth/signin', {
        identifier: fields.get('identifier'), password: fields.get('password'),
        remember: fields.has('remember'),
      })
      navigate(roleHome(data.role), { replace: true })
    } catch (error) {
      setError(authError(error))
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
          <form method="post" onSubmit={submit}
            onChange={() => { setNotice(''); setError('') }}
            onInvalid={() => { setNotice(''); setError('Enter your email or mobile number and password.') }}>
            <div className="signin-field">
              <label htmlFor="signin-identifier">Email or Mobile Number</label>
              <input id="signin-identifier" name="identifier" type="text" autoComplete="username" required
                autoCapitalize="none" spellCheck={false} placeholder="aditi.patil@mealnexus.in" />
            </div>
            <div className="signin-field">
              <div className="signin-row">
                <label htmlFor="signin-password">Password</label>
                <Link className="signin-link" to="/forgot-password">Forgot password?</Link>
              </div>
              <input id="signin-password" name="password" type="password" autoComplete="current-password" required placeholder="••••••••••" />
            </div>
            <label className="signin-remember"><input name="remember" type="checkbox" defaultChecked />Remember me on this device</label>
            {error && <div className="signin-error" role="alert"><AlertCircle size={16} aria-hidden="true" /><span>{error}</span></div>}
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
