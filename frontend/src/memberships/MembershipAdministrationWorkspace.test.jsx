import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import MembershipAdministrationWorkspace from './MembershipAdministrationWorkspace.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() },
}))

const member = {
  id: 'membership-1',
  institution_id: 'institution-1',
  user_email: 'alex@example.edu',
  first_name: 'Alex',
  last_name: 'Kimani',
  role: 'campus_manager',
  status: 'active',
  joined_at: '2026-01-02T10:00:00Z',
  campus_assignments: [{ id: 'campus-1', name: 'North Campus', status: 'active' }],
}

const event = {
  id: 'event-1',
  actor_email: 'admin@example.edu',
  action: 'membership.role_changed',
  object_type: 'institution_membership',
  object_id: 'membership-1',
  metadata: { from_role: 'lecturer', to_role: 'campus_manager' },
  created_at: '2026-01-02T10:00:00Z',
}

function setup({
  role = 'institution_admin',
  userEmail = 'admin@example.edu',
  listError,
  detailError,
  auditError,
  events = [event],
  initialMember = member,
} = {}) {
  let failList = Boolean(listError)
  let currentMember = { ...initialMember }
  api.get.mockImplementation((url) => {
    if (url === 'memberships/') {
      if (failList) {
        failList = false
        return Promise.reject(listError)
      }
      return Promise.resolve({ data: { results: [currentMember], count: 1, next: null, previous: null } })
    }
    if (url === `memberships/${initialMember.id}/`) {
      if (detailError) return Promise.reject(detailError)
      return Promise.resolve({ data: { ...currentMember } })
    }
    if (url === 'audit-events/') {
      if (auditError) return Promise.reject(auditError)
      return Promise.resolve({ data: { results: events, count: events.length } })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
  api.patch.mockImplementation((url, payload) => {
    currentMember = { ...currentMember, role: payload.role }
    return Promise.resolve({ data: { ...currentMember } })
  })
  api.post.mockImplementation((url) => {
    const status = url.endsWith('/suspend/') ? 'suspended' : 'active'
    currentMember = { ...currentMember, status }
    return Promise.resolve({ data: { ...currentMember } })
  })
  return render(
    <MembershipAdministrationWorkspace
      currentUserEmail={userEmail}
      institutionId="institution-1"
      role={role}
    />,
  )
}

describe('MembershipAdministrationWorkspace', () => {
  beforeEach(() => vi.clearAllMocks())
  afterEach(() => vi.restoreAllMocks())

  it('loads the institution-scoped directory, member details, assignments, and audit history', async () => {
    const user = userEvent.setup()
    setup()
    expect(await screen.findByText('Alex Kimani')).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('memberships/', { params: { page: 1 } })
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    expect(await screen.findByText('North Campus')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Membership activity' })).toBeInTheDocument()
    expect(screen.getByText('Role changed from Lecturer to Campus Manager.')).toBeInTheDocument()
    expect(screen.getByText(/admin@example.edu/)).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('memberships/membership-1/')
    expect(api.get).toHaveBeenCalledWith('audit-events/', {
      params: { object_type: 'institution_membership', object_id: 'membership-1' },
    })
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    expect(await screen.findByText('North Campus')).toBeInTheDocument()
  })

  it('applies backend search and role/status filters', async () => {
    const user = userEvent.setup()
    setup()
    await screen.findByText('Alex Kimani')
    await user.type(screen.getByLabelText('Search members'), 'alex@example.edu')
    await user.selectOptions(screen.getByLabelText('Role'), 'campus_manager')
    await user.selectOptions(screen.getByLabelText('Status'), 'active')
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('memberships/', {
      params: { page: 1, search: 'alex@example.edu', role: 'campus_manager', status: 'active' },
    }))
  })

  it('confirms a role change, submits through PATCH, and refreshes the list', async () => {
    const user = userEvent.setup()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    setup()
    await screen.findByText('Alex Kimani')
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    await screen.findByText('North Campus')
    await user.selectOptions(document.getElementById('membership-role-edit'), 'lecturer')
    await user.click(screen.getByRole('button', { name: 'Save role' }))
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('Their campus assignments will be removed.'))
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('memberships/membership-1/', { role: 'lecturer' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Membership role updated.')
    expect(api.get).toHaveBeenCalledTimes(6)
  })

  it('does not submit a role change when confirmation is declined', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    setup()
    await screen.findByText('Alex Kimani')
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    await screen.findByText('North Campus')
    await user.selectOptions(document.getElementById('membership-role-edit'), 'lecturer')
    await user.click(screen.getByRole('button', { name: 'Save role' }))
    expect(api.patch).not.toHaveBeenCalled()
  })

  it('confirms suspend/reactivate actions and refreshes status', async () => {
    const user = userEvent.setup()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    setup()
    await screen.findByText('Alex Kimani')
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    await screen.findByText('North Campus')
    await user.click(screen.getByRole('button', { name: 'Suspend access' }))
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('lose access to this institution immediately'))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('memberships/membership-1/suspend/'))
    expect(await screen.findByText('suspended', { selector: '.membership-detail-heading .membership-status' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reactivate access' }))
    expect(confirm).toHaveBeenLastCalledWith(expect.stringContaining('restore their access'))
    await waitFor(() => expect(api.post).toHaveBeenLastCalledWith('memberships/membership-1/reactivate/'))
    expect(await screen.findByText('active', { selector: '.membership-detail-heading .membership-status' })).toBeInTheDocument()
  })

  it('shows last-admin and self-administration errors without losing selected context', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    setup({ userEmail: 'alex@example.edu' })
    api.patch.mockRejectedValue({ response: { status: 400, data: { code: 'last_institution_admin' } } })
    await screen.findByText('Alex Kimani')
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    await screen.findByText('North Campus')
    expect(screen.getByText(/This is your own membership/)).toBeInTheDocument()
    await user.selectOptions(document.getElementById('membership-role-edit'), 'lecturer')
    await user.click(screen.getByRole('button', { name: 'Save role' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('last active Institution Admin')
    expect(screen.getByRole('heading', { name: 'Alex Kimani' })).toBeInTheDocument()

    api.patch.mockRejectedValueOnce({ response: { status: 400, data: { code: 'self_administration_not_allowed' } } })
    await user.click(screen.getByRole('button', { name: 'Save role' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot change your own role')
  })

  it('shows API authorization failures with a retry path', async () => {
    const user = userEvent.setup()
    setup({ listError: { response: { status: 403 } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('do not have permission')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Alex Kimani')).toBeInTheDocument()
  })

  it('shows network errors and can retry loading the directory', async () => {
    const user = userEvent.setup()
    setup({ listError: new Error('offline') })
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach UniSpace')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Alex Kimani')).toBeInTheDocument()
  })

  it('shows invited members as waiting for acceptance and has no status action', async () => {
    const user = userEvent.setup()
    setup({ initialMember: { ...member, status: 'invited', joined_at: null } })
    await screen.findByText('Alex Kimani')
    await user.click(screen.getByRole('button', { name: 'View Alex Kimani' }))
    await screen.findByText('North Campus')
    expect(screen.getByText(/must accept their invitation/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Suspend access|Reactivate access/ })).not.toBeInTheDocument()
  })

  it('does not show edit controls to non-admin users', async () => {
    setup({ role: 'campus_manager' })
    expect(screen.getByRole('alert')).toHaveTextContent('Institution Admin access is required')
    expect(screen.queryByRole('button', { name: 'Apply filters' })).not.toBeInTheDocument()
    expect(api.get).not.toHaveBeenCalled()
  })
})
