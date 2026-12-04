import { useEffect, useState } from 'react'
import { useAuth } from './auth/useAuth.js'
import InvitationAcceptance from './invitations/InvitationAcceptance.jsx'
import InvitationManagementPanel from './invitations/InvitationManagementPanel.jsx'
import ResourceBrowser from './resources/ResourceBrowser.jsx'
import './App.css'

const navigationByRole = {
  institution_admin: [
    { id: 'resources', label: 'Resource management' },
    { id: 'invitations', label: 'Invitations' },
    { id: 'bookings', label: 'Booking approvals' },
    { id: 'institution', label: 'Institution settings' },
  ],
  campus_manager: [
    { id: 'resources', label: 'Campus resources' },
    { id: 'invitations', label: 'Invitations' },
    { id: 'bookings', label: 'Booking approvals' },
  ],
  lecturer: [
    { id: 'resources', label: 'Browse resources' },
    { id: 'bookings', label: 'My bookings' },
  ],
  student: [
    { id: 'resources', label: 'Browse resources' },
    { id: 'bookings', label: 'My bookings' },
  ],
}

const roleLabels = {
  institution_admin: 'Institution admin',
  campus_manager: 'Campus manager',
  lecturer: 'Lecturer',
  student: 'Student',
}

function getErrorMessage(error) {
  if (error.response?.status === 401) {
    return 'Unable to sign in. Check your email and password.'
  }
  if (!error.response) {
    return 'Could not reach UniSpace. Check that the backend is running.'
  }
  return 'Could not load your account. Please try again.'
}

function getInvitationToken() {
  return new URLSearchParams(window.location.hash.slice(1)).get('invite')
}

function LoginForm() {
  const { error: authError, login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setIsSubmitting(true)

    try {
      await login({ email, password })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <p className="eyebrow">Campus resource management</p>
        <h1 id="login-title">Welcome to UniSpace</h1>
        <p className="login-intro">Sign in with your institutional account.</p>

        <form className="login-form" onSubmit={handleSubmit}>
          <label htmlFor="email">Institutional email</label>
          <input
            autoComplete="username"
            id="email"
            name="email"
            onChange={(event) => setEmail(event.target.value)}
            required
            type="email"
            value={email}
          />

          <label htmlFor="password">Password</label>
          <input
            autoComplete="current-password"
            id="password"
            name="password"
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />

          {(error || authError) && (
            <p className="form-error" role="alert">
              {error || authError}
            </p>
          )}

          <button className="primary-button" disabled={isSubmitting} type="submit">
            {isSubmitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="security-note">Your sign-in is verified by UniSpace.</p>
      </section>
    </main>
  )
}

function Workspace() {
  const { activeInstitutionId, error, logout, selectInstitution, user } = useAuth()
  const [activeView, setActiveView] = useState('overview')
  const [isLoggingOut, setIsLoggingOut] = useState(false)

  const activeMembership = user.memberships.find(
    (membership) =>
      membership.institution.id === activeInstitutionId &&
      membership.status === 'active',
  )
  const activeMemberships = user.memberships.filter(
    (membership) => membership.status === 'active',
  )
  const role = activeMembership?.role
  const navigation = navigationByRole[role] ?? []
  const selectedNavigationItem = navigation.find((item) => item.id === activeView)

  async function handleInstitutionChange(event) {
    setActiveView('overview')
    await selectInstitution(event.target.value)
  }

  async function handleLogout() {
    setIsLoggingOut(true)
    try {
      await logout()
    } finally {
      setIsLoggingOut(false)
    }
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <a className="brand" href="#overview" onClick={() => setActiveView('overview')}>
          UniSpace
        </a>
        <div className="account-actions">
          <span>{user.email}</span>
          <button className="text-button" disabled={isLoggingOut} onClick={handleLogout} type="button">
            {isLoggingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>

      <div className="workspace-layout">
        <aside className="sidebar">
          <p className="eyebrow">Workspace</p>
          <nav aria-label="Main navigation">
            <button
              aria-current={activeView === 'overview' ? 'page' : undefined}
              className={activeView === 'overview' ? 'nav-item active' : 'nav-item'}
              onClick={() => setActiveView('overview')}
              type="button"
            >
              Overview
            </button>
            {navigation.map((item) => (
              <button
                aria-current={activeView === item.id ? 'page' : undefined}
                className={activeView === item.id ? 'nav-item active' : 'nav-item'}
                key={item.id}
                onClick={() => setActiveView(item.id)}
                type="button"
              >
                {item.label}
              </button>
            ))}
          </nav>
          {activeMembership && (
            <div className="role-badge">{roleLabels[role] ?? role}</div>
          )}
        </aside>

        <section className="content" aria-live="polite">
          {error && <p className="notice error-notice" role="alert">{error}</p>}

          {activeMemberships.length > 1 && (
            <label className="institution-picker">
              <span>Active institution</span>
              <select onChange={handleInstitutionChange} value={activeInstitutionId ?? ''}>
                <option disabled value="">Select an institution</option>
                {activeMemberships.map((membership) => (
                  <option
                    key={membership.institution.id}
                    value={membership.institution.id}
                  >
                    {membership.institution.name}
                  </option>
                ))}
              </select>
            </label>
          )}

          {activeView === 'resources' ? (
            <ResourceBrowser institutionId={activeInstitutionId} role={role} />
          ) : activeView === 'invitations' ? (
            <InvitationManagementPanel
              key={`${activeInstitutionId}:${role}`}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'overview' ? (
            <>
              <p className="eyebrow">Authenticated workspace</p>
              <h1>Hello, {user.first_name || user.email}</h1>
              <p className="content-intro">
                Your account details were loaded from the UniSpace API.
              </p>
              {activeMembership ? (
                <div className="summary-card">
                  <span className="summary-label">Active institution</span>
                  <strong>{activeMembership.institution.name}</strong>
                  <span>{roleLabels[role] ?? role}</span>
                </div>
              ) : (
                <div className="notice">
                  {activeMemberships.length
                    ? 'Select an active institution to load your role-specific workspace.'
                    : 'Your account does not have an active institution membership.'}
                </div>
              )}
            </>
          ) : (
            <>
              <p className="eyebrow">Role-aware navigation</p>
              <h1>{selectedNavigationItem?.label}</h1>
              <p className="content-intro">
                This section will be connected when its backend API is available.
              </p>
            </>
          )}
        </section>
      </div>
    </main>
  )
}

function App() {
  const { user } = useAuth()
  const [invitationToken, setInvitationToken] = useState(getInvitationToken)

  useEffect(() => {
    function updateInvitationToken() {
      setInvitationToken(getInvitationToken())
    }

    window.addEventListener('hashchange', updateInvitationToken)
    return () => window.removeEventListener('hashchange', updateInvitationToken)
  }, [])

  function continueToSignIn() {
    window.history.replaceState(
      null,
      '',
      `${window.location.pathname}${window.location.search}`,
    )
    setInvitationToken(null)
  }

  if (invitationToken) {
    return (
      <InvitationAcceptance
        onContinue={continueToSignIn}
        token={invitationToken}
      />
    )
  }
  return user ? <Workspace /> : <LoginForm />
}

export default App
