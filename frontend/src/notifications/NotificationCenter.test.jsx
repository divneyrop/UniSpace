import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import NotificationCenter from './NotificationCenter.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn(), post: vi.fn() } }))

const unread = {
  id: 'notification-1',
  type: 'booking_approved',
  message: 'Booking approved: Hall A, Main Campus.',
  target_type: 'booking',
  target_id: 'booking-1',
  is_read: false,
  created_at: '2026-12-07T09:00:00Z',
}
const read = {
  ...unread,
  id: 'notification-2',
  type: 'booking_rejected',
  is_read: true,
  target_type: 'external',
}

function setup({ rows = [unread, read], count = 1, totalCount = rows.length, listError, postError, postResponse, onOpenBookings = vi.fn() } = {}) {
  api.get.mockImplementation((url, config) => {
    if (listError && url === 'notifications/') return Promise.reject(listError)
    if (url === 'notifications/') {
      return Promise.resolve({ data: { count: totalCount, results: rows, next: null }, config })
    }
    if (url === 'notifications/unread-count/') {
      return Promise.resolve({ data: { unread_count: count }, config })
    }
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  api.post.mockImplementation(() => postError
    ? Promise.reject(postError)
    : Promise.resolve({ data: postResponse ?? { ...unread, is_read: true, updated: 1 } }))
  render(<NotificationCenter onOpenBookings={onOpenBookings} />)
  return { onOpenBookings }
}

describe('NotificationCenter', () => {
  beforeEach(() => vi.clearAllMocks())

  it('loads the user notification list and unread count without tenant context', async () => {
    setup()
    expect(screen.getByRole('status')).toHaveTextContent('Loading notifications')
    expect(await screen.findByRole('list', { name: 'Your notifications' })).toBeInTheDocument()
    expect(screen.getByLabelText('1 unread notifications')).toHaveTextContent('1 unread')
    expect(api.get).toHaveBeenCalledWith('notifications/', {
      params: { page: 1 }, skipInstitutionContext: true,
    })
    expect(api.get).toHaveBeenCalledWith('notifications/unread-count/', { skipInstitutionContext: true })
  })

  it('filters notifications by unread/read state', async () => {
    const user = userEvent.setup()
    setup()
    await screen.findByRole('list', { name: 'Your notifications' })
    await user.selectOptions(screen.getByLabelText('Show'), 'unread')
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('notifications/', {
      params: { page: 1, is_read: 'false' }, skipInstitutionContext: true,
    }))
  })

  it('paginates using the backend page size', async () => {
    const user = userEvent.setup()
    setup({ rows: Array.from({ length: 20 }, (_, index) => ({ ...read, id: `notification-${index}` })), totalCount: 21 })
    await screen.findByRole('list', { name: 'Your notifications' })
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('notifications/', {
      params: { page: 2 }, skipInstitutionContext: true,
    }))
    expect(await screen.findByText('Page 2 of 2')).toBeInTheDocument()
  })

  it('marks one notification read and refreshes the count and list', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole('button', { name: 'Mark as read' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      'notifications/notification-1/read/', undefined, { skipInstitutionContext: true },
    ))
    expect(await screen.findByRole('status')).toHaveTextContent('Notification marked as read.')
    await waitFor(() => expect(api.get.mock.calls.filter(([url]) => url === 'notifications/')).toHaveLength(2))
    await waitFor(() => expect(api.get.mock.calls.filter(([url]) => url === 'notifications/unread-count/')).toHaveLength(2))
  })

  it('marks all as read and handles a repeatable zero update', async () => {
    const user = userEvent.setup()
    setup({ postResponse: { updated: 0 } })
    await user.click(await screen.findByRole('button', { name: 'Mark all as read' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      'notifications/read-all/', undefined, { skipInstitutionContext: true },
    ))
    expect(await screen.findByRole('status')).toHaveTextContent('0 notifications marked as read.')
  })

  it('shows list failures and offers a retry', async () => {
    setup({ listError: { response: { status: 503, data: { detail: 'Notification service unavailable.' } } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('Notification service unavailable.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('keeps an unread notification unread when the read action fails', async () => {
    const user = userEvent.setup()
    setup({ postError: { response: { status: 404, data: { detail: 'Notification not found.' } } } })
    await user.click(await screen.findByRole('button', { name: 'Mark as read' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Notification not found.')
    expect(screen.getByRole('button', { name: 'Mark as read' })).toBeInTheDocument()
    expect(screen.queryByText('Notification marked as read.')).not.toBeInTheDocument()
  })

  it('opens the role-scoped booking workspace only for a valid booking target', async () => {
    const user = userEvent.setup()
    const { onOpenBookings } = setup()
    await screen.findByRole('list', { name: 'Your notifications' })
    expect(screen.getAllByRole('button', { name: 'Open booking workspace' })).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Open booking workspace' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      'notifications/notification-1/read/', undefined, { skipInstitutionContext: true },
    ))
    expect(onOpenBookings).toHaveBeenCalledOnce()
  })
})
