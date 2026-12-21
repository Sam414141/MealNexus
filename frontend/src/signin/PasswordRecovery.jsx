import { useEffect, useState } from 'react'
import { useToastState } from '../feedback/ToastProvider'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import utensils from './assets/utensils.svg'
import './signin.css'

export default function PasswordRecovery({ reset = false }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get('token') || '')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useToastState('', 'success')
  const [sent, setSent] = useState(false)
  useEffect(() => {
    if (reset && location.hash) navigate('/reset-password', { replace: true })
  }, [reset, location.hash, navigate])
  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    if (reset && fields.get('password') !== fields.get('confirm')) {
      setNotice('New passwords must match.', 'error')
      return
    }
    setBusy(true)
    setNotice('')
    try {
      if (reset) {
        await api.post('/auth/reset-password', { token, new_password: fields.get('password') })
        navigate('/signin', { replace: true, state: { notice: 'Password reset. Sign in with your new password.' } })
      } else {
        await api.post('/auth/forgot-password', { identifier: fields.get('identifier') })
        setSent(true)
        setNotice('Reset link requested. If your email belongs to an eligible customer account, check your inbox and spam folder.')
      }
    } catch (err) { setNotice(authError(err), 'error') } finally { setBusy(false) }
  }
  return <main className="signin"><div className="signin-panel">
    <div className="signin-brand"><span className="signin-mark"><img src={utensils} width="26" height="26" alt="" /></span>
      <h1>{reset ? 'Reset password' : 'Forgot password'}</h1><p>MealNexus · Account recovery</p></div>
    <section className="signin-card">
      <h2>{reset ? 'Choose a new password' : 'Recover your customer account'}</h2>
      {!reset && <p>Staff and administrators can contact the mess administrator for account recovery.</p>}
      {reset && !token ? <p>This link is missing its recovery token. <Link to="/forgot-password">Request a new link</Link>.</p> : !sent &&
        <form onSubmit={submit} aria-busy={busy}>
          {!reset ? <div className="signin-field"><label htmlFor="recovery-identifier">Email Address</label>
            <input id="recovery-identifier" name="identifier" type="email" required maxLength={254} autoComplete="email" /></div> : <>
              <div className="signin-field"><label htmlFor="recovery-password">New password</label>
                <input id="recovery-password" name="password" type="password" required minLength={8} maxLength={128} autoComplete="new-password" /></div>
              <div className="signin-field"><label htmlFor="recovery-confirm">Confirm new password</label>
                <input id="recovery-confirm" name="confirm" type="password" required minLength={8} maxLength={128} autoComplete="new-password" /></div>
            </>}
          <button className="signin-submit" disabled={busy}>{busy ? 'Working…' : reset ? 'Reset password' : 'Send reset link'}</button>
        </form>}
      {notice && <p className={sent ? '' : 'inline-error'}>{notice}</p>}
      {sent && <button type="button" className="signin-submit" onClick={() => { setSent(false); setNotice('') }}>Request another link</button>}
      <Link to="/signin">Back to sign in</Link>
    </section>
  </div></main>
}
