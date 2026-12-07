import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import InvitationManagementPanel from './InvitationManagementPanel.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}))

function setup({
  invitations = [],
  createStatus = 'sent',
  resendStatus = 'sent',
} = {}) {
  api.get.mockImplementation((url) => {
    if (url === 'campuses/') return Promise.resolve({ data: { results: [] } })
    if (url === 'invitations/') return Promise.resolve({ data: { results: invitations } })
    return Promise.reject(new Error('Unexpected GET ' + url))
  })
  api.post.mockImplementation((url) => ({
    data: {
      id: 'invitation-1',
      email_delivery_status: url.endsWith('/resend/') ? resendStatus : createStatus,
    },
  }))
  return render(
    <InvitationManagementPanel
      institutionId="institution-1"
      role="institution_admin"
    />,
  )
}

describe('InvitationManagementPanel email delivery status', () => {
  beforeEach(() => vi.clearAllMocks())

  it('explains a failed delivery and does not claim the invitation was sent', async () => {
    const user = userEvent.setup()
    setup({ createStatus: 'failed' })

    await user.type(await screen.findByLabelText('Institutional email'), 'person@example.edu')
    await user.click(screen.getByRole('button', { name: 'Send invitation' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Invitation created, but email delivery failed.',
    )
    expect(screen.getByRole('status')).toHaveTextContent('resend')
    expect(screen.queryByText('Invitation sent. The account will activate after acceptance.'))
      .not.toBeInTheDocument()
  })

  it('shows stored failure status in the invitation list', async () => {
    setup({
      invitations: [
        {
          id: 'invitation-1',
          email: 'person@example.edu',
          role: 'student',
          status: 'pending',
          expires_at: '2026-12-14T10:00:00Z',
          campuses: [],
          email_delivery_status: 'failed',
        },
      ],
    })

    expect(
      await screen.findByText('Email failed — resend to issue a fresh link'),
    ).toBeInTheDocument()
    expect(api.get).toHaveBeenCalledWith('invitations/')
  })

  it('uses response status after a resend instead of assuming success', async () => {
    const user = userEvent.setup()
    setup({
      invitations: [
        {
          id: 'invitation-1',
          email: 'person@example.edu',
          role: 'student',
          status: 'pending',
          expires_at: '2026-12-14T10:00:00Z',
          campuses: [],
          email_delivery_status: 'failed',
        },
      ],
      resendStatus: 'sent',
    })

    await user.click(await screen.findByRole('button', { name: 'Resend' }))
    expect(api.post).toHaveBeenCalledWith('invitations/invitation-1/resend/')
    expect(await screen.findByRole('status')).toHaveTextContent('Invitation email sent again.')
  })
})
