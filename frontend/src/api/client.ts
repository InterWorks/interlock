import axios from 'axios'
import { isSessionInterruption, SESSION_EXPIRED_EVENT } from './sessionExpiry'

// Same-origin ('') in production builds, where FastAPI serves the SPA and the API
// together. VITE_API_URL overrides it; the dev server defaults to the local backend.
export const API_BASE_URL: string =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
  'Content-Type': 'application/json',
  },
})

// Global error handling: log every failure, and tell the app when the session has ended so
// it can ask the user to reload instead of leaving pages quietly broken.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('API Error:', error.response?.data || error.message)
    if (isSessionInterruption(error)) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    return Promise.reject(error)
  }
)
