import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import AnalyticsWorkspace from './AnalyticsWorkspace.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn() } }))

const overview = {
  window: { start: '2026-11-07T10:00:00+00:00', end: '2026-12-07T10:00:00+00:00' },
  active_resources: 4,
  approved_bookings: 8,
  booked_hours: 19.5,
  pending_demand: 2,
  utilisation: 'deferred',
}
const resourceRows = [{
  resource_id: 'resource-1', resource_name: 'Hall A', campus_id: 'campus-1',
  campus_name: 'Main Campus', resource_type_name: 'Teaching space',
  approved_bookings: 5, booked_hours: 12.5,
}]
const peakPeriods = {
  window: overview.window,
  timezone: 'campus_local',
  peak: { weekday: 1, weekday_name: 'Tuesday', hour: 10, booked_hours: 4 },
  results: [{ weekday: 1, weekday_name: 'Tuesday', hour: 10, booked_hours: 4 }],
}
const campusRows = [{ campus_id: 'campus-1', campus_name: 'Main Campus', approved_bookings: 8, booked_hours: 19.5 }]
const campuses = [{ id: 'campus-1', name: 'Main Campus' }]
const buildings = [{ id: 'building-1', campus_id: 'campus-1', name: 'Library' }]
const resourceTypes = [{ id: 'type-1', name: 'Teaching space' }]

function setup({ empty = false, reportError, role = 'institution_admin' } = {}) {
  let failOnce = Boolean(reportError)
  api.get.mockImplementation((url, config) => {
    if (url === 'campuses/') return Promise.resolve({ data: { results: campuses, next: null } })
    if (url === 'buildings/') return Promise.resolve({ data: { results: buildings, next: null } })
    if (url === 'resource-types/') return Promise.resolve({ data: { results: resourceTypes, next: null } })
    if (url === 'analytics/overview/' && failOnce) {
      failOnce = false
      return Promise.reject(reportError)
    }
    if (url === 'analytics/overview/') return Promise.resolve({ data: empty ? { ...overview, active_resources: 0, approved_bookings: 0, booked_hours: 0, pending_demand: 0 } : overview, config })
    if (url === 'analytics/resources/') return Promise.resolve({ data: { results: empty ? [] : resourceRows, count: empty ? 0 : 1 }, config })
    if (url === 'analytics/peak-periods/') return Promise.resolve({ data: empty ? { ...peakPeriods, peak: null, results: [] } : peakPeriods, config })
    if (url === 'analytics/campuses/') return Promise.resolve({ data: { results: empty ? [] : campusRows, count: empty ? 0 : 1 }, config })
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  return render(
    <AnalyticsWorkspace institutionId="institution-1" role={role} />,
  )
}

describe('AnalyticsWorkspace', () => {
  beforeEach(() => vi.clearAllMocks())

  it('renders report values from all four endpoints and explains deferred utilisation', async () => {
    setup()
    expect(screen.getByText('Loading analytics reports…')).toBeInTheDocument()
    expect(await screen.findAllByText('19.5')).toHaveLength(2)
    expect(screen.getByRole('row', { name: /Hall A Main Campus Teaching space 5 12.5/ })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Peak booking periods' })).toHaveTextContent(/Busiest period: Tuesday, 10:00/)
    expect(screen.getByText(/Utilisation percentage not available/)).toBeInTheDocument()
    expect(screen.queryByText(/utilisation_percentage|available_hours/i)).not.toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('analytics/overview/', { params: {} })
    expect(api.get).toHaveBeenCalledWith('analytics/resources/', {
      params: { ordering: '-booked_hours', limit: '10' },
    })
    expect(api.get).toHaveBeenCalledWith('analytics/peak-periods/', { params: {} })
    expect(api.get).toHaveBeenCalledWith('analytics/campuses/', { params: {} })
  })

  it('applies supported window and catalog filters to every report', async () => {
    const user = userEvent.setup()
    setup()
    await screen.findAllByText('19.5')
    await user.type(screen.getByLabelText(/Window start/), '2026-11-01T09:30')
    await user.type(screen.getByLabelText(/Window end/), '2026-12-01T17:00')
    await user.selectOptions(screen.getByLabelText('Campus'), 'campus-1')
    await user.selectOptions(screen.getByLabelText('Building'), 'building-1')
    await user.selectOptions(screen.getByLabelText('Resource type'), 'type-1')
    await user.selectOptions(screen.getByLabelText('Resource ranking'), 'resource_name')
    await user.selectOptions(screen.getByLabelText('Show resources'), '25')
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))

    const common = {
      start: new Date('2026-11-01T09:30').toISOString(),
      end: new Date('2026-12-01T17:00').toISOString(),
      campus_id: 'campus-1',
      building_id: 'building-1',
      resource_type_id: 'type-1',
    }
    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('analytics/overview/', { params: common })
      expect(api.get).toHaveBeenCalledWith('analytics/resources/', {
        params: { ...common, ordering: 'resource_name', limit: '25' },
      })
      expect(api.get).toHaveBeenCalledWith('analytics/peak-periods/', { params: common })
      expect(api.get).toHaveBeenCalledWith('analytics/campuses/', { params: common })
    })
  })

  it('shows empty resource, campus, and peak-period results', async () => {
    setup({ empty: true })
    expect(await screen.findByText('No active resources match these filters.')).toBeInTheDocument()
    expect(screen.getByText('No campus activity is available for this filter.')).toBeInTheDocument()
    expect(screen.getByText('No approved bookings fall in this reporting window.')).toBeInTheDocument()
    expect(screen.getByText(/Utilisation percentage not available/)).toBeInTheDocument()
  })

  it('shows server validation details and can retry the reports', async () => {
    const user = userEvent.setup()
    setup({ reportError: { response: { status: 400, data: { code: 'invalid_analytics_query', detail: { start: 'The reporting window is invalid.' } } } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('start: The reporting window is invalid.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findAllByText('19.5')).toHaveLength(2)
  })

  it('displays backend scoped campus-manager reports without widening filters', async () => {
    setup({ role: 'campus_manager' })
    expect(await screen.findAllByText('Main Campus')).not.toHaveLength(0)
    expect(screen.getByText(/Campus Manager reports follow assigned-campus scope/)).toBeInTheDocument()
    expect(screen.getByLabelText('Campus')).toHaveTextContent('All authorised campuses')
  })
})
