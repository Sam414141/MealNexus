import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import './toast.css'

const ToastContext = createContext(null)
const types = { success: CheckCircle2, error: AlertCircle, warning: AlertTriangle, info: Info }
const durations = { success: 5000, info: 6500, error: 8500, warning: 8500 }

function Toast({ item, dismiss }) {
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const Icon = types[item.tone]

  useEffect(() => {
    if (hovered || focused) return
    const timeout = setTimeout(() => dismiss(item.id), durations[item.tone])
    return () => clearTimeout(timeout)
  }, [item.id, item.tone, dismiss, hovered, focused])

  return <div className={'meal-toast toast-' + item.tone}
    onPointerEnter={() => setHovered(true)} onPointerLeave={() => setHovered(false)}
    onFocus={() => setFocused(true)} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false) }}>
    <span className="toast-icon"><Icon size={20} aria-hidden="true" /></span>
    <div className="toast-copy" role={item.tone === 'error' || item.tone === 'warning' ? 'alert' : 'status'}>
      <p className="toast-message">{item.message}</p>{item.detail && <p className="toast-detail">{item.detail}</p>}
    </div>
    <button className="toast-close" type="button" aria-label="Dismiss notification" onClick={() => dismiss(item.id)}>
      <X size={18} aria-hidden="true" />
    </button>
  </div>
}

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const nextId = useRef(0)
  const notify = useCallback((message, tone = 'info', detail = '') => {
    if (!message) return
    const item = { id: ++nextId.current, message, tone: Object.hasOwn(types, tone) ? tone : 'info', detail }
    setItems(current => current.some(row => row.message === message && row.tone === item.tone && row.detail === detail)
      ? current : [...current.slice(-3), item])
  }, [])
  const dismiss = useCallback(id => setItems(current => current.filter(item => item.id !== id)), [])
  const clear = useCallback(() => setItems([]), [])
  const context = useMemo(() => ({ notify, clear }), [notify, clear])

  useEffect(() => {
    function invalid(event) {
      if (!event.target.form || event.target.form.dataset.toastValidation === 'custom') return
      notify('Check the highlighted field and enter the required information.', 'error')
    }
    document.addEventListener('invalid', invalid, true)
    return () => document.removeEventListener('invalid', invalid, true)
  }, [notify])

  return <ToastContext.Provider value={context}>
    {children}
    <div className="toast-stack" aria-label="Toast notifications">
      {items.map(item => <Toast key={item.id} item={item} dismiss={dismiss} />)}
    </div>
  </ToastContext.Provider>
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) throw new Error('ToastProvider is required.')
  return context
}

// The feedback state remains available to forms that need an inline error or a completed instruction.
export function useToastState(initial = '', tone = 'error') {
  const [message, setMessage] = useState(initial)
  const show = useToastMessage(tone, initial)
  const update = useCallback((value, overrideTone) => {
    setMessage(value)
    show(value, overrideTone)
  }, [show])
  return [message, update]
}

export function useToastMessage(tone = 'success', initial = '', initialTone = tone) {
  const { notify } = useToast()
  const initialMessage = useRef(initial)
  useEffect(() => {
    if (!initialMessage.current) return
    const message = initialMessage.current
    initialMessage.current = ''
    notify(message, initialTone)
  }, [notify, initialTone])
  return useCallback((message, overrideTone = tone) => notify(message, overrideTone), [notify, tone])
}
