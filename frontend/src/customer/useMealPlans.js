import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, authError } from '../api/client'

export default function useMealPlans() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    api.get('/customer/plans', { signal: controller.signal })
      .then(response => {
        if (!controller.signal.aborted) setData(response.data)
      })
      .catch(err => {
        if (controller.signal.aborted) return
        if (err.response?.status === 401) navigate('/signin', { replace: true })
        else if (err.response?.status === 403) navigate('/admin/dashboard', { replace: true })
        else setError(authError(err))
      })
    return () => controller.abort()
  }, [navigate, revision])

  return { data, error, refresh: () => { setError(''); setRevision(previous => previous + 1) } }
}
