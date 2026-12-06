import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { useAuth } from '../auth/useAuth.js'

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') {
    return detail
  }
  if (error.response?.data) {
    return JSON.stringify(error.response.data)
  }
  return 'Could not reach UniSpace. Check that the backend is running.'
}

export default function InvitationAcceptance({ onContinue, token }) {
  const { login, logout, user } = useAuth()
  const [invitation, setInvitation] = useState(null)
  const [mode, setMode] = useState('create')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [accepted, setAccepted] = useState(false)
  const [acceptedWhileSignedIn, setAcceptedWhileSignedIn] = useState(false)

  useEffect(() => {
    let cancelled = false
    api.post('invitations/preview/', { token })
      .then(({ data }) => {
        if (!cancelled) {
          setInvitation(data)
          setIsLoading(false)
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(getErrorMessage(requestError))
          setIsLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [token])

  async function handleAccept(event) {
    event.preventDefault()
    setError('')
    setIsSubmitting(true)
    const formData = new FormData(event.currentTarget)
    const isSigningIn = !user && mode === 'existing'
    let signedInForAcceptance = Boolean(user)

    try {
      if (isSigningIn) {
        await login({
          email: invitation.email,
          password: formData.get('login_password'),
        })
        signedInForAcceptance = true
      }

      const payload = { token }
      if (!user && !isSigningIn) {
        payload.first_name = formData.get('first_name')
        payload.last_name = formData.get('last_name')
        payload.password = formData.get('new_password')
      }
      await api.post('invitations/accept/', payload)
      setAcceptedWhileSignedIn(signedInForAcceptance)
      setAccepted(true)
    } catch (requestError) {
      if (requestError.response?.status === 401 && !user && mode === 'create') {
        setMode('existing')
        setError('This email already has an account. Sign in to accept the invitation.')
      } else {
        setError(getErrorMessage(requestError))
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleContinue() {
    if (acceptedWhileSignedIn) {
      await logout()
    }
    onContinue()
  }

  const signedInAsInvitee =
    user?.email?.toLowerCase() === invitation?.email?.toLowerCase()

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="invitation-title">
        <p className="eyebrow">Institution invitation</p>
        {isLoading ? (
          <p className="loading-message">Checking invitation…</p>
        ) : accepted ? (
          <>
            <h1 id="invitation-title">Invitation accepted</h1>
            <p className="login-intro">
              Your {invitation.role_display} membership at {invitation.institution.name}
              {' '}is now active.
            </p>
            <button className="primary-button" onClick={handleContinue} type="button">
              {acceptedWhileSignedIn ? 'Continue to sign in' : 'Go to sign in'}
            </button>
          </>
        ) : invitation ? (
          <>
            <h1 id="invitation-title">Join {invitation.institution.name}</h1>
            <p className="login-intro">
              Invitation for <strong>{invitation.email}</strong> as {invitation.role_display}.
            </p>

            {user && !signedInAsInvitee ? (
              <>
                <p className="notice error-notice" role="alert">
                  You are signed in as {user.email}. Sign out before accepting this invitation.
                </p>
                <button className="primary-button" onClick={logout} type="button">
                  Sign out
                </button>
              </>
            ) : (
              <>
                {!user && (
                  <div className="invitation-mode">
                    <button
                      aria-pressed={mode === 'create'}
                      className={mode === 'create' ? 'secondary-button selected' : 'secondary-button'}
                      onClick={() => setMode('create')}
                      type="button"
                    >
                      Create account
                    </button>
                    <button
                      aria-pressed={mode === 'existing'}
                      className={mode === 'existing' ? 'secondary-button selected' : 'secondary-button'}
                      onClick={() => setMode('existing')}
                      type="button"
                    >
                      I already have an account
                    </button>
                  </div>
                )}
                <form className="login-form" onSubmit={handleAccept}>
                  {mode === 'existing' && !user ? (
                    <div className="login-field">
                      <label htmlFor="login_password">Account password</label>
                      <input
                        autoComplete="current-password"
                        id="login_password"
                        name="login_password"
                        required
                        type="password"
                      />
                    </div>
                  ) : !user ? (
                    <>
                      <div className="login-field">
                        <label htmlFor="first_name">First name</label>
                        <input
                          autoComplete="given-name"
                          id="first_name"
                          name="first_name"
                          required
                        />
                      </div>
                      <div className="login-field">
                        <label htmlFor="last_name">Last name</label>
                        <input
                          autoComplete="family-name"
                          id="last_name"
                          name="last_name"
                          required
                        />
                      </div>
                      <div className="login-field">
                        <label htmlFor="new_password">Create password</label>
                        <input
                          autoComplete="new-password"
                          id="new_password"
                          name="new_password"
                          required
                          type="password"
                        />
                      </div>
                    </>
                  ) : null}
                  {error && <p className="form-error" role="alert">{error}</p>}
                  <button className="primary-button" disabled={isSubmitting} type="submit">
                    {isSubmitting ? 'Accepting…' : 'Accept invitation'}
                  </button>
                </form>
              </>
            )}
          </>
        ) : (
          <>
            <h1 id="invitation-title">Invitation unavailable</h1>
            <p className="notice error-notice" role="alert">{error}</p>
            <button className="primary-button" onClick={onContinue} type="button">
              Return to sign in
            </button>
          </>
        )}
      </section>
    </main>
  )
}
