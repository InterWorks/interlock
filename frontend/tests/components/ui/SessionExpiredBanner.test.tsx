import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SESSION_EXPIRED_EVENT } from '@/api/sessionExpiry'
import { SessionExpiredBanner } from '@/components/ui/SessionExpiredBanner'

describe('SessionExpiredBanner', () => {
  it('is hidden until the session ends', () => {
    render(<SessionExpiredBanner />)

    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('appears when the session ends and can be dismissed', () => {
    render(<SessionExpiredBanner />)

    act(() => {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    })
    expect(screen.getByRole('alert')).toHaveTextContent('Your Snowflake session may have expired')
    expect(screen.getByRole('button', { name: /reload/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
