import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import BookingWorkspace from './BookingWorkspace.jsx'
import { campusLocalInputToIso, formatCampusDateTimeInput } from '../utils/campusTime.js'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
}))

const resource = { id: 'resource-1', name: 'Study Room 4', status: 'active', building_id: 'building-1' }
const timezone = 'Africa/Nairobi'
const localDate = formatCampusDateTimeInput(new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(), timezone).slice(0, 10)
const startInput = localDate + 'T13:00'
const endInput = localDate + 'T15:00'
const startAt = campusLocalInputToIso(startInput, timezone)
const endAt = campusLocalInputToIso(endInput, timezone)
const booking = {
  id: 'booking-1',
  resource_id: 'resource-1',
  campus_id: 'campus-1',
  requester_membership_id: 'member-1',
  start_at: startAt,
  end_at: endAt,
  purpose: 'Group project',
  status: 'pending',
  review_note: '',
}
const campuses = [{ id: 'campus-1', name: 'Main Campus', timezone: 'Africa/Nairobi' }]
const buildings = [{ id: 'building-1', campus_id: 'campus-1', name: 'Library' }]

function setup({ bookings = [booking], available = true, bookingsError = false } = {}) {
  api.get.mockImplementation((url) => {
    if (url === 'resources/') return Promise.resolve({ data: { results: [resource], next: null } })
    if (url === 'buildings/') return Promise.resolve({ data: { results: buildings, next: null } })
    if (url === 'campuses/') return Promise.resolve({ data: { results: campuses, next: null } })
    if (url === 'bookings/' && bookingsError) {
      return Promise.reject({ response: { status: 403, data: { detail: 'No active institution access.' } } })
    }
    if (url === 'bookings/') return Promise.resolve({ data: { count: bookings.length, results: bookings } })
    if (url === 'bookings/availability/') return Promise.resolve({ data: { available } })
    if (url === 'bookings/booking-1/') return Promise.resolve({ data: booking })
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  api.post.mockResolvedValue({ data: booking })
  api.patch.mockResolvedValue({ data: booking })
  return render(<BookingWorkspace institutionId="institution-1" />)
}

describe('BookingWorkspace', () => {
  beforeEach(() => vi.clearAllMocks())

  it('loads the requester booking list and shows an empty state', async () => {
    setup({ bookings: [] })
    expect(await screen.findByText(/No bookings found/)).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('bookings/', { params: { page: 1 } })
  })

  it('shows an authorization response and a retry action', async () => {
    setup({ bookingsError: true })
    expect(await screen.findByRole('alert')).toHaveTextContent('No active institution access.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Your bookings' })).not.toBeInTheDocument()
  })

  it('checks availability in campus time and submits a request', async () => {
    const user = userEvent.setup()
    setup({ bookings: [] })
    await screen.findByRole('heading', { name: 'Request a resource' })
    await user.selectOptions(screen.getByLabelText('Resource'), 'resource-1')
    fireEvent.change(screen.getByLabelText('Start time'), { target: { value: startInput } })
    fireEvent.change(screen.getByLabelText('End time'), { target: { value: endInput } })
    await user.type(screen.getByLabelText('Purpose'), 'Group project')
    await user.click(screen.getByRole('button', { name: 'Check availability' }))
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('bookings/availability/', {
      params: {
        resource_id: 'resource-1',
        start_at: startAt,
        end_at: endAt,
      },
    }))
    await user.click(screen.getByRole('button', { name: 'Submit request' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('bookings/', {
      resource_id: 'resource-1',
      start_at: startAt,
      end_at: endAt,
      purpose: 'Group project',
    }))
    expect(await screen.findByRole('status')).toHaveTextContent('Your booking request was submitted.')
  })

  it('preserves pending booking values and saves requester edits', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    await user.click(screen.getByRole('button', { name: 'Edit pending request' }))
    expect(screen.getByLabelText('Purpose')).toHaveValue('Group project')
    expect(screen.getByLabelText('Start time')).toHaveValue(startInput)
    await user.click(screen.getByRole('button', { name: 'Check availability' }))
    await screen.findByText(/Available for this interval/)
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('bookings/booking-1/', {
      resource_id: 'resource-1',
      start_at: startAt,
      end_at: endAt,
      purpose: 'Group project',
    }))
  })

  it('requires a reason before cancelling and posts the confirmed cancellation', async () => {
    const approved = { ...booking, status: 'approved' }
    const user = userEvent.setup()
    setup({ bookings: [approved] })
    await user.click(await screen.findByRole('button', { name: /Study Room 4/ }))
    await user.click(screen.getByRole('button', { name: 'Cancel booking' }))
    await user.type(screen.getByLabelText('Reason for cancellation'), 'Plans changed')
    await user.click(screen.getByRole('button', { name: 'Confirm cancellation' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('bookings/booking-1/cancel/', { reason: 'Plans changed' }))
  })

  it('shows the server availability conflict without allowing submission', async () => {
    const user = userEvent.setup()
    setup({ bookings: [], available: false })
    await user.selectOptions(await screen.findByLabelText('Resource'), 'resource-1')
    fireEvent.change(screen.getByLabelText('Start time'), { target: { value: startInput } })
    fireEvent.change(screen.getByLabelText('End time'), { target: { value: endInput } })
    await user.type(screen.getByLabelText('Purpose'), 'Group project')
    await user.click(screen.getByRole('button', { name: 'Check availability' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not available')
    expect(screen.getByRole('button', { name: 'Submit request' })).toBeDisabled()
    expect(api.post).not.toHaveBeenCalled()
  })
})
