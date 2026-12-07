import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ResourceBrowser from './ResourceBrowser.jsx'

const mockApi = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}))

vi.mock('../api/client.js', () => ({ default: mockApi }))
vi.mock('./ResourceManagementPanel.jsx', () => ({ default: () => null }))

function mockCatalogResponses() {
  mockApi.get.mockImplementation(async (endpoint) => {
    const results = endpoint === 'campuses/'
      ? [{ id: 'north-campus', name: 'North Campus', timezone: 'Africa/Nairobi' }]
      : []
    return { data: { results, next: null } }
  })
}

describe('ResourceBrowser availability filters', () => {
  beforeEach(() => {
    mockApi.get.mockReset()
    mockApi.post.mockReset()
    mockCatalogResponses()
  })

  it('sends availability intervals in the selected campus timezone', async () => {
    render(<ResourceBrowser institutionId="institution-1" role="student" />)
    await screen.findByRole('option', { name: 'North Campus' })
    mockApi.get.mockClear()

    fireEvent.change(screen.getByLabelText('Campus'), {
      target: { value: 'north-campus' },
    })
    fireEvent.change(screen.getByLabelText('Available from · campus time'), {
      target: { value: '2027-02-10T09:00' },
    })
    fireEvent.change(screen.getByLabelText('Available to · campus time'), {
      target: { value: '2027-02-10T10:00' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    await waitFor(() => {
      expect(mockApi.get).toHaveBeenCalledWith(
        'resources/',
        expect.objectContaining({
          params: expect.objectContaining({
            campus_id: 'north-campus',
            available_from: '2027-02-10T09:00:00+03:00',
            available_to: '2027-02-10T10:00:00+03:00',
          }),
        }),
      )
    })
  })

  it('requires both interval boundaries before applying availability filters', async () => {
    render(<ResourceBrowser institutionId="institution-1" role="student" />)
    await screen.findByRole('option', { name: 'North Campus' })
    mockApi.get.mockClear()

    fireEvent.change(screen.getByLabelText('Campus'), {
      target: { value: 'north-campus' },
    })
    fireEvent.change(screen.getByLabelText('Available from · campus time'), {
      target: { value: '2027-02-10T09:00' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Enter both the start and end times',
    )
    expect(mockApi.get).not.toHaveBeenCalled()
  })
})
