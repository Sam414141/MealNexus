import { useId, useState } from 'react'
import { Menu, X } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError } from './api/client'
import { useToast } from './feedback/ToastProvider'
import brand from './customer/icons/brand.svg'

export default function PortalSidebar({ title, label, account, role, className = '', children }) {
  const menuId = useId()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const { notify, clear } = useToast()

  async function signOut() {
    setBusy(true)
    try {
      await api.post('/auth/signout')
      clear()
      notify('Signed out successfully.', 'info')
      navigate('/signin', { replace: true })
    } catch (err) {
      notify(authError(err), 'error')
      setBusy(false)
    }
  }

  return <aside className={'portal-sidebar ' + className} onKeyDown={event => {
    if (event.key === 'Escape' && open) {
      setOpen(false)
      event.currentTarget.querySelector('.portal-menu-toggle')?.focus()
    }
  }}>
    <div className="portal-sidebar-head">
      <div className="portal-brand"><span><img src={brand} width="20" height="20" alt="" /></span>
        <div>MealNexus<small>{title}</small></div></div>
      <button type="button" className="portal-menu-toggle" aria-label={open ? 'Close navigation' : 'Open navigation'}
        aria-expanded={open} aria-controls={menuId} onClick={() => setOpen(value => !value)}>
        {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
      </button>
    </div>
    <div className="portal-menu-content" id={menuId} data-open={open}>
      <nav aria-label={label} onClick={event => { if (event.target.closest('a')) setOpen(false) }}>{children}</nav>
      <div className="portal-identity">
        <div>{account.full_name}{role && ' (' + role + ')'}<small>{role
          ? <Link to="/account/security" onClick={() => setOpen(false)}>Change password</Link> : 'Kothrud Mess'}</small></div>
        <button type="button" disabled={busy} onClick={signOut}>{busy ? 'Signing out…' : 'Sign out'}</button>
      </div>
    </div>
  </aside>
}
