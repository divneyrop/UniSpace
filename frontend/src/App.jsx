import { Fragment, lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { useAuth } from './auth/useAuth.js'
import InvitationAcceptance from './invitations/InvitationAcceptance.jsx'
import { PasswordResetConfirmPage, PasswordResetRequestForm } from './auth/PasswordResetForms.jsx'
import InstitutionLanding from './auth/InstitutionLanding.jsx'
import InstitutionSwitcher from './shell/InstitutionSwitcher.jsx'
import {
  canManageCampusResources,
  canManageInstitutionCatalog,
  isCampusManager,
  isInstitutionAdmin,
  isRequesterRole,
  roleLabel,
} from './auth/roles.js'

// Each workspace loads only when the role and view need it, so a student does
// not download the admin screens and the first paint stays small.
const InvitationManagementPanel = lazy(() => import('./invitations/InvitationManagementPanel.jsx'))
const MaintenanceWorkspace = lazy(() => import('./maintenance/MaintenanceWorkspace.jsx'))
const ResourceBrowser = lazy(() => import('./resources/ResourceBrowser.jsx'))
const BookingWorkspace = lazy(() => import('./bookings/BookingWorkspace.jsx'))
const BookingReviewWorkspace = lazy(() => import('./bookings/BookingReviewWorkspace.jsx'))
const NotificationCenter = lazy(() => import('./notifications/NotificationCenter.jsx'))
const AnalyticsWorkspace = lazy(() => import('./analytics/AnalyticsWorkspace.jsx'))
const InstitutionSettingsWorkspace = lazy(() => import('./institutions/InstitutionSettingsWorkspace.jsx'))
const MembershipAdministrationWorkspace = lazy(() => import('./memberships/MembershipAdministrationWorkspace.jsx'))
const InstitutionAdminOverview = lazy(() => import('./overview/InstitutionAdminOverview.jsx'))
const CampusManagerOverview = lazy(() => import('./overview/CampusManagerOverview.jsx'))
const PersonalOverview = lazy(() => import('./overview/PersonalOverview.jsx'))
const PlatformConsole = lazy(() => import('./platform/PlatformConsole.jsx'))
import { writeRoute } from './shell/routeState.js'
import { useRoute } from './shell/useRoute.js'
import NotificationBell from './shell/NotificationBell.jsx'
import SessionMenu from './shell/SessionMenu.jsx'
import api from './api/client.js'
import { clearPublicHash, readPublicAuthRoute } from './auth/passwordResetRoute.js'
import './App.css'
import './wayfinding.css'

const navigationGroupsByRole = {
  institution_admin: [
    { label: 'Workspace', items: [{ id: 'overview', label: 'Overview' }] },
    {
      label: 'Operations',
      items: [
        { id: 'resources', label: 'Resource management' },
        { badge: 'pendingBookings', id: 'bookings', label: 'Booking approvals' },
        { badge: 'activeMaintenance', id: 'maintenance', label: 'Maintenance' },
      ],
    },
    {
      label: 'Administration',
      items: [
        { id: 'memberships', label: 'Memberships' },
        { id: 'invitations', label: 'Invitations' },
        { id: 'institution', label: 'Institution settings' },
      ],
    },
    { label: 'Insights', items: [{ id: 'analytics', label: 'Analytics' }] },
  ],
  campus_manager: [
    { label: 'Workspace', items: [{ id: 'overview', label: 'Overview' }] },
    {
      label: 'Operations',
      items: [
        { id: 'resources', label: 'Campus resources' },
        { badge: 'pendingBookings', id: 'bookings', label: 'Booking approvals' },
        { badge: 'activeMaintenance', id: 'maintenance', label: 'Maintenance' },
      ],
    },
    {
      label: 'Administration',
      items: [{ id: 'invitations', label: 'Invitations' }],
    },
    { label: 'Insights', items: [{ id: 'analytics', label: 'Analytics' }] },
  ],
  lecturer: [
    { label: '', items: [{ id: 'overview', label: 'Overview' }] },
    {
      label: '',
      items: [
        { id: 'resources', label: 'Browse resources' },
        { id: 'bookings', label: 'My bookings' },
        { id: 'notifications', label: 'Notifications' },
      ],
    },
  ],
  student: [
    { label: '', items: [{ id: 'overview', label: 'Overview' }] },
    {
      label: '',
      items: [
        { id: 'resources', label: 'Browse resources' },
        { id: 'bookings', label: 'My bookings' },
        { id: 'notifications', label: 'Notifications' },
      ],
    },
  ],
}

function friendlyShellError(message) {
  if (!message) return ''
  if (/unauthori[sz]ed|not authenticated|invalid token/i.test(message)) {
    return 'Your session ended. Sign in again to continue.'
  }
  return message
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
            <p className="login-intro">Sign in with your UniSpace account.</p>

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
            <p className="security-note mb-0">Your institution or UniSpace operator manages your access.</p>
          </>
        )}
      </section>
    </main>
  )
}

function Workspace() {
  const { activeInstitutionId, error, logout, selectInstitution, user } = useAuth()
  const route = useRoute()
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false)
  const [openingInstitutionId, setOpeningInstitutionId] = useState(null)
  const [isSwitchingInstitution, setIsSwitchingInstitution] = useState(false)
  const [dismissedShellError, setDismissedShellError] = useState('')
  const [unreadCount, setUnreadCount] = useState(0)
  const [shellCounts, setShellCounts] = useState({ activeMaintenance: 0, pendingBookings: 0 })

  const activeMembership = user.memberships.find(
    (membership) =>
      membership.institution.id === activeInstitutionId &&
      membership.status === 'active',
  )
  const activeMemberships = user.memberships.filter(
    (membership) => membership.status === 'active',
  )
  const role = activeMembership?.role
  const platformOnly = user.is_platform_admin && activeMemberships.length === 0
  const isPlatformConsole = user.is_platform_admin && (!route.view || route.view === 'platform')
  const defaultView = user.is_platform_admin ? 'platform' : 'overview'
  const navigationGroups = isPlatformConsole || platformOnly
    ? [{ label: 'Platform', items: [{ id: 'platform', label: 'Institutions' }] }]
    : navigationGroupsByRole[role] ?? []
  const navigation = navigationGroups.flatMap((group) => group.items)
  const allowedViewKey = [...navigation.map((item) => item.id), 'notifications'].join('|')
  const allowedViews = useMemo(() => new Set(allowedViewKey.split('|')), [allowedViewKey])
  const activeView = route.view === 'platform' && user.is_platform_admin
    ? 'platform'
    : route.view && allowedViews.has(route.view) ? route.view : defaultView
  const unknownView = role && route.view && !allowedViews.has(route.view) ? route.view : ''

  useEffect(() => {
    // Wait until a role is known: a deep link must survive sign-in and the
    // institution landing screen instead of being rewritten too early.
    if ((role || platformOnly) && !route.view) writeRoute(defaultView, {}, { replace: true })
  }, [defaultView, platformOnly, role, route.view])

  const syncResourceRoute = useCallback((params) => {
    writeRoute('resources', params, { replace: true })
  }, [])
  const syncNotificationRoute = useCallback((params) => {
    writeRoute('notifications', params, { replace: true })
  }, [])

  async function handleInstitutionChange(institutionId) {
    setIsSwitchingInstitution(true)
    writeRoute('overview', {})
    setDismissedShellError('')
    try {
      await selectInstitution(institutionId)
    } finally {
      setIsSwitchingInstitution(false)
    }
  }

  async function openInstitution(institutionId) {
    setOpeningInstitutionId(institutionId)
    const selected = await selectInstitution(institutionId)
    if (selected) writeRoute('overview', {})
    setOpeningInstitutionId(null)
  }

  function navigateTo(view, params = {}) {
    writeRoute(view, params)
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

  useEffect(() => {
    if (!activeInstitutionId || !canManageCampusResources(role)) {
      return undefined
    }

    let current = true
    Promise.all([
      api.get('bookings/', { params: { status: 'pending' } }),
      api.get('maintenance/', { params: { status: 'scheduled' } }),
      api.get('maintenance/', { params: { status: 'in_progress' } }),
    ]).then(([pending, scheduled, inProgress]) => {
      if (!current) return
      const countOf = (response) => {
        const data = response.data
        return data.count ?? (data.results ?? data).length
      }
      setShellCounts({
        activeMaintenance: countOf(scheduled) + countOf(inProgress),
        pendingBookings: countOf(pending),
      })
    }).catch(() => {
      if (current) setShellCounts({ activeMaintenance: 0, pendingBookings: 0 })
    })

    return () => { current = false }
  }, [activeInstitutionId, activeView, role])

  useEffect(() => {
    let current = true
    api.get('notifications/unread-count/', { skipInstitutionContext: true })
      .then(({ data }) => {
        if (current) setUnreadCount(data.unread_count ?? 0)
      })
      .catch(() => {
        if (current) setUnreadCount(0)
      })
    return () => { current = false }
  }, [activeInstitutionId, activeView])

  const userName = [user.first_name, user.last_name].filter(Boolean).join(' ') || user.email
  const shellError = friendlyShellError(error)

  if (activeMemberships.length > 1 && !activeMembership && !isPlatformConsole) {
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
        <div className="shell-actions">
          {activeMemberships.length > 1 ? (
            <InstitutionSwitcher
              busy={isSwitchingInstitution}
              institutions={activeMemberships.map((membership) => membership.institution)}
              onChange={handleInstitutionChange}
              value={activeInstitutionId}
            />
          ) : activeMembership ? (
            <span className="header-institution-name">
              {activeMembership.institution.name}
            </span>
          ) : null}
          {user.is_platform_admin && (
            <button
              aria-current={isPlatformConsole ? 'page' : undefined}
              className={`btn btn-sm ${isPlatformConsole ? 'btn-primary' : 'btn-outline-secondary'}`}
              onClick={() => navigateTo('platform')}
              type="button"
            >
              Platform console
            </button>
          )}
          <NotificationBell
            count={unreadCount}
            isActive={activeView === 'notifications'}
            onOpen={() => navigateTo('notifications')}
          />
          <SessionMenu
            isSigningOut={isLoggingOut}
            onSignOut={handleLogout}
            roleLabel={isPlatformConsole || platformOnly ? 'Platform Admin' : roleLabel(role) || user.email}
            userEmail={user.email}
            userName={userName}
          />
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
            <p className="eyebrow mb-0">Navigation</p>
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
            {navigationGroups.map((group, groupIndex) => (
              <div className="sidebar-group" key={`${group.label}-${groupIndex}`}>
                {group.label ? <p className="sidebar-group-label">{group.label}</p> : null}
                {group.items.map((item) => {
                  const badgeCount = item.badge ? shellCounts[item.badge] : 0
                  return (
                    <button
                      aria-current={activeView === item.id ? 'page' : undefined}
                      className={`nav-link${activeView === item.id ? ' active' : ''}`}
                      key={item.id}
                      onClick={() => navigateTo(item.id)}
                      type="button"
                    >
                      <span>{item.label}</span>
                      {badgeCount > 0 && (
                        <span
                          aria-label={`${badgeCount} items need attention`}
                          className="nav-badge"
                        >
                          {badgeCount}
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            ))}
          </nav>
          {(isPlatformConsole || platformOnly) && <div className="role-badge badge">Platform Admin</div>}
          {activeMembership && !isPlatformConsole && <div className="role-badge badge">{roleLabel(role)}</div>}
        </aside>

        <section className="content workspace-content container-fluid" aria-live="polite">
          {shellError && shellError !== dismissedShellError && (
            <div className="shell-alert" role="alert">
              <p>{shellError}</p>
              <button
                className="shell-alert-dismiss"
                onClick={() => setDismissedShellError(shellError)}
                type="button"
              >
                Dismiss
              </button>
            </div>
          )}

          <Suspense
            fallback={<p className="loading-message" role="status">Loading this section…</p>}
          >
          {unknownView ? (
            <>
              <p className="eyebrow">Not available</p>
              <h1>This section is not open to you</h1>
              <p className="content-intro">
                “{unknownView}” is not part of your role in this institution. A link may be old,
                or it may belong to another role.
              </p>
              <button className="btn btn-primary" onClick={() => navigateTo('overview')} type="button">
                Go to my overview
              </button>
            </>
          ) : activeView === 'platform' && user.is_platform_admin ? (
            <PlatformConsole user={user} />
          ) : activeView === 'bookings' && isRequesterRole(role) ? (
            <BookingWorkspace
              initialParams={route.params}
              key={'booking:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
            />
          ) : activeView === 'bookings' && canManageCampusResources(role) ? (
            <BookingReviewWorkspace
              campusAssignments={activeMembership?.campus_assignments ?? []}
              currentUserEmail={user.email}
              initialParams={route.params}
              institutionName={activeMembership?.institution.name ?? ''}
              key={'booking-review:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'notifications' ? (
            <NotificationCenter
              initialParams={route.params}
              onOpenBookings={(bookingId) => navigateTo('bookings', bookingId ? { booking: bookingId } : {})}
              onRouteChange={syncNotificationRoute}
              onUnreadCountChange={setUnreadCount}
            />
          ) : activeView === 'analytics' ? (
            <AnalyticsWorkspace
              key={'analytics:' + activeInstitutionId + ':' + role}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'resources' ? (
            <ResourceBrowser
              initialParams={route.params}
              institutionId={activeInstitutionId}
              onOpenInstitutionSettings={() => navigateTo('institution')}
              onOpenMaintenance={() => navigateTo('maintenance')}
              onRequestBooking={(prefill) => navigateTo('bookings', prefill)}
              onRouteChange={syncResourceRoute}
              role={role}
            />
          ) : activeView === 'maintenance' ? (
            <MaintenanceWorkspace
              initialParams={route.params}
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
          ) : activeView === 'institution' && canManageInstitutionCatalog(role) ? (
            <InstitutionSettingsWorkspace
              key={`institution:${activeInstitutionId}:${role}`}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'memberships' && canManageInstitutionCatalog(role) ? (
            <MembershipAdministrationWorkspace
              key={`memberships:${activeInstitutionId}:${role}`}
              currentUserEmail={user.email}
              institutionId={activeInstitutionId}
              role={role}
            />
          ) : activeView === 'overview' && isInstitutionAdmin(role) && activeInstitutionId ? (
            <InstitutionAdminOverview
              firstName={user.first_name || user.email}
              institutionId={activeInstitutionId}
              institutionName={activeMembership?.institution.name ?? ''}
              key={`overview:${activeInstitutionId}`}
              onNavigate={navigateTo}
            />
          ) : activeView === 'overview' && isCampusManager(role) && activeInstitutionId ? (
            <CampusManagerOverview
              campusAssignments={activeMembership?.campus_assignments ?? []}
              firstName={user.first_name || user.email}
              institutionId={activeInstitutionId}
              institutionName={activeMembership?.institution.name ?? ''}
              key={`overview:${activeInstitutionId}`}
              onNavigate={navigateTo}
            />
          ) : activeView === 'overview' && activeInstitutionId ? (
            <PersonalOverview
              firstName={user.first_name || user.email}
              institutionId={activeInstitutionId}
              key={`overview:${activeInstitutionId}`}
              onNavigate={navigateTo}
              role={role}
            />
          ) : activeView === 'overview' ? (
            <>
              <p className="eyebrow">Workspace</p>
              <h1>Overview</h1>
              <div className="notice">
                {activeMemberships.length
                  ? 'Select an active institution to load your role-specific overview.'
                  : 'Your account does not have an active institution membership.'}
              </div>
            </>
          ) : (
            <>
              <p className="eyebrow">Role-aware navigation</p>
              <h1>{navigation.find((item) => item.id === activeView)?.label}</h1>
              <p className="content-intro">
                This section is still being connected.
              </p>
            </>
          )}
          </Suspense>
        </section>
      </div>
    </main>
  )
}

function App() {
  const { isRestoring, user } = useAuth()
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
  if (isRestoring) {
    return (
      <main className="login-page">
        <section className="login-card" aria-live="polite">
          <p className="eyebrow">UniSpace</p>
          <h1>Restoring your session</h1>
          <p className="login-intro">Loading your institution and role. This takes a moment.</p>
        </section>
      </main>
    )
  }
  return user ? <Workspace /> : <LoginForm />
}

export default App

