import { Fragment, useEffect, useState } from 'react'
import { useAuth } from './auth/useAuth.js'
import InvitationAcceptance from './invitations/InvitationAcceptance.jsx'
import InvitationManagementPanel from './invitations/InvitationManagementPanel.jsx'
import MaintenanceWorkspace from './maintenance/MaintenanceWorkspace.jsx'
import ResourceBrowser from './resources/ResourceBrowser.jsx'
import BookingWorkspace from './bookings/BookingWorkspace.jsx'
import BookingReviewWorkspace from './bookings/BookingReviewWorkspace.jsx'
import NotificationCenter from './notifications/NotificationCenter.jsx'
import AnalyticsWorkspace from './analytics/AnalyticsWorkspace.jsx'
import InstitutionSettingsWorkspace from './institutions/InstitutionSettingsWorkspace.jsx'
import MembershipAdministrationWorkspace from './memberships/MembershipAdministrationWorkspace.jsx'
import { PasswordResetConfirmPage, PasswordResetRequestForm } from './auth/PasswordResetForms.jsx'
import InstitutionLanding from './auth/InstitutionLanding.jsx'
import { clearPublicHash, readPublicAuthRoute } from './auth/passwordResetRoute.js'
import './App.css'
import './wayfinding.css'

const navigationByRole = {
  institution_admin: [
    { id: 'resources', label: 'Resource management' },
    { id: 'maintenance', label: 'Maintenance' },
    { id: 'invitations', label: 'Invitations' },
    { id: 'bookings', label: 'Booking approvals' },
    { id: 'institution', label: 'Institution settings' },
    { id: 'memberships', label: 'Memberships' },
    { id: 'notifications', label: 'Notifications' },
    { id: 'analytics', label: 'Analytics' },
  ],
  campus_manager: [
    { id: 'resources', label: 'Campus resources' },
    { id: 'maintenance', label: 'Maintenance' },
    { id: 'invitations', label: 'Invitations' },
    { id: 'bookings', label: 'Booking approvals' },
    { id: 'notifications', label: 'Notifications' },
    { id: 'analytics', label: 'Analytics' },
  ],
  lecturer: [
    { id: 'resources', label: 'Browse resources' },
    { id: 'bookings', label: 'My bookings' },
    { id: 'notifications', label: 'Notifications' },
  ],
  student: [
    { id: 'resources', label: 'Browse resources' },
    { id: 'bookings', label: 'My bookings' },
    { id: 'notifications', label: 'Notifications' },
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

const daySheetRooms = ['B204', 'Lab 2B', 'LT1']

const daySheetRows = [
  { hour: '08', cells: [['', ''], ['', ''], ['Lecture', 'taken']] },
  { hour: '09', cells: [['Seminar', 'taken'], ['', ''], ['Lecture', 'taken']] },
  { hour: '10', cells: [['', ''], ['Lab session', 'taken'], ['Lecture', 'taken']] },
  { hour: '11', cells: [['Seminar', 'taken'], ['Lab session', 'taken'], ['', '']] },
  { hour: '12', cells: [['', ''], ['Requested', 'request'], ['Lecture', 'taken']] },
  { hour: '13', cells: [['Tutorial', 'taken'], ['', ''], ['', '']] },
  { hour: '14', cells: [['', ''], ['Lab session', 'taken'], ['Tutorial', 'taken']] },
  { hour: '15', cells: [['', ''], ['', ''], ['Tutorial', 'taken']] },
]

function LoginForm() {
  const { error: authError, login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showResetRequest, setShowResetRequest] = useState(false)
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
      <div className="login-sheet" aria-hidden="true">
        <p className="login-sheet-mark">UniSpace</p>

        <div className="day-sheet">
          <span className="day-sheet-corner" />
          {daySheetRooms.map((room) => (
            <span className="day-sheet-room" key={room}>{room}</span>
          ))}
          {daySheetRows.map((row) => (
            <Fragment key={row.hour}>
              <span className="day-sheet-hour">{row.hour}</span>
              {row.cells.map(([label, state], index) => (
                <span
                  className={`day-sheet-cell${state ? ` is-${state}` : ''}`}
                  key={`${row.hour}-${daySheetRooms[index]}`}
                >
                  {label}
                </span>
              ))}
            </Fragment>
          ))}
        </div>

        <p className="login-sheet-note">
          Every room on the register, every hour accounted for.
        </p>
      </div>

      <section
        className="login-card"
        aria-labelledby={showResetRequest ? 'password-reset-request-title' : 'login-title'}
      >
        <a className="brand login-brand" href="#overview" aria-label="UniSpace home">
          <span className="brand-mark" aria-hidden="true">U</span>
          <span>UniSpace</span>
        </a>
        {showResetRequest ? (
          <PasswordResetRequestForm onBack={() => setShowResetRequest(false)} />
        ) : (
          <>
            <p className="eyebrow mt-4">Campus resource management</p>
            <h1 id="login-title">Welcome to UniSpace</h1>
            <p className="login-intro">Sign in with your institutional account.</p>

            <form className="login-form" onSubmit={handleSubmit}>
              <div className="login-field">
                <label className="form-label" htmlFor="email">Institutional email</label>
                <input
                  autoComplete="username"
                  className="form-control"
                  id="email"
                  name="email"
                  onChange={(event) => setEmail(event.target.value)}
                  required
                  type="email"
                  value={email}
                />
              </div>

              <div className="login-field">
                <label className="form-label" htmlFor="password">Password</label>
                <input
                  autoComplete="current-password"
                  className="form-control"
                  id="password"
                  name="password"
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </div>

              {(error || authError) && (
                <p className="alert alert-danger mb-0" role="alert">
                  {error || authError}
                </p>
              )}

              <button className="btn btn-primary w-100" disabled={isSubmitting} type="submit">
                {isSubmitting ? 'Signing in…' : 'Sign in'}
              </button>
            </form>
            <button className="btn btn-link px-0 mt-3" onClick={() => setShowResetRequest(true)} type="button">
              Forgot password?
            </button>
            <p className="security-note mb-0">Your institution manages your UniSpace access.</p>
          </>
        )}
      </section>
    </main>
  )
}

function Workspace() {
  const { activeInstitutionId, error, logout, selectInstitution, user } = useAuth()
  const [activeView, setActiveView] = useState('overview')
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false)
  const [openingInstitutionId, setOpeningInstitutionId] = useState(null)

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

  async function openInstitution(institutionId) {
    setOpeningInstitutionId(institutionId)
    const selected = await selectInstitution(institutionId)
    if (selected) setActiveView('overview')
    setOpeningInstitutionId(null)
  }

  function navigateTo(view) {
    setActiveView(view)
    setIsMobileNavOpen(false)
  }

  async function handleLogout() {
    setIsLoggingOut(true)
    try {
      await logout()
    } finally {
      setIsLoggingOut(false)
    }
  }

  useEffect(() => {
    if (!isMobileNavOpen) return undefined

    function closeOnEscape(event) {
      if (event.key === 'Escape') setIsMobileNavOpen(false)
    }

    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [isMobileNavOpen])

  const userName = [user.first_name, user.last_name].filter(Boolean).join(' ') || user.email
  const userInitial = userName.charAt(0).toUpperCase()

  if (activeMemberships.length > 1 && !activeMembership) {
    return (
      <InstitutionLanding
        accountName={user.first_name || user.email}
        error={error}
        isLoggingOut={isLoggingOut}
        memberships={activeMemberships}
        onLogout={handleLogout}
        onSelect={openInstitution}
        openingId={openingInstitutionId}
      />
    )
  }

  return (
    <main className="workspace">
      <header className="topbar navbar">
        <div className="topbar-brand-group">
          <button
            aria-controls="primary-navigation"
            aria-expanded={isMobileNavOpen}
            aria-label={isMobileNavOpen ? 'Close navigation' : 'Open navigation'}
            className="btn btn-outline-secondary mobile-menu-button"
            onClick={() => setIsMobileNavOpen((open) => !open)}
            type="button"
          >
            <span aria-hidden="true" className="menu-icon" />
          </button>
          <a className="brand" href="#overview" onClick={() => navigateTo('overview')}>
            <span className="brand-mark" aria-hidden="true">U</span>
            <span>UniSpace</span>
          </a>
        </div>
        <div className="account-actions">
          {activeMemberships.length > 1 ? (
            <label className="header-institution-picker">
              <span className="visually-hidden">Active institution</span>
              <select
                aria-label="Active institution"
                className="form-select form-select-sm"
                onChange={handleInstitutionChange}
                value={activeInstitutionId ?? ''}
              >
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
          ) : activeMembership ? (
            <span className="header-institution-name">
              {activeMembership.institution.name}
            </span>
          ) : null}
          <div className="account-identity">
            <span aria-hidden="true" className="account-avatar">{userInitial}</span>
            <span className="account-copy">
              <strong>{userName}</strong>
              <small>{roleLabels[role] ?? role ?? user.email}</small>
            </span>
          </div>
          <button
            className="btn btn-outline-secondary btn-sm sign-out-button"
            disabled={isLoggingOut}
            onClick={handleLogout}
            type="button"
          >
            {isLoggingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>

      <div className="workspace-layout">
        {isMobileNavOpen && (
          <button
            aria-label="Close navigation"
            className="sidebar-backdrop"
            onClick={() => setIsMobileNavOpen(false)}
            type="button"
          />
        )}
        <aside
          className={`sidebar${isMobileNavOpen ? ' is-open' : ''}`}
          id="primary-navigation"
        >
          <div className="sidebar-heading">
            <p className="eyebrow mb-0">Workspace</p>
            <button
              aria-label="Close navigation"
              className="btn btn-sm btn-outline-secondary sidebar-close-button"
              onClick={() => setIsMobileNavOpen(false)}
              type="button"
            >
              Close
            </button>
          </div>
          <nav aria-label="Main navigation" className="nav flex-column">
            <button
              aria-current={activeView === 'overview' ? 'page' : undefined}
              className={`nav-link${activeView === 'overview' ? ' active' : ''}`}
              onClick={() => navigateTo('overview')}
              type="button"
            >
              Overview
            </button>
            {navigation.map((item) => (
              <button
                aria-current={activeView === item.id ? 'page' : undefined}
                className={`nav-link${activeView === item.id ? ' active' : ''}`}
                key={item.id}
                onClick={() => navigateTo(item.id)}
                type="button"
              >
                {item.label}
              </button>
            ))}
          </nav>
          {activeMembership && <div className="role-badge badge">{roleLabels[role] ?? role}</div>}
        </aside>

        <section className="content workspace-content container-fluid" aria-live="polite">
          {error && <p className="notice error-notice" role="alert">{error}</p>}

          {activeView === 'bookings' && (role === 'lecturer' || role === 'student') ? (
            <BookingWorkspace
              key={'booking:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
            />
          ) : activeView === 'bookings' && (role === 'institution_admin' || role === 'campus_manager') ? (
            <BookingReviewWorkspace
              key={'booking-review:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'notifications' ? (
            <NotificationCenter onOpenBookings={() => navigateTo('bookings')} />
          ) : activeView === 'analytics' ? (
            <AnalyticsWorkspace
              key={'analytics:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'resources' ? (
            <ResourceBrowser institutionId={activeInstitutionId} onOpenInstitutionSettings={() => navigateTo('institution')} role={role} />
          ) : activeView === 'maintenance' ? (
            <MaintenanceWorkspace
              key={`${activeInstitutionId}:${role}`}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'invitations' ? (
            <InvitationManagementPanel
              key={`${activeInstitutionId}:${role}`}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'institution' && role === 'institution_admin' ? (
            <InstitutionSettingsWorkspace
              key={`institution:${activeInstitutionId}:${role}`}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'memberships' && role === 'institution_admin' ? (
            <MembershipAdministrationWorkspace
              key={`memberships:${activeInstitutionId}:${role}`}
              currentUserEmail={user.email}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'overview' ? (
            <>
              <div className="workspace-welcome">
                <div>
                  <p className="wayfinding-kicker">Your campus, in view</p>
                  <h1>Welcome, {user.first_name || user.email}</h1>
                  <p className="content-intro">
                    Find a room, keep track of your plans, and see what needs your attention.
                  </p>
                </div>
                {activeMembership && (
                  <button
                    className="welcome-action"
                    onClick={() => navigateTo('resources')}
                    type="button"
                  >
                    {role === 'student' || role === 'lecturer' ? 'Browse spaces' : 'View campus resources'}
                  </button>
                )}
              </div>
              {activeMembership ? (
                <div className="summary-card card">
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
                This section is still being connected.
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
  const [publicAuthRoute, setPublicAuthRoute] = useState(
    () => readPublicAuthRoute(window.location.hash),
  )

  useEffect(() => {
    function updatePublicAuthRoute() {
      setPublicAuthRoute(readPublicAuthRoute(window.location.hash))
    }

    window.addEventListener('hashchange', updatePublicAuthRoute)
    return () => window.removeEventListener('hashchange', updatePublicAuthRoute)
  }, [])

  function continueToSignIn() {
    clearPublicHash()
    setPublicAuthRoute({ type: 'login' })
  }

  if (publicAuthRoute.type === 'invite') {
    return (
      <InvitationAcceptance
        onContinue={continueToSignIn}
        token={publicAuthRoute.token}
      />
    )
  }
  if (publicAuthRoute.type === 'reset') {
    return <PasswordResetConfirmPage onBack={continueToSignIn} />
  }
  return user ? <Workspace /> : <LoginForm />
}

export default App

