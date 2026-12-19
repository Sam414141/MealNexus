import axios from 'axios'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api',
  timeout: 8000,
  withCredentials: true,
  headers: { 'X-MealNexus-Client': 'web' },
})

export function authError(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : 'Unable to reach MealNexus. Please try again.'
}

export function roleHome(role) {
  return role === 'staff' ? '/staff/kitchen' : role === 'admin' ? '/admin/dashboard' : '/customer/dashboard'
}

export async function redirectForbidden(navigate) {
  try {
    const { data } = await api.get('/auth/session')
    navigate(roleHome(data.role), { replace: true })
  } catch {
    navigate('/signin', { replace: true })
  }
}
