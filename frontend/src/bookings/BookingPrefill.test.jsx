import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import BookingWorkspace from './BookingWorkspace.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() },
}))

const resource = {
  building_id: 'building-1',
  id: 'resource-1',
  name: 'Annex Hall 1',
  status: 'active',
}

function setup(initialParams) {
  api.get.mockImplementation((url) => {
    if (url === 'resources/') {
      return Promise.resolve({ data: { next: null, results: [resource] } })
    }
    if (url === 'buildings/') {
      return Promise.resolve({
        data: {
          next: null,
          results: [{ campus_id: 'campus-1', id: 'building-1', name: 'Annex Hall' }],
        },
      })
    }
    if (url === 'campuses/') {
      return Promise.resolve({
        data: {
          next: null,
          results: [{ id: 'campus-1', name: 'Annex Campus', timezone: 'Africa/Nairobi' }],
        },
      })
    }
    if (url === 'bookings/') {
      return Promise.resolve({ data: { count: 0, next: null, results: [] } })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })

  render(<BookingWorkspace initialParams={initialParams} institutionId="institution-1" />)
}

beforeEach(() => {
  api.get.mockReset()
})

describe('booking request prefill', () => {
  it('fills the resource and the campus-local time window', async () => {
    setup({
      end_at: '2026-12-20T09:00:00Z',
      resource: 'resource-1',
      start_at: '2026-12-20T08:00:00Z',
    })

    expect(await screen.findByText(/Resource and time filled from your resource check/))
      .toBeInTheDocument()
    expect(screen.getByLabelText('Resource')).toHaveValue('resource-1')
    expect(screen.getByLabelText('Start time')).toHaveValue('2026-12-20T11:00')
    expect(screen.getByLabelText('End time')).toHaveValue('2026-12-20T12:00')
  })

  it('keeps the form empty without prefill params', async () => {
    setup({})

    expect(await screen.findByLabelText('Resource')).toHaveValue('')
    expect(screen.queryByText(/Resource and time filled/)).not.toBeInTheDocument()
  })
})
