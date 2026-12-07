import { afterEach, describe, expect, it } from 'vitest'
import api, { clearAuthTokens, setActiveInstitutionContext } from './client.js'

afterEach(() => {
  clearAuthTokens()
  setActiveInstitutionContext(null)
})

describe('API tenant context for requester workflows', () => {
  it('attaches the selected institution header to booking requests', async () => {
    setActiveInstitutionContext('institution-123')
    let requestConfig
    await api.get('bookings/', {
      adapter: async (config) => {
        requestConfig = config
        return { data: { results: [] }, status: 200, statusText: 'OK', headers: {}, config }
      },
    })
    expect(requestConfig.headers.get('X-Institution-ID')).toBe('institution-123')
  })

  it('omits tenant context for user-owned notification requests', async () => {
    setActiveInstitutionContext('institution-123')
    let requestConfig
    await api.get('notifications/', {
      skipInstitutionContext: true,
      adapter: async (config) => {
        requestConfig = config
        return { data: { results: [] }, status: 200, statusText: 'OK', headers: {}, config }
      },
    })
    expect(requestConfig.headers.get('X-Institution-ID')).toBeUndefined()
  })

  it('preserves unauthorized API responses for the booking workspace', async () => {
    await expect(api.get('bookings/', {
      adapter: async (config) => {
        throw {
          config,
          response: {
            data: { detail: 'Authentication credentials were not provided.' },
            status: 401,
            statusText: 'Unauthorized',
            headers: {},
            config,
          },
        }
      },
    })).rejects.toMatchObject({ response: { status: 401 } })
  })
})
