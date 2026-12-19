import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, authError } from './client'

export default function usePortalData(path, role = 'customer') {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setError('')
    api.get(path, { signal: controller.signal }).then(response => {
      if (!controller.signal.aborted) setData(response.data)
    }).catch(err => {
      if (controller.signal.aborted) return
      if (err.response?.status === 401) navigate('/signin', { replace: true })
      else if (err.response?.status === 403) navigate(role === 'admin' ? '/customer/dashboard' : '/admin/dashboard', { replace: true })
      else setError(authError(err))
    })
    return () => controller.abort()
  }, [path, role, navigate, revision])

  function handleError(err) {
    if (err.response?.status === 401) navigate('/signin', { replace: true })
    else if (err.response?.status === 403) navigate(role === 'admin' ? '/customer/dashboard' : '/admin/dashboard', { replace: true })
    else setError(authError(err))
  }

  return { data, setData, error, setError, handleError, refresh: () => setRevision(value => value + 1) }
}
