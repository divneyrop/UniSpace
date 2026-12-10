import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import BookingReviewWorkspace from './BookingReviewWorkspace.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn(), post: vi.fn() } }))

const campus = { id: 'campus-1', name: 'Main Campus', timezone: 'Africa/Nairobi' }
const resource = {
  id: 'resource-1',
  name: 'Study Room 4',
  building: { id: 'building-1', name: 'Library', campus },
}

const booking = {
  id: 'booking-1',
  status: 'pending',
  purpose: 'Group project',
  resource_name: 'Study Room 4',
  campus_name: 'Main Campus',
  building_name: 'Library',
  campus_timezone: 'Africa/Nairobi',
  requester_name: 'Amina Wanjiku',
  requester_email: 'amina@example.test',
  start_at: '2027-02-10T09:00:00Z',
  end_at: '2027-02-10T10:00:00Z',
  created_at: '2027-02-01T08:00:00Z',
  events: [
    {
      id: 'event-1',
      event_type: 'booking_requested',
      actor_name: 'Amina Wanjiku',
      occurred_at: '2027-02-01T08:00:00Z',
      changes: {},
      reason: '',
    },
  ],
  amendments: [],
}

const pendingAmendment = {
  id: 'amendment-1',
  booking_id: 'booking-1',
  status: 'pending',
  proposed_resource_name: 'Study Room 4',
  proposed_building_name: 'Library',
  proposed_campus_name: 'Main Campus',
  proposed_campus_timezone: 'Africa/Nairobi',
  proposed_start_at: '2027-02-10T11:00:00Z',
  proposed_end_at: '2027-02-10T12:00:00Z',
  proposed_purpose: 'Group project review',
  review_note: '',
}

function setup({
  count = 1,
  currentUserEmail = 'reviewer@example.test',
  detail = booking,
  postError = null,
  queueError = null,
  role = 'institution_admin',
  rows = [booking],
} = {}) {
  let failQueue = Boolean(queueError)
  api.get.mockImplementation((url) => {
    if (url === 'campuses/') return Promise.resolve({ data: { results: [campus], next: null } })
    if (url === 'resources/') return Promise.resolve({ data: { results: [resource], next: null } })
    if (url === 'bookings/') {
      if (failQueue) {
        failQueue = false
        return Promise.reject(queueError)
      }
      return Promise.resolve({ data: { count, next: null, results: rows } })
    }
    if (url === 'bookings/booking-1/') return Promise.resolve({ data: detail })
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  api.post.mockImplementation(() =>
    postError ? Promise.reject(postError) : Promise.resolve({ data: booking }),
  )
  render(
    <BookingReviewWorkspace
      campusAssignments={[{ id: 'campus-1', name: 'Main Campus' }]}
      currentUserEmail={currentUserEmail}
      institutionId="institution-1"
      institutionName="Uni One"
      role={role}
    />,
  )
}

const queueCalls = () => api.get.mock.calls.filter(([url]) => url === 'bookings/')

beforeEach(() => {
  vi.clearAllMocks()
})

describe('BookingReviewWorkspace', () => {
  it('announces loading and shows the scope reminder', async () => {
    setup()
    expect(screen.getByText('Loading pending bookings…')).toBeInTheDocument()
    expect(screen.getByText(/Only approved bookings block availability/)).toBeInTheDocument()
    expect(await screen.findByText(/Institution-wide scope/)).toBeInTheDocument()
  })

  it('names the assigned campuses for a campus manager', async () => {
    setup({ role: 'campus_manager' })
    expect(
      await screen.findByText(/Campus manager scope · Assigned campuses: Main Campus/),
    ).toBeInTheDocument()
  })

  it('shows an empty queue and a filter empty state with a clear action', async () => {
    setup({ count: 0, rows: [] })
    expect(await screen.findByText('No pending requests')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'Amina' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(await screen.findByText('No requests match these filters')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    await waitFor(() =>
      expect(queueCalls().at(-1)[1].params).toMatchObject({ ordering: '-start_at', page: 1 }),
    )
  })

  it('sends filters and sorting, then clears them', async () => {
    setup()
    await screen.findByRole('button', { name: /Study Room 4/ })

    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'Amina' } })
    fireEvent.change(screen.getByLabelText('Campus'), { target: { value: 'campus-1' } })
    fireEvent.change(screen.getByLabelText('Resource'), { target: { value: 'resource-1' } })
    fireEvent.change(screen.getByLabelText('Sort by'), { target: { value: 'start_at' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    await waitFor(() =>
      expect(queueCalls().at(-1)[1].params).toMatchObject({
        campus_id: 'campus-1',
        ordering: 'start_at',
        resource_id: 'resource-1',
        search: 'Amina',
        status: 'pending',
      }),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    await waitFor(() =>
      expect(queueCalls().at(-1)[1].params).toEqual({
        ordering: '-start_at',
        page: 1,
        status: 'pending',
      }),
    )
  })

  it('shows details with campus-local times, duration and immutable history', async () => {
    setup()
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))

    expect(await screen.findByText('10 Feb 2027, 12:00 GMT+3')).toBeInTheDocument()
    expect(screen.getByText('10 Feb 2027, 13:00 GMT+3')).toBeInTheDocument()
    expect(screen.getByText('1 h')).toBeInTheDocument()
    expect(screen.getAllByText('Group project').length).toBeGreaterThan(0)
    expect(screen.getByRole('heading', { name: 'History' })).toBeInTheDocument()
    const history = document.querySelector('.booking-review-events')
    expect(within(history).getByText('Requested')).toBeInTheDocument()
    expect(within(history).getByText('Amina Wanjiku')).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('bookings/booking-1/')
  })

  it('approves a request and refreshes the queue and details', async () => {
    setup()
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Approve booking' }))

    await waitFor(() => expect(api.post).toHaveBeenCalledWith('bookings/booking-1/approve/'))
    expect(await screen.findByText(/Request approved/)).toBeInTheDocument()
    await waitFor(() => expect(queueCalls()).toHaveLength(2))
    await waitFor(() =>
      expect(api.get.mock.calls.filter(([url]) => url === 'bookings/booking-1/')).toHaveLength(2),
    )
  })

  it('requires a rejection reason before submitting', async () => {
    setup()
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reject booking' }))

    const confirm = screen.getByRole('button', { name: 'Confirm rejection' })
    expect(confirm).toBeDisabled()

    fireEvent.change(screen.getByLabelText('Reason for rejection'), {
      target: { value: 'Room is reserved for an exam.' },
    })
    fireEvent.click(confirm)

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('bookings/booking-1/reject/', {
        reason: 'Room is reserved for an exam.',
      }),
    )
  })

  it('blocks approving or rejecting your own request', async () => {
    setup({ currentUserEmail: 'amina@example.test' })
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))

    expect(await screen.findByText(/You cannot approve or reject it/)).toBeInTheDocument()
    const approve = screen.getByRole('button', { name: 'Approve booking' })
    expect(approve).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reject booking' })).toBeDisabled()
    fireEvent.click(approve)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('explains a booking conflict, keeps the request pending and refreshes', async () => {
    setup({
      postError: {
        response: {
          status: 409,
          data: { code: 'booking_conflict', detail: 'Overlapping approved booking.' },
        },
      },
    })
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Approve booking' }))

    expect(await screen.findByText(/now overlaps this window/)).toBeInTheDocument()
    expect(screen.queryByText(/Request approved/)).not.toBeInTheDocument()
    await waitFor(() => expect(queueCalls()).toHaveLength(2))
  })

  it('shows a queue error with a retry action', async () => {
    setup({ queueError: { response: { status: 403, data: { detail: 'Campus scope denied.' } } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('Campus scope denied.')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('button', { name: /Study Room 4/ })).toBeInTheDocument()
  })

  it('approves a pending amendment to an approved booking', async () => {
    setup({
      detail: { ...booking, amendments: [pendingAmendment], status: 'approved' },
    })
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))

    expect(await screen.findByRole('heading', { name: 'Amendment awaiting review' })).toBeInTheDocument()
    expect(screen.getByText('10 Feb 2027, 14:00 GMT+3')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Approve amendment' }))
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('bookings/booking-1/amendments/amendment-1/approve/'),
    )
  })

  it('requires a reason to reject an amendment', async () => {
    setup({
      detail: { ...booking, amendments: [pendingAmendment], status: 'approved' },
    })
    fireEvent.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reject amendment' }))

    const confirm = screen.getByRole('button', { name: 'Confirm amendment rejection' })
    expect(confirm).toBeDisabled()
    expect(api.post).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Reason for rejecting the amendment'), {
      target: { value: 'The room is needed elsewhere.' },
    })
    fireEvent.click(confirm)

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('bookings/booking-1/amendments/amendment-1/reject/', {
        reason: 'The room is needed elsewhere.',
      }),
    )
  })
})
