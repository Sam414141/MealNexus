import { useState } from 'react'
import { useToast, useToastMessage } from '../feedback/ToastProvider'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, authError, roleHome } from '../api/client'
import utensils from './assets/utensils.svg'
import './signin.css'

export default function CustomerSignIn() {
  const navigate = useNavigate()
  const location = useLocation()
  useToastMessage('success', location.state?.notice || (location.state?.registered ? 'Account created. Sign in to continue.' : ''))
  const { notify, clear } = useToast()
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    try {
      const { data } = await api.post('/auth/signin', {
        identifier: fields.get('identifier'), password: fields.get('password'),
        remember: fields.has('remember'),
      })
      clear()
      notify('Welcome back to MealNexus!', 'success')
      navigate(roleHome(data.role), { replace: true })
    } catch (error) {
      notify(authError(error), 'error')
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
        </div>
        <section className="signin-card" aria-labelledby="signin-title">
          <h2 id="signin-title">Sign in to your account</h2>
          <form method="post" onSubmit={submit} data-toast-validation="custom"
            onInvalid={event => { event.preventDefault(); notify('Enter your email or mobile number and password.', 'error') }}>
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
            <button className="signin-submit" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign In'}</button>
          </form>
        </section>
        <p className="signin-footer">New to Annapurna Mess? <Link to="/register">Create account</Link></p>
      </div>
    </main>
  )
}
