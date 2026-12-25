import { useEffect, useRef, useState } from 'react'
import { AlertCircle, Camera, CameraOff } from 'lucide-react'
import { useToast } from '../feedback/ToastProvider'
import { classifyCameraError } from './qrFeedback'

const DUPLICATE_NOTICE_COOLDOWN_MS = 4000

export default function AttendanceScanner({ onScan, onDuplicate, onUseManual, busy }) {
  const [scanning, setScanning] = useState(false)
  const [ready, setReady] = useState(false)
  const [cameraIssue, setCameraIssue] = useState(null)
  const [duplicateNotice, setDuplicateNotice] = useState('')
  const { notify } = useToast()
  const video = useRef(null)
  const scanState = useRef({ onScan, onDuplicate, busy, notify })
  useEffect(() => { scanState.current = { onScan, onDuplicate, busy, notify } }, [onScan, onDuplicate, busy, notify])

  useEffect(() => {
    if (!scanning) return
    let disposed = false
    let stream
    let timer
    let processing = false
    let lastCode = ''
    let lastDuplicateAt = 0
    const player = video.current

    async function start() {
      try {
        if (!window.isSecureContext) {
          throw Object.assign(new Error('Insecure context'), { name: 'SecurityError' })
        }
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error('Camera unavailable')
        }
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 640 }, height: { ideal: 480 } }, audio: false,
        })
        if (disposed) { stream.getTracks().forEach(track => track.stop()); return }
        player.srcObject = stream
        await player.play()
        const { default: jsQR } = await import('jsqr')
        if (disposed) return
        const canvas = document.createElement('canvas')
        const context = canvas.getContext('2d', { willReadFrequently: true })
        if (!context) throw new Error('QR decoding unavailable')
        setReady(true)
        timer = setInterval(async () => {
          if (disposed || processing || scanState.current.busy || player.readyState < 2 || !player.videoWidth) return
          try {
            const scale = Math.min(1, 720 / Math.max(player.videoWidth, player.videoHeight))
            const width = Math.max(1, Math.round(player.videoWidth * scale))
            const height = Math.max(1, Math.round(player.videoHeight * scale))
            if (canvas.width !== width) canvas.width = width
            if (canvas.height !== height) canvas.height = height
            context.drawImage(player, 0, 0, canvas.width, canvas.height)
            const frame = context.getImageData(0, 0, canvas.width, canvas.height)
            const code = jsQR(frame.data, frame.width, frame.height, { inversionAttempts: 'dontInvert' })
            if (!code) return
            if (code.data === lastCode) {
              const now = Date.now()
              if (now - lastDuplicateAt >= DUPLICATE_NOTICE_COOLDOWN_MS) {
                lastDuplicateAt = now
                setDuplicateNotice('This QR code was already scanned. Ask the next customer to show their QR, or use manual verification.')
                scanState.current.onDuplicate?.(code.data)
              }
              return
            }
            lastCode = code.data
            lastDuplicateAt = 0
            setDuplicateNotice('')
            processing = true
            await scanState.current.onScan(code.data)
          } catch {
            if (!disposed) {
              const issue = {
                title: 'Camera scanning stopped',
                detail: 'Restart the camera to scan again, or use manual verification.',
              }
              setCameraIssue(issue)
              scanState.current.notify(issue.title, 'warning', issue.detail)
              setScanning(false)
            }
          } finally { processing = false }
        }, 200)
      } catch (err) {
        if (!disposed) {
          const issue = classifyCameraError(err, window.isSecureContext)
          setCameraIssue(issue)
          scanState.current.notify(issue.title, 'warning', issue.detail)
          setScanning(false)
        }
      }
    }
    start()
    return () => {
      disposed = true
      clearInterval(timer)
      stream?.getTracks().forEach(track => track.stop())
      if (player) player.srcObject = null
    }
  }, [scanning])

  function toggle() {
    setCameraIssue(null)
    setDuplicateNotice('')
    setReady(false)
    setScanning(value => !value)
  }

  return <div className="staff-scanner">
    <div className="staff-scanner-controls">
      <button type="button" className="action-primary staff-camera-button" onClick={toggle}>
        {scanning ? <CameraOff size={18} aria-hidden="true" /> : <Camera size={18} aria-hidden="true" />}
        {scanning ? 'Stop camera' : 'Start camera'}
      </button>
      {onUseManual && <button type="button" className="action-outline staff-manual-shortcut" onClick={onUseManual}>
        Use manual verification
      </button>}
    </div>
    {scanning && <div className="staff-camera-preview">
      <video ref={video} muted playsInline aria-label="QR scanner camera preview" />
      <p role="status">{ready ? 'Point the camera at the customer’s MealNexus attendance QR.' : 'Starting camera…'}</p>
    </div>}
    {duplicateNotice && <div className="staff-scanner-alert is-duplicate" role="status">
      <AlertCircle size={18} aria-hidden="true" />
      <div>
        <strong>Duplicate scan ignored</strong>
        <p>{duplicateNotice}</p>
      </div>
    </div>}
    {cameraIssue && <div className="staff-scanner-alert is-error" role="alert">
      <AlertCircle size={18} aria-hidden="true" />
      <div>
        <strong>{cameraIssue.title}</strong>
        <p>{cameraIssue.detail}</p>
        {onUseManual && <button type="button" className="action-outline staff-manual-shortcut" onClick={onUseManual}>
          Open manual verification
        </button>}
      </div>
    </div>}
  </div>
}
