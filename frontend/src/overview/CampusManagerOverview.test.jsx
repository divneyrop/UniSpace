import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import CampusManagerOverview from './CampusManagerOverview.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn() },
}))

const booking = {
  id: 'booking-1',
  building_name: 'Annex Block',
  campus_name: 'Annex Campus',
  campus_timezone: 'Africa/Nairobi',
  end_at: '2026-12-20T10:00:00Z',
  purpose: 'Tutorial',
  requester_email: 'tutor@example.edu',
  requester_name: 'Tutor One',
  resource_name: 'Annex Room 1',
  start_at: '2026-12-20T08:00:00Z',
  status: 'pending',
}

function setup({ campuses, onNavigate = vi.fn() } = {}) {
  api.get.mockImplementation((url) => {
    if (url === 'analytics/overview/') {
      return Promise.resolve({
        data: {
          active_resources: 5,
          approved_bookings: 9,
          booked_hours: 18.5,
          pending_demand: 1,
          utilisation: 'deferred',
        },
      })
    }
    if (url === 'bookings/') {
      return Promise.resolve({ data: { count: 1, next: null, results: [booking] } })
    }
    if (url === 'maintenance/') {
      return Promise.resolve({ data: { count: 2, next: null, results: [] } })
    }
    if (url === 'campuses/') {
      return Promise.resolve({ data: { count: 1, next: null, results: campuses ?? [
        { id: 'campus-2', name: 'Annex Campus', status: 'active', timezone: 'Africa/Nairobi' },
      ] } })
    }
    if (url === 'analytics/campuses/') {
      return Promise.resolve({
        data: {
          count: 1,
          results: [
            { campus_id: 'campus-2', campus_name: 'Annex Campus', approved_bookings: 4, booked_hours: 9 },
          ],
        },
      })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })

  render(
    <CampusManagerOverview
      campusAssignments={[{ id: 'campus-2', name: 'Annex Campus', status: 'active' }]}
      firstName="Bola"
      institutionId="institution-1"
      institutionName="Uni1"
      onNavigate={onNavigate}
    />,
  )
  return { onNavigate }
}

beforeEach(() => {
  api.get.mockReset()
})

describe('CampusManagerOverview', () => {
  it('shows the assigned campus scope and campus-level numbers', async () => {
    setup()

    expect(await screen.findByText('Annex Room 1')).toBeInTheDocument()
    expect(screen.getByText(/Only your assigned campuses/)).toBeInTheDocument()
    expect(screen.getAllByText(/Annex Campus/).length).toBeGreaterThan(0)
    expect(screen.getByText(/4 approved/)).toBeInTheDocument()
    expect(screen.queryByText(/utilisation/i)).not.toBeInTheDocument()
  })

  it('drills into pending approvals with a status filter', async () => {
    const { onNavigate } = setup()

    expect(await screen.findByText('Annex Room 1')).toBeInTheDocument()
    const pendingKpi = screen.getByRole('button', { name: /Pending approvals/ })
    await userEvent.click(pendingKpi)

    expect(onNavigate).toHaveBeenCalledWith('bookings', { status: 'pending' })
  })

  it('does not show a fix action when the manager cannot change a campus time zone', async () => {
    setup({ campuses: [{ id: 'campus-2', name: 'Annex Campus', status: 'active', timezone: null }] })

    expect(await screen.findByText('Campus time zones need setup')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Set campus times' })).not.toBeInTheDocument()
    expect(screen.getByText(/Ask an Institution Admin/)).toBeInTheDocument()
  })
})
