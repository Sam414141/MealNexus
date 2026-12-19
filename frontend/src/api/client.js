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
