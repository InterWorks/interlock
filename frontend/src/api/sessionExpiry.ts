import { isAxiosError } from 'axios'

// Fired on window when a call shows the user's Snowflake session is no longer usable.
export const SESSION_EXPIRED_EVENT = 'interlock:session-expired'

/**
 * Whether a failed request means the signed-in session ended, rather than the request
 * itself being wrong.
 *
 * Two cases look like this. The API answers 401 when the app's Snowflake session expired.
 * And when Snowflake's gateway has lost the browser's sign-in it replies with a login
 * redirect the browser cannot follow, which Axios reports as a network error with no response.
 */
export function isSessionInterruption(error: unknown): boolean {
  if (!isAxiosError(error)) return false
  if (error.response) return error.response.status === 401
  return error.code === 'ERR_NETWORK'
}
