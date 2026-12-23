import { useEffect, useState } from 'react'
import { AlertTriangle, RefreshCw, X } from 'lucide-react'
import { SESSION_EXPIRED_EVENT } from '@/api/sessionExpiry'

/** Appears when a call shows the Snowflake session ended, and offers a reload to sign in again. */
export function SessionExpiredBanner() {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const show = () => setVisible(true)
    window.addEventListener(SESSION_EXPIRED_EVENT, show)
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, show)
  }, [])

  if (!visible) return null

  return (
    <div
      role="alert"
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-3 border-b border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900 shadow dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"
    >
      <AlertTriangle size={16} className="shrink-0" />
      <span>Your Snowflake session may have expired, so some data could not load. Reload to sign in again.</span>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="flex items-center gap-1 rounded border border-amber-400 px-2 py-1 font-semibold hover:bg-amber-100 dark:border-amber-600 dark:hover:bg-amber-900"
      >
        <RefreshCw size={14} />
        Reload
      </button>
      <button
        type="button"
        aria-label="Dismiss"
        onClick={() => setVisible(false)}
        className="rounded p-1 hover:bg-amber-100 dark:hover:bg-amber-900"
      >
        <X size={14} />
      </button>
    </div>
  )
}
