import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import ResourceBrowser from './ResourceBrowser.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() } }))

const campuses = [
  { id: 'campus-1', name: 'North Campus', code: 'NOR', location: 'Nairobi', timezone: 'Africa/Nairobi', status: 'active' },
  { id: 'campus-2', name: 'Annex Campus', code: 'ANX', location: 'Nairobi', timezone: null, status: 'active' },
]

const buildings = [
  { id: 'building-1', campus_id: 'campus-1', name: 'Engineering Block', code: 'ENG', description: '', status: 'active' },
  { id: 'building-2', campus_id: 'campus-2', name: 'Annex Hall', code: 'AH', description: '', status: 'active' },
]

const resourceTypes = [{ id: 'type-1', name: 'Lecture hall', is_active: true }]
const features = [
  { id: 'feature-1', name: 'Projector' },
  { id: 'feature-2', name: 'Accessibility' },
]

const listRow = {
  id: 'resource-1',
  name: 'Hall A',
  description: 'Main lecture hall',
  capacity: 180,
  status: 'active',
  building: { id: 'building-1', name: 'Engineering Block', campus: { id: 'campus-1', name: 'North Campus', status: 'active' } },
  resource_type: { id: 'type-1', name: 'Lecture hall' },
  features: [{ id: 'feature-1', name: 'Projector' }],
}

function setup({
  resourceRows = [listRow],
  getError = null,
  role = 'institution_admin',
  resources = { results: resourceRows, count: resourceRows.length, next: null },
} = {}) {
  let failResources = Boolean(getError)
  api.get.mockImplementation((endpoint) => {
    if (endpoint === 'campuses/') return Promise.resolve({ data: { results: campuses, next: null } })
    if (endpoint === 'buildings/') return Promise.resolve({ data: { results: buildings, next: null } })
    if (endpoint === 'resource-types/') return Promise.resolve({ data: { results: resourceTypes, next: null } })
    if (endpoint === 'resource-features/') return Promise.resolve({ data: { results: features, next: null } })
    if (endpoint === 'resources/') {
      if (failResources) {
        failResources = false
        return Promise.reject(getError)
      }
      return Promise.resolve({ data: resources })
    }
    if (endpoint.startsWith('resources/')) return Promise.resolve({ data: listRow })
    return Promise.reject(new Error(`Unexpected GET ${endpoint}`))
  })
  api.post.mockResolvedValue({ data: { ...listRow } })
  api.patch.mockResolvedValue({ data: { ...listRow } })
  render(<ResourceBrowser institutionId="institution-1" role={role} />)
}

const resourceCalls = () => api.get.mock.calls.filter(([endpoint]) => endpoint === 'resources/')

beforeEach(() => {
  vi.clearAllMocks()
})

describe('ResourceBrowser workspace', () => {
  it('debounces the search field and sends the term', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'Hall' } })

    await waitFor(() => {
      expect(resourceCalls().at(-1)[1].params).toMatchObject({ search: 'Hall' })
    })
  })

  it('sends campus, building, type, capacity and feature filters', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.change(screen.getByLabelText('Campus'), { target: { value: 'campus-1' } })
    fireEvent.change(screen.getByLabelText('Building'), { target: { value: 'building-1' } })
    fireEvent.change(screen.getByLabelText('Resource type'), { target: { value: 'type-1' } })
    fireEvent.change(screen.getByLabelText('Feature'), { target: { value: 'feature-1' } })
    fireEvent.change(screen.getByLabelText('Minimum capacity'), { target: { value: '20' } })
    fireEvent.change(screen.getByLabelText('Maximum capacity'), { target: { value: '200' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    await waitFor(() => {
      expect(resourceCalls().at(-1)[1].params).toMatchObject({
        campus_id: 'campus-1',
        building_id: 'building-1',
        resource_type_id: 'type-1',
        feature_id: 'feature-1',
        capacity_min: '20',
        capacity_max: '200',
      })
    })
    expect(screen.getByLabelText('Active filters')).toHaveTextContent('North Campus')
  })

  it('requires a campus with a time zone for availability search', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.change(screen.getByLabelText('Available from · campus time'), {
      target: { value: '2027-02-10T09:00' },
    })
    fireEvent.change(screen.getByLabelText('Available to · campus time'), {
      target: { value: '2027-02-10T10:00' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a campus')

    fireEvent.change(screen.getByLabelText('Campus'), { target: { value: 'campus-2' } })
    expect(screen.getByText(/Annex Campus needs a time zone/)).toBeInTheDocument()
    expect(screen.getByLabelText('Available from · campus time')).toBeDisabled()
  })

  it('rejects an availability window longer than 7 days', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.change(screen.getByLabelText('Campus'), { target: { value: 'campus-1' } })
    fireEvent.change(screen.getByLabelText('Available from · campus time'), {
      target: { value: '2027-02-10T09:00' },
    })
    fireEvent.change(screen.getByLabelText('Available to · campus time'), {
      target: { value: '2027-02-18T09:00' },
    })
    const before = resourceCalls().length
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    expect(screen.getByRole('alert')).toHaveTextContent('cannot be longer than 7 days')
    expect(resourceCalls().length).toBe(before)
  })

  it('validates the create form and posts a new resource', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.click(screen.getByRole('button', { name: 'Create resource' }))
    const dialog = screen.getByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create resource' }))
    expect(within(dialog).getByText('Enter a resource name.')).toBeInTheDocument()
    expect(api.post).not.toHaveBeenCalled()

    fireEvent.change(within(dialog).getByLabelText(/Resource name/), { target: { value: 'Hall B' } })
    fireEvent.change(within(dialog).getByLabelText(/^Building/), { target: { value: 'building-1' } })
    fireEvent.change(within(dialog).getByLabelText(/^Resource type/), { target: { value: 'type-1' } })
    fireEvent.click(within(dialog).getByLabelText(/Projector/))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create resource' }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('resources/', expect.objectContaining({
        name: 'Hall B',
        building_id: 'building-1',
        resource_type_id: 'type-1',
        feature_ids: ['feature-1'],
      }))
    })
    // status is server-managed, so it must never be part of the payload
    expect(api.post.mock.calls.find(([endpoint]) => endpoint === 'resources/')[1]).not.toHaveProperty('status')
  })

  it('saves edits through the status action endpoints', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.click(screen.getByRole('button', { name: 'View details' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit resource' }))
    fireEvent.change(within(screen.getByRole('dialog')).getByLabelText(/^Status/), { target: { value: 'inactive' } })
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(api.patch).toHaveBeenCalledWith('resources/resource-1/', expect.not.objectContaining({
        status: expect.anything(),
      }))
      expect(api.post).toHaveBeenCalledWith('resources/resource-1/deactivate/')
    })
  })

  it('warns before deactivating a resource in the edit form', async () => {
    setup()
    await screen.findByText('Hall A')

    fireEvent.click(screen.getByRole('button', { name: 'View details' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit resource' }))
    fireEvent.change(within(screen.getByRole('dialog')).getByLabelText(/^Status/), { target: { value: 'inactive' } })

    expect(screen.getByText(/Inactive resources cannot accept new bookings/)).toBeInTheDocument()
  })

  it('gives students only the resources tab', async () => {
    setup({ role: 'student' })
    await screen.findByText('Hall A')

    expect(screen.queryByRole('tab', { name: 'Campus and buildings' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Types and features' })).not.toBeInTheDocument()
  })

  it('gives Campus Managers the hierarchy tab without campus administration', async () => {
    setup({ role: 'campus_manager' })
    await screen.findByText('Hall A')

    expect(screen.queryByRole('tab', { name: 'Types and features' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: 'Campus and buildings' }))
    expect(await screen.findByRole('heading', { name: 'Campus hierarchy' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit campus' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create campus' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add building' })).toBeInTheDocument()
  })

  it('keeps the catalog tab for Institution Admins', async () => {
    setup()
    await screen.findByText('Hall A')

    expect(screen.getByRole('tab', { name: 'Types and features' })).toBeInTheDocument()
  })

  it('hides management actions from students', async () => {
    setup({ role: 'student' })
    await screen.findByText('Hall A')

    expect(screen.queryByRole('button', { name: 'Create resource' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Status')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'View details' }))
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: 'Edit resource' })).not.toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Request booking' })).toBeInTheDocument()
  })

  it('shows an empty state when filters match nothing', async () => {
    setup({ resources: { results: [], count: 0, next: null } })
    await screen.findByText('No resources yet')

    fireEvent.change(screen.getByLabelText('Campus'), { target: { value: 'campus-1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

    expect(await screen.findByText('No resources match these filters')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Clear all filters' }).length).toBeGreaterThan(0)
  })

  it('shows an inline error with retry when the list fails', async () => {
    setup({ getError: { response: { status: 503, data: { detail: 'Service unavailable.' } } } })

    expect(await screen.findByText('Service unavailable.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Hall A')).toBeInTheDocument()
  })
})
