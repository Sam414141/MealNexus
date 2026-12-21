import { useEffect, useState } from 'react'
import { useToast, useToastState } from '../feedback/ToastProvider'
import { QrCode } from 'lucide-react'
import { api, authError } from '../api/client'
import './attendance-qr.css'

export default function AttendanceQr({ meal }) {
  const { notify } = useToast()
  const [pass, setPass] = useState(null)
  const [remaining, setRemaining] = useState(0)
  const [busy, setBusy] = useState(false)
  const [expired, setExpired] = useState(false)
  const [error, setError] = useToastState()

  useEffect(() => {
    if (!pass) return
    const tick = () => {
      const seconds = Math.max(0, Math.ceil((pass.expiresAt - Date.now()) / 1000))
      setRemaining(seconds)
      if (!seconds) { setExpired(true); setPass(null); notify('Attendance QR expired.', 'warning', 'Generate another code.') }
    }
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [pass, notify])

  async function showQr() {
    setBusy(true)
    setExpired(false)
    setError('')
    setPass(null)
    try {
      const bookingId = meal.booking_reference.slice(3)
      const { default: qrcode } = await import('qrcode-generator')
      const { data } = await api.post('/customer/attendance/' + bookingId + '/qr')
      const qr = qrcode(0, 'M')
      qr.addData(data.token)
      qr.make()
      const expiresAt = Date.parse(data.expires_at)
      setRemaining(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)))
      setPass({ image: qr.createDataURL(6, 24), expiresAt })
    } catch (err) { setError(authError(err)) } finally { setBusy(false) }
  }

  if (meal.attendance_verified_at) return <p role="status">Attendance verified for {meal.booking_reference}.</p>
  return <div className="attendance-qr">
    <p>Booking code: <b>{meal.booking_reference}</b></p>
    <p>Show your QR at the dining counter. It is valid for two minutes.</p>
    {pass && remaining > 0 && <div className="attendance-qr-image">
      <img src={pass.image} alt="Meal attendance QR code" width="246" height="246" />
      <p>Expires in {remaining}s</p>
    </div>}
    {expired && <p role="status">QR expired. Generate another code.</p>}
    <button type="button" className="action-primary attendance-qr-button" disabled={busy} onClick={showQr}>
      <QrCode size={18} aria-hidden="true" />{busy ? 'Generating…' : pass ? 'Generate new QR' : 'Show attendance QR'}
    </button>
    {error && <p className="checkout-error">{error}</p>}
  </div>
}
