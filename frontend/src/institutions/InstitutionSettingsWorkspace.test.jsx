import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import InstitutionSettingsWorkspace from './InstitutionSettingsWorkspace.jsx'

vi.mock('../api/client.js', () => ({ default: { get: vi.fn(), patch: vi.fn() } }))

const institution = {
  id: 'institution-1',
  name: 'North University',
  email: 'office@north.example',
  phone: '+254700000000',
  status: 'active',
  max_booking_duration_minutes: 120,
  max_advance_booking_days: null,
  platform_max_booking_duration_minutes: 240,
  platform_max_advance_booking_days: 60,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-02T00:00:00Z',
}

function setup({ role = 'institution_admin', getError, patchError } = {}) {
  let shouldFail = Boolean(getError)
  api.get.mockImplementation((endpoint) => {
    if (endpoint === 'campuses/') return Promise.resolve({ data: { results: [], next: null } })
    if (shouldFail) {
      shouldFail = false
      return Promise.reject(getError)
    }
    return Promise.resolve({ data: { ...institution } })
  })
  api.patch.mockImplementation(() => patchError
    ? Promise.reject(patchError)
    : Promise.resolve({ data: { ...institution, name: 'North University Updated', max_advance_booking_days: 20 } }))
  return render(
    <InstitutionSettingsWorkspace institutionId="institution-1" role={role} />,
  )
}

describe('InstitutionSettingsWorkspace', () => {
  beforeEach(() => vi.clearAllMocks())

  it('loads active institution settings and platform inheritance limits', async () => {
    setup()
    expect(screen.getByRole('status')).toHaveTextContent('Loading institution settings')
    expect(await screen.findByDisplayValue('North University')).toBeInTheDocument()
    expect(screen.getByLabelText('Maximum booking duration (minutes)')).toHaveValue(120)
    expect(screen.getByLabelText('Maximum booking advance (days)')).toHaveValue(null)
    expect(screen.getByText(/inherit the platform maximum of 240 minutes/)).toBeInTheDocument()
    expect(screen.getByText(/inherit the platform maximum of 60 days/)).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('institutions/institution-1/')
  })

  it('validates booking caps before submitting', async () => {
    const user = userEvent.setup()
    setup()
    await screen.findByDisplayValue('North University')
    await user.clear(screen.getByLabelText('Maximum booking duration (minutes)'))
    await user.type(screen.getByLabelText('Maximum booking duration (minutes)'), '241')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText(/whole number from 1 to 240/)).toBeInTheDocument()
    expect(api.patch).not.toHaveBeenCalled()
  })

  it('submits supported fields and treats blank caps as null inheritance', async () => {
    const user = userEvent.setup()
    setup()
    await screen.findByDisplayValue('North University')
    await user.clear(screen.getByLabelText('Institution name'))
    await user.type(screen.getByLabelText('Institution name'), 'North University Updated')
    await user.clear(screen.getByLabelText('Maximum booking duration (minutes)'))
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('institutions/institution-1/', {
      name: 'North University Updated',
      email: 'office@north.example',
      phone: '+254700000000',
      max_booking_duration_minutes: null,
      max_advance_booking_days: null,
    }))
    expect(await screen.findByRole('status')).toHaveTextContent('Institution settings saved.')
    expect(screen.getByDisplayValue('North University Updated')).toBeInTheDocument()
  })

  it('preserves unsaved input and displays server validation errors', async () => {
    const user = userEvent.setup()
    setup({ patchError: { response: { status: 400, data: { email: ['Enter a valid email address.'] } } } })
    await screen.findByDisplayValue('North University')
    await user.clear(screen.getByLabelText('Institution name'))
    await user.type(screen.getByLabelText('Institution name'), 'My unsaved edit')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('email: Enter a valid email address.')).toBeInTheDocument()
    expect(screen.getByDisplayValue('My unsaved edit')).toBeInTheDocument()
  })

  it('shows permission and network errors and can retry loading', async () => {
    const user = userEvent.setup()
    setup({ getError: { response: { status: 403 } } })
    expect(await screen.findByRole('alert')).toHaveTextContent('not available in your current membership context')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByDisplayValue('North University')).toBeInTheDocument()
    api.patch.mockRejectedValueOnce({ response: { status: 403 } })
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('do not have permission')
  })

  it('shows a network error and retries the settings request', async () => {
    const user = userEvent.setup()
    setup({ getError: new Error('offline') })
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach UniSpace')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByDisplayValue('North University')).toBeInTheDocument()
  })

  it('does not expose edit controls to non-admin members', async () => {
    setup({ role: 'campus_manager' })
    expect(await screen.findByDisplayValue('North University')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save settings' })).not.toBeInTheDocument()
    expect(screen.getByText('Only an Institution Admin can change these settings.')).toBeInTheDocument()
  })
})
