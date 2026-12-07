import { useState } from 'react'
import api from '../api/client.js'
import { clearPublicHash, readPasswordResetCredentials } from './passwordResetRoute.js'

const genericResetMessage = 'If that email address belongs to an active account, a password reset link has been sent.'

function apiErrorMessage(error) {
  const data = error.response?.data
  if (!data) return 'Could not reach UniSpace. Check that the backend is running.'
  const code = data.code ?? data.detail?.code
  const detail = data.detail?.detail ?? data.detail
  if (typeof detail === 'string') return detail
  const details = detail && typeof detail === 'object' ? detail : data
  if (details && typeof details === 'object') {
    const messages = Object.entries(details).flatMap(([field, value]) =>
      (Array.isArray(value) ? value : [value])
        .filter((item) => typeof item === 'string')
        .map((item) => ['detail', 'code'].includes(field) ? item : `${field}: ${item}`),
    )
    if (messages.length) return messages.join(' ')
  }
  if (code === 'throttle_cache_unavailable') {
    return 'Password reset is temporarily unavailable. Please try again later.'
  }
  if (error.response.status === 429) {
    return 'Too many reset attempts. Please wait a while and try again.'
  }
  return 'The password reset request could not be completed. Please try again.'
}

export function PasswordResetRequestForm({ onBack }) {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setMessage('')
    setError('')
    setIsSubmitting(true)
    try {
      const { data } = await api.post('auth/password-reset/', { email })
      setMessage(data.detail || genericResetMessage)
    } catch (requestError) {
      setError(apiErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="password-reset-form" aria-labelledby="password-reset-request-title">
      <p className="eyebrow">Account access</p>
      <h1 id="password-reset-request-title">Reset your password</h1>
      <p className="login-intro">Enter your institutional email. If it belongs to an active account, we’ll send a reset link.</p>
      {message && <p className="alert alert-success" role="status">{message}</p>}
      {error && <p className="alert alert-danger" role="alert">{error}</p>}
      <form className="login-form" onSubmit={submit}>
        <div className="login-field">
          <label className="form-label" htmlFor="reset-email">Institutional email</label>
          <input
            autoComplete="email"
            className="form-control"
            id="reset-email"
            name="email"
            onChange={(event) => setEmail(event.target.value)}
            required
            type="email"
            value={email}
          />
        </div>
        <button className="btn btn-primary w-100" disabled={isSubmitting} type="submit">
          {isSubmitting ? 'Sending…' : 'Send reset link'}
        </button>
      </form>
      <button className="btn btn-link px-0 mt-3" onClick={onBack} type="button">Back to sign in</button>
    </div>
  )
}

export function PasswordResetConfirmPage({ onBack }) {
  const [credentials, setCredentials] = useState(
    () => readPasswordResetCredentials(window.location.hash),
  )
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (!credentials?.uid || !credentials?.token) {
      setError('This password reset link is incomplete or invalid. Request a new link to continue.')
      return
    }
    if (password !== confirmation) {
      setError('The passwords do not match.')
      return
    }

    setIsSubmitting(true)
    try {
      await api.post('auth/password-reset/confirm/', {
        uid: credentials.uid,
        token: credentials.token,
        new_password: password,
      })
      clearPublicHash()
      setCredentials(null)
      setPassword('')
      setConfirmation('')
      setSuccess(true)
    } catch (requestError) {
      const code = requestError.response?.data?.code ?? requestError.response?.data?.detail?.code
      setError(apiErrorMessage(requestError))
      if (code === 'invalid_password_reset') {
        clearPublicHash()
        setCredentials(null)
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  function returnToSignIn() {
    clearPublicHash()
    setCredentials(null)
    onBack()
  }

  return (
    <main className="login-page password-reset-page">
      <section className="login-card" aria-labelledby="password-reset-confirm-title">
        <a className="brand login-brand" href="#overview" aria-label="UniSpace home" onClick={(event) => { event.preventDefault(); returnToSignIn() }}>
          <span className="brand-mark" aria-hidden="true">U</span>
          <span>UniSpace</span>
        </a>
        <p className="eyebrow mt-4">Account access</p>
        <h1 id="password-reset-confirm-title">Choose a new password</h1>

        {success ? (
          <>
            <p className="alert alert-success" role="status">Your password has been reset. You can now sign in with the new password.</p>
            <button className="btn btn-primary w-100" onClick={returnToSignIn} type="button">Back to sign in</button>
          </>
        ) : !credentials?.uid || !credentials?.token ? (
          <>
            <p className="alert alert-warning" role="alert">
              {error || 'This password reset link is incomplete or invalid. Request a new link to continue.'}
            </p>
            <button className="btn btn-primary w-100" onClick={returnToSignIn} type="button">Request another reset link</button>
          </>
        ) : (
          <>
            <p className="login-intro">Choose a password for your UniSpace account.</p>
            {error && <p className="alert alert-danger" role="alert">{error}</p>}
            <form className="login-form" onSubmit={submit}>
              <div className="login-field">
                <label className="form-label" htmlFor="new-password">New password</label>
                <input
                  autoComplete="new-password"
                  className="form-control"
                  id="new-password"
                  name="new_password"
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </div>
              <div className="login-field">
                <label className="form-label" htmlFor="confirm-password">Confirm new password</label>
                <input
                  autoComplete="new-password"
                  className="form-control"
                  id="confirm-password"
                  name="confirm_password"
                  onChange={(event) => setConfirmation(event.target.value)}
                  required
                  type="password"
                  value={confirmation}
                />
              </div>
              <button className="btn btn-primary w-100" disabled={isSubmitting} type="submit">
                {isSubmitting ? 'Updating password…' : 'Update password'}
              </button>
            </form>
            <button className="btn btn-link px-0 mt-3" onClick={returnToSignIn} type="button">Back to sign in</button>
          </>
        )}
      </section>
    </main>
  )
}
