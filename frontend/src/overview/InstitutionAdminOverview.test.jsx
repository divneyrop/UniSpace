import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import InstitutionAdminOverview from './InstitutionAdminOverview.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}))

const booking = {
  id: 'booking-1',
  resource_name: 'Hall A',
  building_name: 'Main Building',
  campus_name: 'Main Campus',
  campus_timezone: 'Africa/Nairobi',
  requester_name: 'Alex Kimani',
  requester_email: 'alex@example.edu',
  start_at: '2026-02-02T08:00:00Z',
  end_at: '2026-02-02T09:00:00Z',
  purpose: 'Physics seminar',
}

const auditEvent = {
  id: 'audit-1',
  actor_email: 'admin@example.edu',
  action: 'membership.role_changed',
  object_type: 'institution_membership',
  object_id: 'membership-1',
  metadata: {},
  created_at: '2026-02-01T09:00:00Z',
}

const overview = {
  window: { start: '2026-01-03T00:00:00Z', end: '2026-02-02T00:00:00Z' },
  active_resources: 12,
  approved_bookings: 20,
  booked_hours: 40.5,
  pending_demand: 3,
  utilisation: 'deferred',
}

function setup({
  campuses = [
    { id: 'campus-1', name: 'Main Campus', timezone: 'Africa/Nairobi', status: 'active' },
  ],
  overviewError,
  pendingRows = [booking],
  postImpl,
  onNavigate = vi.fn(),
} = {}) {
  let pending = [...pendingRows]
  let overviewFails = Boolean(overviewError)

  api.get.mockImplementation((url, config) => {
    if (url === 'analytics/overview/') {
      if (overviewFails) {
        overviewFails = false
        return Promise.reject(overviewError)
      }
      return Promise.resolve({ data: { ...overview } })
    }
    if (url === 'bookings/') {
      expect(config.params).toMatchObject({ status: 'pending' })
      return Promise.resolve({ data: { count: pending.length, results: [...pending] } })
    }
    if (url === 'maintenance/') {
      return Promise.resolve({ data: { count: 2, results: [] } })
    }
    if (url === 'campuses/') {
      return Promise.resolve({ data: { count: campuses.length, results: campuses, next: null } })
    }
    if (url === 'analytics/campuses/') {
      return Promise.resolve({
        data: {
          count: 1,
          results: [
            { campus_id: 'campus-1', campus_name: 'Main Campus', approved_bookings: 8, booked_hours: 20 },
          ],
        },
      })
    }
    if (url === 'audit-events/') {
      return Promise.resolve({ data: { count: 1, results: [auditEvent] } })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })

  api.post.mockImplementation((url, payload) => {
    if (postImpl) return postImpl(url, payload)
    if (url === 'bookings/booking-1/approve/') {
      pending = pending.filter((row) => row.id !== 'booking-1')
      return Promise.resolve({ data: { ...booking, status: 'approved' } })
    }
    pending = pending.filter((row) => row.id !== 'booking-1')
    return Promise.resolve({ data: { ...booking, status: 'rejected' } })
  })

  render(
    <InstitutionAdminOverview
      firstName="Adaeze"
      institutionId="institution-1"
      institutionName="Uni1"
      onNavigate={onNavigate}
    />,
  )

  return { onNavigate }
}

beforeEach(() => {
  api.get.mockReset()
  api.post.mockReset()
})

describe('InstitutionAdminOverview', () => {
  it('renders the KPI summary and the pending approvals queue', async () => {
    setup()

    expect(await screen.findByText('Hall A')).toBeInTheDocument()
    expect(screen.getByText('Requested by Alex Kimani')).toBeInTheDocument()
    expect(screen.getByText('Physics seminar')).toBeInTheDocument()
    expect(screen.getByText('12')).toBeInTheDocument()
    expect(screen.getByText('40.5')).toBeInTheDocument()
    expect(screen.getByText('3 pending requests in this window')).toBeInTheDocument()
    expect(screen.queryByText(/utilisation/i)).not.toBeInTheDocument()
  })

  it('shows a timezone warning when a campus has no time zone', async () => {
    const { onNavigate } = setup({
      campuses: [
        { id: 'campus-1', name: 'Main Campus', timezone: null, status: 'active' },
        { id: 'campus-2', name: 'Annex Campus', timezone: 'Africa/Nairobi', status: 'active' },
      ],
    })

    expect(await screen.findByText('Campus time zones need setup')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Set campus times' }))
    expect(onNavigate).toHaveBeenCalledWith('institution')
  })

  it('approves a pending booking and removes it from the queue', async () => {
    setup()

    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))

    expect(api.post).toHaveBeenCalledWith('bookings/booking-1/approve/')
    await waitFor(() => {
      expect(screen.queryByText('Hall A')).not.toBeInTheDocument()
    })
    expect(screen.getByText('No booking requests are waiting for review. New requests appear here.'))
      .toBeInTheDocument()
  })

  it('requires a rejection reason before it sends the request', async () => {
    setup()

    await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reject booking' }))

    expect(await within(dialog).findByText('Enter a reason before you reject this booking.'))
      .toBeInTheDocument()
    expect(api.post).not.toHaveBeenCalled()

    await userEvent.type(within(dialog).getByLabelText('Reason for rejection'), 'Room already booked')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reject booking' }))

    expect(api.post).toHaveBeenCalledWith(
      'bookings/booking-1/reject/',
      { reason: 'Room already booked' },
    )
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('handles a booking conflict and refreshes the queue', async () => {
    setup({
      postImpl: () => Promise.reject({ response: { data: { code: 'booking_conflict' }, status: 409 } }),
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }))

    expect(await screen.findByText(/This slot is no longer available/)).toBeInTheDocument()
    await waitFor(() => {
      expect(api.get.mock.calls.filter(([url]) => url === 'bookings/')).toHaveLength(2)
    })
  })

  it('drills from KPIs and campus rows into filtered workspaces', async () => {
    const { onNavigate } = setup()

    await screen.findByText('Hall A')
    await userEvent.click(screen.getByRole('button', { name: /Pending approvals/ }))
    expect(onNavigate).toHaveBeenCalledWith('bookings', { status: 'pending' })

    await userEvent.click(screen.getByRole('button', { name: /Active maintenance/ }))
    expect(onNavigate).toHaveBeenCalledWith('maintenance', { status: 'scheduled' })

    await userEvent.click(screen.getByRole('button', { name: /Main Campus/ }))
    expect(onNavigate).toHaveBeenCalledWith('resources', { campus_id: 'campus-1' })
  })

  it('shows an inline error with retry when a widget fails', async () => {
    setup({ overviewError: { response: { data: { detail: 'Analytics is unavailable.' }, status: 503 } } })

    expect((await screen.findAllByText('Analytics is unavailable.')).length).toBeGreaterThan(0)
    await userEvent.click(screen.getAllByRole('button', { name: 'Retry' })[0])

    expect(await screen.findByText('12')).toBeInTheDocument()
  })
})
