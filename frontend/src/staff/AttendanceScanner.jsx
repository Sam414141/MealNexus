import { useEffect, useRef, useState } from 'react'
import { useToastState } from '../feedback/ToastProvider'
import { Camera, CameraOff } from 'lucide-react'

export default function AttendanceScanner({ onScan, busy }) {
  const [scanning, setScanning] = useState(false)
  const [ready, setReady] = useState(false)
  const [error, setError] = useToastState()
  const video = useRef(null)
  const scanState = useRef({ onScan, busy })
  useEffect(() => { scanState.current = { onScan, busy } }, [onScan, busy])

  useEffect(() => {
    if (!scanning) return
    let disposed = false
    let stream
    let timer
    let processing = false
    let lastCode = ''
    const player = video.current

    async function start() {
      try {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera unavailable')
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
            if (!code || code.data === lastCode) return
            lastCode = code.data
            processing = true
            await scanState.current.onScan(code.data)
          } catch {
            if (!disposed) {
              setError('Camera scanning stopped. Restart the camera or use manual verification.')
              setScanning(false)
            }
          } finally { processing = false }
        }, 200)
      } catch {
        if (!disposed) {
          setError('Camera is unavailable or permission was denied. Use a QR scanner input or manual booking verification below.')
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
    setError('')
    setReady(false)
    setScanning(value => !value)
  }

  return <div className="staff-scanner">
    <button type="button" className="action-primary staff-camera-button" onClick={toggle}>
      {scanning ? <CameraOff size={18} aria-hidden="true" /> : <Camera size={18} aria-hidden="true" />}
      {scanning ? 'Stop camera' : 'Start camera'}
    </button>
    {scanning && <div className="staff-camera-preview">
      <video ref={video} muted playsInline aria-label="QR scanner camera preview" />
      <p role="status">{ready ? 'Point the camera at the customer’s QR code.' : 'Starting camera…'}</p>
    </div>}
    {error && <p className="staff-error">{error}</p>}
  </div>
}
