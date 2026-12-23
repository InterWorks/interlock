import { AxiosError } from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from '@/api/client'
import { isSessionInterruption, SESSION_EXPIRED_EVENT } from '@/api/sessionExpiry'

const withStatus = (status: number) =>
  new AxiosError('failed', 'ERR_BAD_REQUEST', undefined, undefined, {
    status, statusText: '', headers: {}, config: {} as never, data: {},
  })

describe('isSessionInterruption', () => {
  it('treats a 401 from the API as an ended session', () => {
    expect(isSessionInterruption(withStatus(401))).toBe(true)
  })

  it('treats a response-less network error as an ended session', () => {
    expect(isSessionInterruption(new AxiosError('Network Error', 'ERR_NETWORK'))).toBe(true)
  })

  it('does not treat ordinary failures as an ended session', () => {
    expect(isSessionInterruption(withStatus(400))).toBe(false)
    expect(isSessionInterruption(withStatus(503))).toBe(false)
    expect(isSessionInterruption(new Error('boom'))).toBe(false)
  })
})

describe('apiClient', () => {
  const original = apiClient.defaults.adapter
  afterEach(() => {
    apiClient.defaults.adapter = original
  })

  it('announces an ended session and still rejects the request', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const heard = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, heard)
    apiClient.defaults.adapter = () => Promise.reject(withStatus(401))

    await expect(apiClient.get('/api/v1/anything')).rejects.toBeInstanceOf(AxiosError)

    expect(heard).toHaveBeenCalledTimes(1)
    window.removeEventListener(SESSION_EXPIRED_EVENT, heard)
  })

  it('stays silent for an ordinary error', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const heard = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, heard)
    apiClient.defaults.adapter = () => Promise.reject(withStatus(400))

    await expect(apiClient.get('/api/v1/anything')).rejects.toBeInstanceOf(AxiosError)

    expect(heard).not.toHaveBeenCalled()
    window.removeEventListener(SESSION_EXPIRED_EVENT, heard)
  })
})
