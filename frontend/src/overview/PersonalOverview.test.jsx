import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import PersonalOverview from './PersonalOverview.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn() },
}))

const nextBooking = {
  id: 'booking-1',
  building_name: 'Main Building',
  campus_name: 'Main Campus',
  campus_timezone: 'Africa/Nairobi',
  end_at: '2026-12-20T10:00:00Z',
  purpose: 'Physics seminar',
  resource_name: 'Hall A',
  start_at: '2026-12-20T08:00:00Z',
  status: 'approved',
}

const laterBooking = {
  ...nextBooking,
  end_at: '2026-12-22T10:00:00Z',
  id: 'booking-2',
  resource_name: 'Lab 2',
  start_at: '2026-12-22T08:00:00Z',
  status: 'pending',
}

const pastBooking = {
  ...nextBooking,
  end_at: '2026-11-01T10:00:00Z',
  id: 'booking-3',
  resource_name: 'LT1',
  start_at: '2026-11-01T08:00:00Z',
  status: 'completed',
}

function setup({ rows = [nextBooking, laterBooking, pastBooking], onNavigate = vi.fn() } = {}) {
  api.get.mockResolvedValue({ data: { count: rows.length, next: null, results: rows } })
  render(
    <PersonalOverview
      firstName="Amara"
      institutionId="institution-1"
      onNavigate={onNavigate}
      role="student"
    />,
  )
  return { onNavigate }
}

beforeEach(() => {
  api.get.mockReset()
})

describe('PersonalOverview', () => {
  it('shows the next booking in campus time with its location', async () => {
    setup()

    expect(await screen.findByText('Hall A')).toBeInTheDocument()
    expect(screen.getAllByText('Main Building · Main Campus').length).toBeGreaterThan(0)
    expect(screen.getByText(/20 Dec 2026, 11:00/)).toBeInTheDocument()
    expect(screen.getByText('Lab 2')).toBeInTheDocument()
    expect(screen.getByText('LT1')).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('bookings/', { params: { ordering: 'start_at' } })
  })

  it('offers a quick way into resource discovery and my bookings', async () => {
    const { onNavigate } = setup()

    expect(await screen.findByText('Hall A')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Find a room' }))
    expect(onNavigate).toHaveBeenCalledWith('resources')

    await userEvent.click(screen.getByRole('button', { name: 'My bookings' }))
    expect(onNavigate).toHaveBeenCalledWith('bookings')
  })

  it('shows an empty state when there are no bookings', async () => {
    setup({ rows: [] })

    expect(await screen.findByText('No upcoming booking. Find a room and send a request.'))
      .toBeInTheDocument()
  })
})
