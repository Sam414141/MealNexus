import { useEffect, useState } from 'react'
import { useToastState } from '../feedback/ToastProvider'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'
import utensils from './assets/utensils.svg'
import './signin.css'

export default function EmailVerification() {
  const location = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get('token') || '')
  const [busy, setBusy] = useState(false)
  const [verified, setVerified] = useState(false)
  const [notice, setNotice] = useToastState('', 'success')
  useEffect(() => {
    if (location.hash) navigate('/verify-email', { replace: true })
  }, [location.hash, navigate])

  async function confirm() {
    setBusy(true)
    setNotice('')
    try {
      await api.post('/auth/verify-email', { token })
      setVerified(true)
      setNotice('Email verified. You can enable email alerts in Profile.')
    } catch (err) { setNotice(authError(err), 'error') } finally { setBusy(false) }
  }

  return <main className="signin"><div className="signin-panel">
    <div className="signin-brand"><span className="signin-mark"><img src={utensils} width="26" height="26" alt="" /></span>
      <h1>Verify email</h1><p>MealNexus · Email verification</p></div>
    <section className="signin-card">
      <h2>Confirm your email address</h2>
      {token && !verified ? <button className="signin-submit" disabled={busy} onClick={confirm}>{busy ? 'Verifying…' : 'Verify email'}</button> :
        !verified && <p>This verification link is missing its token. Request another link from your profile.</p>}
      {notice && <p className={verified ? '' : 'inline-error'}>{notice}</p>}
      <Link to="/customer/profile">Go to profile</Link>
    </section>
  </div></main>
}
