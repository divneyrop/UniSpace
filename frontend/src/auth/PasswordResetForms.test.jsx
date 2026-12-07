import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import { PasswordResetConfirmPage, PasswordResetRequestForm } from './PasswordResetForms.jsx'

vi.mock('../api/client.js', () => ({ default: { post: vi.fn() } }))

const resetHash = '#reset?uid=encoded-user-id&token=active-reset-token'

describe('PasswordResetRequestForm', () => {
  beforeEach(() => vi.clearAllMocks())

  it('shows the API generic success response for a reset request', async () => {
    const user = userEvent.setup()
    api.post.mockResolvedValue({
      data: { detail: 'If that email address belongs to an active account, a password reset link has been sent.' },
    })
    render(<PasswordResetRequestForm onBack={vi.fn()} />)
    await user.type(screen.getByLabelText('Institutional email'), 'person@example.edu')
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('status')).toHaveTextContent(
      'If that email address belongs to an active account, a password reset link has been sent.',
    )
    expect(api.post).toHaveBeenCalledWith('auth/password-reset/', { email: 'person@example.edu' })
  })

  it('presents identical feedback for any submitted address', async () => {
    const user = userEvent.setup()
    const message = 'If that email address belongs to an active account, a password reset link has been sent.'
    api.post.mockResolvedValue({ data: { detail: message } })
    render(<PasswordResetRequestForm onBack={vi.fn()} />)
    const email = screen.getByLabelText('Institutional email')
    await user.type(email, 'known@example.edu')
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('status')).toHaveTextContent(message)
    await user.clear(email)
    await user.type(email, 'unknown@example.edu')
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('status')).toHaveTextContent(message)
    expect(api.post).toHaveBeenCalledTimes(2)
  })
})

describe('PasswordResetConfirmPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.history.replaceState(null, '', '/#')
  })

  it('validates matching passwords before submitting reset credentials', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/' + resetHash)
    render(<PasswordResetConfirmPage onBack={vi.fn()} />)
    await user.type(screen.getByLabelText('New password'), 'Strong-password-2026')
    await user.type(screen.getByLabelText('Confirm new password'), 'Different-password-2026')
    await user.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The passwords do not match.')
    expect(api.post).not.toHaveBeenCalled()
  })

  it('submits uid, token and password, then clears the reset hash and in-memory fields', async () => {
    const user = userEvent.setup()
    const onBack = vi.fn()
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    window.history.replaceState(null, '', '/' + resetHash)
    api.post.mockResolvedValue({ status: 204, data: null })
    render(<PasswordResetConfirmPage onBack={onBack} />)
    await user.type(screen.getByLabelText('New password'), 'Strong-password-2026')
    await user.type(screen.getByLabelText('Confirm new password'), 'Strong-password-2026')
    await user.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Your password has been reset.')
    expect(api.post).toHaveBeenCalledWith('auth/password-reset/confirm/', {
      uid: 'encoded-user-id',
      token: 'active-reset-token',
      new_password: 'Strong-password-2026',
    })
    expect(window.location.hash).toBe('')
    expect(screen.queryByLabelText('New password')).not.toBeInTheDocument()
    expect(setItem).not.toHaveBeenCalled()
    setItem.mockRestore()
    await user.click(screen.getByRole('button', { name: 'Back to sign in' }))
    expect(onBack).toHaveBeenCalledOnce()
  })

  it('shows an expired or invalid link error and clears its token from the URL', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/' + resetHash)
    api.post.mockRejectedValue({
      response: {
        status: 400,
        data: { code: 'invalid_password_reset', detail: 'This password reset link is invalid or has expired.' },
      },
    })
    render(<PasswordResetConfirmPage onBack={vi.fn()} />)
    await user.type(screen.getByLabelText('New password'), 'Strong-password-2026')
    await user.type(screen.getByLabelText('Confirm new password'), 'Strong-password-2026')
    await user.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This password reset link is invalid or has expired.')
    expect(window.location.hash).toBe('')
    expect(screen.getByRole('button', { name: 'Request another reset link' })).toBeInTheDocument()
  })

  it('shows backend password validation errors without hiding the form', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/' + resetHash)
    api.post.mockRejectedValue({
      response: { status: 400, data: { new_password: ['This password is too common.'] } },
    })
    render(<PasswordResetConfirmPage onBack={vi.fn()} />)
    await user.type(screen.getByLabelText('New password'), 'password')
    await user.type(screen.getByLabelText('Confirm new password'), 'password')
    await user.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('new_password: This password is too common.')
    expect(screen.getByLabelText('New password')).toBeInTheDocument()
  })

  it('handles a missing or malformed reset link with a recoverable path', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/#reset?uid=&token=')
    const onBack = vi.fn()
    render(<PasswordResetConfirmPage onBack={onBack} />)
    expect(screen.getByRole('alert')).toHaveTextContent('incomplete or invalid')
    await user.click(screen.getByRole('button', { name: 'Request another reset link' }))
    expect(onBack).toHaveBeenCalledOnce()
    expect(window.location.hash).toBe('')
  })
})
