import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'
import api from '../api/client.js'
import { AuthContext } from '../auth/auth-context.js'
import MaintenanceWorkspace from './MaintenanceWorkspace.jsx'

vi.mock('../api/client.js', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

const campusesFixture = [
  {
    id: 'campus-1',
    name: 'Main Campus',
    status: 'active',
    timezone: 'America/New_York',
  },
  {
    id: 'campus-2',
    name: 'Unconfigured Campus',
    status: 'active',
    timezone: null,
  },
]

const buildingsFixture = [
  {
    id: 'building-1',
    campus_id: 'campus-1',
    name: 'Engineering Block',
    status: 'active',
  },
  {
    id: 'building-2',
    campus_id: 'campus-2',
    name: 'West Wing',
    status: 'active',
  },
]

const resourcesFixture = [
  {
    id: 'resource-1',
    building_id: 'building-1',
    name: 'Lecture Hall A',
    status: 'active',
  },
  {
    id: 'resource-2',
    building_id: 'building-2',
    name: 'Studio B',
    status: 'active',
  },
]

const scheduledRecord = {
  id: 'maint-1',
  institution_id: 'inst-1',
  campus_id: 'campus-1',
  campus_name: 'Main Campus',
  campus_timezone: 'America/New_York',
  building_id: 'building-1',
  building_name: 'Engineering Block',
  resource_id: 'resource-1',
  resource_name: 'Lecture Hall A',
  issue: 'HVAC filter replacement',
  start_at: '2027-02-10T14:00:00Z',
  end_at: '2027-02-10T16:00:00Z',
  status: 'scheduled',
  resolution: '',
  created_by_id: 'user-admin',
  created_by_email: 'admin@example.edu',
  created_by_name: 'Ada Admin',
  created_at: '2027-02-01T12:00:00Z',
  updated_at: '2027-02-01T12:00:00Z',
  events: [
    {
      id: 'evt-1',
      event_type: 'maintenance_created',
      occurred_at: '2027-02-01T12:00:00Z',
      actor_id: 'user-admin',
      actor_email: 'admin@example.edu',
      actor_name: 'Ada Admin',
      reason: 'HVAC filter replacement',
    },
  ],
}

function setupDefaultGets(maintenanceItems = [scheduledRecord]) {
  api.get.mockImplementation((url) => {
    if (url === 'campuses/') {
      return Promise.resolve({ data: { results: campusesFixture, next: null } })
    }
    if (url === 'buildings/') {
      return Promise.resolve({ data: { results: buildingsFixture, next: null } })
    }
    if (url === 'resources/') {
      return Promise.resolve({ data: { results: resourcesFixture, next: null } })
    }
    if (url === 'maintenance/') {
      return Promise.resolve({
        data: {
          count: maintenanceItems.length,
          results: maintenanceItems,
        },
      })
    }
    if (url === `maintenance/${scheduledRecord.id}/`) {
      return Promise.resolve({ data: scheduledRecord })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
}

describe('MaintenanceWorkspace', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders loading, list, filters, and detail view with campus timezone and history', async () => {
    setupDefaultGets()
    const user = userEvent.setup()

    render(<MaintenanceWorkspace institutionId="inst-1" role="institution_admin" />)

    expect(screen.getByText(/loading maintenance records/i)).toBeInTheDocument()

    expect(await screen.findByText('HVAC filter replacement')).toBeInTheDocument()
    expect(screen.getByText(/09:00/i)).toBeInTheDocument()
    expect(screen.getByText(/Scheduled by Ada Admin/i)).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Campus'), 'campus-1')
    await user.selectOptions(screen.getByLabelText('Status'), 'scheduled')
    await user.type(screen.getByLabelText('From date'), '2027-02-10')
    await user.type(screen.getByLabelText('To date'), '2027-02-11')
    await user.click(screen.getByRole('button', { name: /apply filters/i }))

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('maintenance/', {
        params: {
          page: 1,
          campus_id: 'campus-1',
          status: 'scheduled',
          start_from: '2027-02-10T00:00:00-05:00',
          end_to: '2027-02-11T23:59:59-05:00',
        },
      })
    })

    await user.click(screen.getByRole('button', { name: /view details/i }))

    const detail = await screen.findByRole('complementary', {
      name: 'Lecture Hall A',
    })
    expect(within(detail).getByText('Engineering Block · Main Campus')).toBeInTheDocument()
    expect(within(detail).getByText('America/New_York')).toBeInTheDocument()
    expect(within(detail).getByText('Maintenance created')).toBeInTheDocument()
  })

  it('renders empty state and retries failed loads', async () => {
    api.get.mockRejectedValueOnce(new Error('Network down'))
    const user = userEvent.setup()

    render(<MaintenanceWorkspace institutionId="inst-1" role="campus_manager" />)

    expect(
      await screen.findByText(/could not reach unispace/i),
    ).toBeInTheDocument()

    setupDefaultGets([])
    await user.click(screen.getAllByRole('button', { name: /retry/i })[0])

    expect(
      await screen.findByText(/no maintenance records match the current filters/i),
    ).toBeInTheDocument()
  })

  it('validates create form, blocks unconfigured campus timezone, and preserves inputs on 409 conflict', async () => {
    setupDefaultGets([])
    const user = userEvent.setup()

    render(<MaintenanceWorkspace institutionId="inst-1" role="institution_admin" />)

    const createSection = await screen.findByRole('region', {
      name: /schedule maintenance/i,
    })

    await user.selectOptions(
      within(createSection).getByLabelText('Resource'),
      'resource-2',
    )
    expect(
      within(createSection).getByText(/has no configured timezone/i),
    ).toBeInTheDocument()
    expect(
      within(createSection).getByRole('button', { name: /schedule maintenance/i }),
    ).toBeDisabled()

    await user.selectOptions(
      within(createSection).getByLabelText('Resource'),
      'resource-1',
    )
    await user.type(within(createSection).getByLabelText(/start \(/i), '2027-02-10T11:00')
    await user.type(within(createSection).getByLabelText(/end \(/i), '2027-02-10T10:00')
    await user.type(
      within(createSection).getByLabelText(/reason \/ description/i),
      'Projector swap',
    )
    await user.click(
      within(createSection).getByRole('button', { name: /schedule maintenance/i }),
    )

    expect(
      await within(createSection).findByText(/end date\/time must be after start date\/time/i),
    ).toBeInTheDocument()

    await user.clear(within(createSection).getByLabelText(/end \(/i))
    await user.type(within(createSection).getByLabelText(/end \(/i), '2027-02-10T12:00')

    api.post.mockRejectedValueOnce({
      response: {
        status: 409,
        data: {
          code: 'maintenance_booking_conflict',
          detail: 'Overlaps an approved booking.',
        },
      },
    })

    await user.click(
      within(createSection).getByRole('button', { name: /schedule maintenance/i }),
    )

    expect(
      await within(createSection).findByText(/approved booking already reserves this resource/i),
    ).toBeInTheDocument()
    expect(
      within(createSection).getByLabelText(/reason \/ description/i),
    ).toHaveValue('Projector swap')
    expect(within(createSection).getByLabelText(/start \(/i)).toHaveValue(
      '2027-02-10T11:00',
    )

    api.post.mockRejectedValueOnce({
      response: {
        status: 400,
        data: {
          code: 'campus_timezone_not_configured',
          detail: { timezone: 'This campus has no configured timezone.' },
        },
      },
    })
    await user.click(
      within(createSection).getByRole('button', { name: /schedule maintenance/i }),
    )
    expect(
      await within(createSection).findByText(/does not have a configured timezone/i),
    ).toBeInTheDocument()

    api.post.mockResolvedValueOnce({
      data: { ...scheduledRecord, id: 'maint-2', issue: 'Projector swap' },
    })

    await user.click(
      within(createSection).getByRole('button', { name: /schedule maintenance/i }),
    )

    await waitFor(() => {
      expect(api.post).toHaveBeenLastCalledWith('maintenance/', {
        resource_id: 'resource-1',
        start_at: '2027-02-10T11:00:00-05:00',
        end_at: '2027-02-10T12:00:00-05:00',
        issue: 'Projector swap',
      })
    })
  })

  it('supports reschedule, start, complete, cancel with required reason, and terminal state lock', async () => {
    setupDefaultGets()
    const user = userEvent.setup()

    render(<MaintenanceWorkspace institutionId="inst-1" role="campus_manager" />)

    await user.click(await screen.findByRole('button', { name: /view details/i }))
    await screen.findByText('Maintenance created')

    await user.click(screen.getByRole('button', { name: /^reschedule$/i }))
    await user.type(screen.getByLabelText(/reschedule reason/i), 'Moved to afternoon')
    api.post.mockResolvedValueOnce({
      data: {
        ...scheduledRecord,
        start_at: '2027-02-10T18:00:00Z',
        end_at: '2027-02-10T19:00:00Z',
      },
    })
    await user.click(screen.getByRole('button', { name: /confirm reschedule/i }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('maintenance/maint-1/reschedule/', {
        start_at: '2027-02-10T09:00:00-05:00',
        end_at: '2027-02-10T11:00:00-05:00',
        reason: 'Moved to afternoon',
      })
    })

    api.post.mockResolvedValueOnce({
      data: { ...scheduledRecord, status: 'in_progress' },
    })
    await user.click(screen.getByRole('button', { name: /start maintenance/i }))
    const detail = screen.getByRole('complementary', { name: 'Lecture Hall A' })
    expect(await within(detail).findByText('In progress')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /cancel maintenance/i }))
    await user.click(screen.getByRole('button', { name: /confirm cancel/i }))
    expect(
      await screen.findByText(/cancellation reason is required/i),
    ).toBeInTheDocument()

    api.post.mockRejectedValueOnce({
      response: {
        status: 409,
        data: {
          code: 'invalid_maintenance_transition',
          detail: 'Already completed.',
        },
      },
    })
    await user.type(screen.getByLabelText(/cancellation reason/i), 'Vendor delayed')
    await user.click(screen.getByRole('button', { name: /confirm cancel/i }))
    expect(await screen.findByText(/already completed/i)).toBeInTheDocument()

    api.post.mockResolvedValueOnce({
      data: { ...scheduledRecord, status: 'cancelled' },
    })
    await user.click(screen.getByRole('button', { name: /confirm cancel/i }))

    expect(
      await screen.findByText(/cannot be reopened or modified/i),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /start maintenance/i }),
    ).not.toBeInTheDocument()
  })

  it('requires confirmation before completing maintenance', async () => {
    setupDefaultGets()
    const user = userEvent.setup()

    render(<MaintenanceWorkspace institutionId="inst-1" role="institution_admin" />)

    await user.click(await screen.findByRole('button', { name: /view details/i }))
    await screen.findByText('Maintenance created')

    await user.click(screen.getByRole('button', { name: /^complete$/i }))
    expect(
      screen.getByText(/completing maintenance ends its availability block permanently/i),
    ).toBeInTheDocument()

    await user.type(
      screen.getByLabelText(/resolution notes/i),
      'Filter replaced and tested',
    )
    api.post.mockResolvedValueOnce({
      data: {
        ...scheduledRecord,
        status: 'completed',
        resolution: 'Filter replaced and tested',
      },
    })
    await user.click(screen.getByRole('button', { name: /confirm complete/i }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('maintenance/maint-1/complete/', {
        reason: 'Filter replaced and tested',
      })
    })
    expect(
      await screen.findByText('Filter replaced and tested'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/cannot be reopened or modified/i),
    ).toBeInTheDocument()
  })

  it('hides maintenance navigation and actions for students and lecturers, and reloads on institution change', async () => {
    const { rerender } = render(
      <AuthContext.Provider
        value={{
          activeInstitutionId: 'inst-1',
          error: '',
          login: vi.fn(),
          logout: vi.fn(),
          selectInstitution: vi.fn(),
          user: {
            id: 'user-1',
            email: 'student@example.edu',
            first_name: 'Sam',
            last_name: 'Student',
            memberships: [
              {
                id: 'mem-1',
                institution: { id: 'inst-1', name: 'Alpha U', status: 'active' },
                role: 'student',
                status: 'active',
              },
            ],
          },
        }}
      >
        <App />
      </AuthContext.Provider>,
    )

    expect(
      screen.queryByRole('button', { name: 'Maintenance' }),
    ).not.toBeInTheDocument()

    render(<MaintenanceWorkspace institutionId="inst-1" role="student" />)
    expect(
      screen.getByText(/maintenance access restricted/i),
    ).toBeInTheDocument()
    expect(
      api.get.mock.calls.filter(([url]) => url.startsWith('maintenance/')),
    ).toHaveLength(0)

    setupDefaultGets([])
    rerender(
      <AuthContext.Provider
        value={{
          activeInstitutionId: 'inst-1',
          error: '',
          login: vi.fn(),
          logout: vi.fn(),
          selectInstitution: vi.fn(),
          user: {
            id: 'user-2',
            email: 'admin@example.edu',
            first_name: 'Ada',
            last_name: 'Admin',
            memberships: [
              {
                id: 'mem-2',
                institution: { id: 'inst-1', name: 'Alpha U', status: 'active' },
                role: 'institution_admin',
                status: 'active',
              },
              {
                id: 'mem-3',
                institution: { id: 'inst-2', name: 'Beta U', status: 'active' },
                role: 'institution_admin',
                status: 'active',
              },
            ],
          },
        }}
      >
        <App />
      </AuthContext.Provider>,
    )

    expect(
      screen.getByRole('button', { name: 'Maintenance' }),
    ).toBeInTheDocument()
  })

  it('re-fetches maintenance data when institutionId changes', async () => {
    setupDefaultGets([])
    const { rerender } = render(
      <MaintenanceWorkspace institutionId="inst-1" role="institution_admin" />,
    )

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('maintenance/', { params: { page: 1 } })
    })

    vi.clearAllMocks()
    setupDefaultGets([])
    rerender(
      <MaintenanceWorkspace institutionId="inst-2" role="institution_admin" />,
    )

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('maintenance/', { params: { page: 1 } })
    })
  })
})
