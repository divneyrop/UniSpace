import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import BookingReviewWorkspace from './BookingReviewWorkspace.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn(), post: vi.fn() } }))

const campus = { id: 'campus-1', name: 'Main Campus', timezone: 'Africa/Nairobi' }
const resource = {
  id: 'resource-1', name: 'Study Room 4',
  building: { id: 'building-1', name: 'Library', campus },
}
const booking = {
  id: 'booking-1', status: 'pending', purpose: 'Group project',
  resource_name: 'Study Room 4', campus_name: campus.name,
  building_name: 'Library', campus_timezone: campus.timezone,
  requester_name: 'Amina Wanjiku', requester_email: 'amina@example.test',
  start_at: '2027-02-10T09:00:00Z', end_at: '2027-02-10T10:00:00Z',
  events: [], amendments: [],
}

function setup({ rows = [booking], count = rows.length, queueError, postError } = {}) {
  api.get.mockImplementation((url) => {
    if (url === 'campuses/') return Promise.resolve({ data: { results: [campus], next: null } })
    if (url === 'resources/') return Promise.resolve({ data: { results: [resource], next: null } })
    if (url === 'bookings/' && queueError) return Promise.reject(queueError)
    if (url === 'bookings/') return Promise.resolve({ data: { count, results: rows, next: null } })
    if (url === 'bookings/booking-1/') return Promise.resolve({ data: booking })
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  api.post.mockImplementation(() => postError ? Promise.reject(postError) : Promise.resolve({ data: booking }))
  return render(
    <BookingReviewWorkspace institutionId="institution-1" role="institution_admin" />,
  )
}

describe('BookingReviewWorkspace', () => {
  beforeEach(() => vi.clearAllMocks())

  it('announces loading and shows an empty queue', async () => {
    setup({ rows: [], count: 0 })
    expect(screen.getByText('Loading pending bookings…')).toBeInTheDocument()
    expect(await screen.findByText('No pending bookings match these filters.')).toBeInTheDocument()
  })

  it('shows a queue error with a retry action', async () => {
    setup({ queueError: { response: { status: 403, data: { detail: 'Campus scope denied.' } } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('Campus scope denied.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('loads request details and displays campus-local times', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    expect(await screen.findAllByText('10 Feb 2027, 12:00 GMT+3')).toHaveLength(2)
    expect(screen.getAllByText('Amina Wanjiku')).toHaveLength(2)
  })

  it('approves a pending booking and refreshes the queue and detail', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    await user.click(await screen.findByRole('button', { name: 'Approve booking' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('bookings/booking-1/approve/'))
    expect(await screen.findByRole('status')).toHaveTextContent('Booking approved.')
    await waitFor(() => expect(api.get.mock.calls.filter(([url]) => url === 'bookings/')).toHaveLength(2))
    await waitFor(() => expect(api.get.mock.calls.filter(([url]) => url === 'bookings/booking-1/')).toHaveLength(2))
  })

  it('requires and submits a rejection reason', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    await user.click(await screen.findByRole('button', { name: 'Reject booking' }))
    await user.type(screen.getByLabelText('Reason for rejection'), 'Room is reserved for an exam.')
    await user.click(screen.getByRole('button', { name: 'Confirm rejection' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('bookings/booking-1/reject/', {
      reason: 'Room is reserved for an exam.',
    }))
    expect(await screen.findByRole('status')).toHaveTextContent('Booking rejected.')
  })

  it('shows an API conflict without claiming the action succeeded', async () => {
    const user = userEvent.setup()
    setup({ postError: { response: { status: 409, data: { detail: 'This booking has already been reviewed.' } } } })
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    await user.click(await screen.findByRole('button', { name: 'Approve booking' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This booking has already been reviewed.')
    expect(screen.queryByText('Booking approved.')).not.toBeInTheDocument()
  })
})
