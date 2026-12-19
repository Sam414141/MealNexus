import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, authError, redirectForbidden } from '../api/client'

export default function AdminDashboard() {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const navigate = useNavigate()
  useEffect(() => {
    const controller = new AbortController()
    api.get('/admin/dashboard', { signal: controller.signal })
      .then(({ data }) => setName(data.full_name))
      .catch(err => {
        if (controller.signal.aborted) return
        if (err.response?.status === 401) navigate('/signin', { replace: true })
        else if (err.response?.status === 403) redirectForbidden(navigate)
        else setError(authError(err))
      })
    return () => controller.abort()
  }, [navigate])

  async function signOut() {
    try {
      await api.post('/auth/signout')
      navigate('/signin', { replace: true })
    } catch (err) {
      setError(authError(err))
    }
  }
  return <main className="signin"><section className="signin-card">
    <h1>Admin dashboard</h1>
    {name ? <><p>Signed in as {name}</p><Link to="/admin/payments">Manage counter payments</Link>
      <Link to="/admin/scheduling">Scheduling &amp; Credit Review</Link><Link to="/admin/menu">Daily Menu Editor</Link>
      <Link to="/admin/orders">Regular food orders</Link><Link to="/admin/staff">Manage staff accounts</Link>
      <button className="signin-submit" onClick={signOut}>Sign out</button></>
      : !error && <p role="status">Checking your session…</p>}
    {error && <p role="alert">{error}</p>}
  </section></main>
}
