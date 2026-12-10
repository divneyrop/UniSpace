import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import { AuthProvider } from '../auth/AuthContext.jsx'
import App from '../App.jsx'
import { account, buildings, campuses, features, list, resourceTypes, resources } from './fixtures.js'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() },
  clearAuthTokens: vi.fn(),
  getAuthTokens: vi.fn(() => null),
  setActiveInstitutionContext: vi.fn(),
  setAuthTokens: vi.fn(),
  setSessionExpiredHandler: vi.fn(),
}))

let resourceRows = []

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  resourceRows = [...resources]
  api.get.mockReset()
  api.post.mockReset()
  api.patch.mockReset()

  api.get.mockImplementation((url) => {
    if (url === 'users/me/') return Promise.resolve({ data: account })
    if (url === 'analytics/overview/') {
      return Promise.resolve({
        data: {
          active_resources: resourceRows.length,
          approved_bookings: 0,
          booked_hours: 0,
          pending_demand: 0,
          utilisation: 'deferred',
        },
      })
    }
    if (url === 'bookings/') return Promise.resolve(list([]))
    if (url === 'maintenance/') return Promise.resolve(list([]))
    if (url === 'campuses/') return Promise.resolve(list(campuses))
    if (url === 'buildings/') return Promise.resolve(list(buildings))
    if (url === 'resource-types/') return Promise.resolve(list(resourceTypes))
    if (url === 'resource-features/') return Promise.resolve(list(features))
    if (url === 'analytics/campuses/') return Promise.resolve(list([]))
    if (url === 'audit-events/') return Promise.resolve(list([]))
    if (url === 'notifications/unread-count/') return Promise.resolve({ data: { unread_count: 0 } })
    if (url === 'resources/') return Promise.resolve(list(resourceRows))
    if (url.startsWith('resources/')) {
      return Promise.resolve({ data: resourceRows.find((row) => url.includes(row.id)) ?? resourceRows[0] })
    }
    return Promise.resolve(list([]))
  })

  api.post.mockImplementation((url, payload) => {
    if (url === 'auth/token/') return Promise.resolve({ data: { access: 'access', refresh: 'refresh' } })
    if (url === 'resources/') {
      const created = {
        ...resources[0],
        ...payload,
        building: buildings[0],
        building_id: payload.building_id,
        id: 'resource-2',
        resource_type: resourceTypes[0],
        status: 'active',
        name: payload.name,
      }
      resourceRows = [...resourceRows, created]
      return Promise.resolve({ data: created })
    }
    return Promise.resolve({ data: {} })
  })
})

describe('core flow smoke test', () => {
  it('signs in, opens resources and creates a resource', async () => {
    render(
      <AuthProvider>
        <App />
      </AuthProvider>,
    )

    await userEvent.type(await screen.findByLabelText('Institutional email'), 'admin@unispace.test')
    await userEvent.type(screen.getByLabelText('Password'), 'DemoPass!2026')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText(/Institution command centre/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Resource management/ }))
    expect(await screen.findByText('Hall A')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Create resource' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Resource name'), 'QA Test Room')
    await userEvent.selectOptions(within(dialog).getByLabelText('Building'), 'building-1')
    await userEvent.selectOptions(within(dialog).getByLabelText('Resource type'), 'type-1')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create resource' }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        'resources/',
        expect.objectContaining({ name: 'QA Test Room', building_id: 'building-1' }),
      )
    })
    expect(await screen.findByText('QA Test Room')).toBeInTheDocument()
  })
})
