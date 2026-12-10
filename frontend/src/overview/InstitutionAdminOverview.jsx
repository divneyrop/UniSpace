import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { useDialogA11y } from '../hooks/useDialogA11y.js'
import { formatCampusDateTime, hasConfiguredTimezone } from '../utils/campusTime.js'

const queueLimit = 6
const auditLimit = 6

const auditActionLabels = {
  'membership.created': 'Membership created',
  'membership.role_changed': 'Membership role changed',
  'membership.suspended': 'Membership suspended',
  'membership.reactivated': 'Membership reactivated',
  'institution.settings_updated': 'Institution settings updated',
  'institution.updated': 'Institution settings updated',
  'invitation.created': 'Invitation sent',
  'invitation.revoked': 'Invitation revoked',
}

function getErrorText(error) {
  const data = error.response?.data
  if (!data) return 'Could not reach UniSpace. Check that the backend is running.'
  if (data.code === 'campus_timezone_not_configured') {
    return 'Campus activity needs a configured campus time zone.'
  }
  if (typeof data.detail === 'string') return data.detail
  const details = data.detail && typeof data.detail === 'object' ? data.detail : data
  const messages = Object.entries(details)
    .filter(([key]) => key !== 'code')
    .flatMap(([field, value]) => (Array.isArray(value) ? value : [value])
      .filter((item) => typeof item === 'string')
      .map((item) => (field === 'detail' ? item : `${field}: ${item}`)))
  if (messages.length) return messages.join(' ')
  if (error.response?.status === 403) return 'You do not have access to this section.'
  if (error.response?.status === 429) return 'Too many requests. Wait a moment and try again.'
  return 'Could not load this section. Please try again.'
}

function isConflict(error) {
  return (
    error.response?.status === 409 ||
    error.response?.data?.code === 'booking_conflict'
  )
}

function getRows(data) {
  return data.results ?? data
}

async function getAll(endpoint) {
  let response = await api.get(endpoint)
  const rows = []
  while (response) {
    const data = response.data
    rows.push(...getRows(data))
    response = data.next ? await api.get(data.next) : null
  }
  return rows
}

function countRows(response) {
  const data = response.data
  return data.count ?? getRows(data).length
}

function formatTimestamp(value) {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date unavailable'
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

function describeAuditAction(event) {
  const label = auditActionLabels[event.action]
  if (label) return label
  const words = String(event.action ?? '').replaceAll('.', ' ').replaceAll('_', ' ').trim()
  if (!words) return 'Institution update'
  return words.charAt(0).toUpperCase() + words.slice(1)
}

function Skeleton({ lines = 2 }) {
  return (
    <div aria-hidden="true" className="overview-skeleton">
      {Array.from({ length: lines }, (_, index) => (
        <span className="overview-skeleton-bar" key={index} />
      ))}
    </div>
  )
}

function WidgetError({ message, onRetry }) {
  return (
    <div className="overview-error" role="alert">
      <p>{message}</p>
      <button className="btn btn-outline-secondary btn-sm" onClick={onRetry} type="button">
        Retry
      </button>
    </div>
  )
}

function KpiCard({ hint, label, onClick, value, loading, error, onRetry }) {
  const content = (
    <>
      <span className="overview-kpi-label">{label}</span>
      {loading ? (
        <span aria-hidden="true" className="overview-kpi-skeleton" />
      ) : (
        <strong className="overview-kpi-value">{value ?? '—'}</strong>
      )}
      <span className="overview-kpi-hint">{hint}</span>
    </>
  )

  if (error) {
    return (
      <div className="overview-kpi">
        <span className="overview-kpi-label">{label}</span>
        <span className="overview-kpi-hint">{error}</span>
        <button className="btn btn-link btn-sm overview-kpi-retry" onClick={onRetry} type="button">
          Retry
        </button>
      </div>
    )
  }

  if (onClick) {
    return (
      <button className="overview-kpi is-action" onClick={onClick} type="button">
        {content}
        <span aria-hidden="true" className="overview-kpi-arrow">→</span>
      </button>
    )
  }

  return <div className="overview-kpi">{content}</div>
}

export default function InstitutionAdminOverview({
  firstName,
  institutionId,
  institutionName,
  onNavigate,
}) {
  const [overview, setOverview] = useState({ data: null, error: '', loading: true })
  const [queue, setQueue] = useState({ count: 0, error: '', loading: true, rows: [] })
  const [maintenance, setMaintenance] = useState({ count: 0, error: '', loading: true })
  const [campusState, setCampusState] = useState({ error: '', loading: true, rows: [] })
  const [activity, setActivity] = useState({ error: '', loading: true, rows: [] })
  const [audit, setAudit] = useState({ error: '', loading: true, rows: [] })
  const [revision, setRevision] = useState(0)
  const [statsRevision, setStatsRevision] = useState(0)
  const [busyId, setBusyId] = useState(null)
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  const [rejectTarget, setRejectTarget] = useState(null)
  const rejectDialogRef = useDialogA11y(closeReject, { active: Boolean(rejectTarget) })
  const [rejectReason, setRejectReason] = useState('')
  const [rejectError, setRejectError] = useState('')
  const [isRejecting, setIsRejecting] = useState(false)

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api.get('analytics/overview/')
      .then(({ data }) => {
        if (current) setOverview({ data, error: '', loading: false })
      })
      .catch((error) => {
        if (current) setOverview({ data: null, error: getErrorText(error), loading: false })
      })
    return () => { current = false }
  }, [institutionId, revision, statsRevision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api
      .get('bookings/', { params: { ordering: 'start_at', status: 'pending' } })
      .then(({ data }) => {
        if (!current) return
        const rows = getRows(data)
        setQueue({ count: data.count ?? rows.length, error: '', loading: false, rows })
      })
      .catch((error) => {
        if (current) setQueue({ count: 0, error: getErrorText(error), loading: false, rows: [] })
      })
    return () => { current = false }
  }, [institutionId, revision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    Promise.all([
      api.get('maintenance/', { params: { status: 'scheduled' } }),
      api.get('maintenance/', { params: { status: 'in_progress' } }),
    ])
      .then(([scheduled, inProgress]) => {
        if (!current) return
        setMaintenance({
          count: countRows(scheduled) + countRows(inProgress),
          error: '',
          loading: false,
        })
      })
      .catch((error) => {
        if (current) setMaintenance({ count: 0, error: getErrorText(error), loading: false })
      })
    return () => { current = false }
  }, [institutionId, revision, statsRevision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    getAll('campuses/')
      .then((rows) => {
        if (current) setCampusState({ error: '', loading: false, rows })
      })
      .catch((error) => {
        if (current) setCampusState({ error: getErrorText(error), loading: false, rows: [] })
      })
    return () => { current = false }
  }, [institutionId, revision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api.get('analytics/campuses/')
      .then(({ data }) => {
        if (current) setActivity({ error: '', loading: false, rows: getRows(data) })
      })
      .catch((error) => {
        if (current) setActivity({ error: getErrorText(error), loading: false, rows: [] })
      })
    return () => { current = false }
  }, [institutionId, revision, statsRevision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api.get('audit-events/', { params: { ordering: '-created_at' } })
      .then(({ data }) => {
        if (current) setAudit({ error: '', loading: false, rows: getRows(data) })
      })
      .catch((error) => {
        if (current) setAudit({ error: getErrorText(error), loading: false, rows: [] })
      })
    return () => { current = false }
  }, [institutionId, revision])

  function retry() {
    setOverview((state) => ({ ...state, error: '', loading: true }))
    setQueue((state) => ({ ...state, error: '', loading: true }))
    setMaintenance((state) => ({ ...state, error: '', loading: true }))
    setCampusState((state) => ({ ...state, error: '', loading: true }))
    setActivity((state) => ({ ...state, error: '', loading: true }))
    setAudit((state) => ({ ...state, error: '', loading: true }))
    setRevision((value) => value + 1)
  }

  function openReject(booking) {
    setRejectTarget(booking)
    setRejectReason('')
    setRejectError('')
    setActionError('')
    setNotice('')
  }

  function closeReject() {
    setRejectTarget(null)
    setRejectReason('')
    setRejectError('')
  }

  async function approve(booking) {
    if (busyId) return
    setBusyId(booking.id)
    setActionError('')
    setNotice('')
    try {
      await api.post(`bookings/${booking.id}/approve/`)
      setQueue((state) => ({
        ...state,
        count: Math.max(0, state.count - 1),
        rows: state.rows.filter((row) => row.id !== booking.id),
      }))
      setStatsRevision((value) => value + 1)
      setNotice(`${booking.resource_name} booked for ${booking.requester_name || booking.requester_email}.`)
    } catch (error) {
      if (isConflict(error)) {
        setActionError(
          'This slot is no longer available. Another booking or maintenance block now holds it. The queue has been refreshed.',
        )
        setRevision((value) => value + 1)
      } else {
        setActionError(getErrorText(error))
      }
    } finally {
      setBusyId(null)
    }
  }

  async function submitReject(event) {
    event.preventDefault()
    if (!rejectTarget || isRejecting) return
    if (!rejectReason.trim()) {
      setRejectError('Enter a reason before you reject this booking.')
      return
    }

    setIsRejecting(true)
    setRejectError('')
    setActionError('')
    setNotice('')
    try {
      await api.post(`bookings/${rejectTarget.id}/reject/`, { reason: rejectReason.trim() })
      setQueue((state) => ({
        ...state,
        count: Math.max(0, state.count - 1),
        rows: state.rows.filter((row) => row.id !== rejectTarget.id),
      }))
      setStatsRevision((value) => value + 1)
      setNotice(`${rejectTarget.resource_name} rejected.`)
      closeReject()
    } catch (error) {
      if (isConflict(error)) {
        setRejectError('This booking changed while you were reviewing it. The queue has been refreshed.')
        setRevision((value) => value + 1)
      } else {
        setRejectError(getErrorText(error))
      }
    } finally {
      setIsRejecting(false)
    }
  }

  const unconfiguredCampuses = campusState.rows.filter((campus) => !hasConfiguredTimezone(campus))
  const overviewData = overview.data
  const visibleQueue = queue.rows.slice(0, queueLimit)

  return (
    <section className="overview" aria-labelledby="overview-title">
      <header className="overview-hero">
        <div className="overview-hero-copy">
          <p className="overview-kicker">Institution command centre</p>
          <h1 id="overview-title">Welcome back, {firstName}</h1>
          <p className="overview-subtitle">
            {institutionName} · Bookings, resources and maintenance at a glance.
          </p>
        </div>
        <button className="overview-cta" onClick={() => onNavigate('resources')} type="button">
          View campus resources <span aria-hidden="true">→</span>
        </button>
      </header>

      {unconfiguredCampuses.length > 0 && (
        <div className="overview-warning" role="status">
          <div>
            <strong>Campus time zones need setup</strong>
            <p>
              {unconfiguredCampuses.map((campus) => campus.name).join(', ')}
              {unconfiguredCampuses.length === 1 ? ' has' : ' have'} no time zone. Campus-local
              booking and peak-period workflows need a configured IANA time zone.
            </p>
          </div>
          <button className="overview-warning-action" onClick={() => onNavigate('institution')} type="button">
            Set campus times
          </button>
        </div>
      )}

      <div className="overview-kpis" role="group" aria-label="Operational summary">
        <KpiCard
          error={queue.error}
          hint="Bookings awaiting review"
          label="Pending approvals"
          loading={queue.loading}
          onClick={() => onNavigate('bookings', { status: 'pending' })}
          onRetry={retry}
          value={queue.count}
        />
        <KpiCard
          error={overview.error}
          hint="Bookable spaces in scope"
          label="Active resources"
          loading={overview.loading}
          onRetry={retry}
          value={overviewData?.active_resources}
        />
        <KpiCard
          error={overview.error}
          hint={`${overviewData?.pending_demand ?? 0} pending requests in this window`}
          label="Booked hours"
          loading={overview.loading}
          onRetry={retry}
          value={overviewData?.booked_hours}
        />
        <KpiCard
          error={maintenance.error}
          hint="Scheduled or in progress"
          label="Active maintenance"
          loading={maintenance.loading}
          onClick={() => onNavigate('maintenance', { status: 'scheduled' })}
          onRetry={retry}
          value={maintenance.count}
        />
      </div>

      {actionError && (
        <div className="overview-alert is-error" role="alert">
          <p>{actionError}</p>
          <button className="overview-alert-dismiss" onClick={() => setActionError('')} type="button">
            Dismiss
          </button>
        </div>
      )}
      {notice && (
        <div className="overview-alert is-success" role="status">
          <p>{notice}</p>
          <button className="overview-alert-dismiss" onClick={() => setNotice('')} type="button">
            Dismiss
          </button>
        </div>
      )}

      <div className="overview-columns">
        <section className="overview-card overview-queue" aria-labelledby="overview-queue-title">
          <div className="overview-card-heading">
            <div>
              <h2 id="overview-queue-title">Pending booking approvals</h2>
              <p>Requests that need a decision from your team.</p>
            </div>
            <button
              className="text-button"
              onClick={() => onNavigate('bookings', { status: 'pending' })}
              type="button"
            >
              View all
            </button>
          </div>

          {queue.error ? (
            <WidgetError message={queue.error} onRetry={retry} />
          ) : queue.loading ? (
            <Skeleton lines={6} />
          ) : visibleQueue.length === 0 ? (
            <p className="overview-empty">
              No booking requests are waiting for review. New requests appear here.
            </p>
          ) : (
            <ul className="overview-approval-list">
              {visibleQueue.map((booking) => (
                <li className="overview-approval" key={booking.id}>
                  <div className="overview-approval-heading">
                    <strong>{booking.resource_name}</strong>
                    <span className="badge-status is-warning">Awaiting review</span>
                  </div>
                  <p className="overview-approval-meta">
                    {booking.building_name} · {booking.campus_name}
                  </p>
                  <p className="overview-approval-meta">
                    Requested by {booking.requester_name || booking.requester_email}
                  </p>
                  <p className="overview-approval-time">
                    {formatCampusDateTime(booking.start_at, booking.campus_timezone)}
                    {' → '}
                    {formatCampusDateTime(booking.end_at, booking.campus_timezone)}
                  </p>
                  <p className="overview-approval-purpose">{booking.purpose}</p>
                  <div className="overview-approval-actions">
                    <button
                      className="btn btn-sm overview-approve"
                      disabled={busyId === booking.id}
                      onClick={() => approve(booking)}
                      type="button"
                    >
                      {busyId === booking.id ? 'Approving…' : 'Approve'}
                    </button>
                    <button
                      className="btn btn-outline-secondary btn-sm"
                      disabled={busyId === booking.id}
                      onClick={() => openReject(booking)}
                      type="button"
                    >
                      Reject
                    </button>
                    <button
                      className="btn btn-link btn-sm"
                      onClick={() => onNavigate('bookings', { booking: booking.id, status: 'pending' })}
                      type="button"
                    >
                      Open
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="overview-side">
          <section className="overview-card" aria-labelledby="overview-campus-title">
            <div className="overview-card-heading">
              <div>
                <h2 id="overview-campus-title">Campus activity</h2>
                <p>Approved bookings and booked hours by campus.</p>
              </div>
            </div>
            {activity.error ? (
              <WidgetError message={activity.error} onRetry={retry} />
            ) : activity.loading ? (
              <Skeleton lines={3} />
            ) : activity.rows.length === 0 ? (
              <p className="overview-empty">No approved bookings in this reporting window yet.</p>
            ) : (
              <ul className="overview-campus-list">
                {activity.rows.map((campus) => (
                  <li key={campus.campus_id}>
                    <button
                      className="overview-campus-row"
                      onClick={() => onNavigate('resources', { campus_id: campus.campus_id })}
                      type="button"
                    >
                      <span className="overview-campus-name">{campus.campus_name}</span>
                      <span className="overview-campus-stat">
                        {campus.approved_bookings} approved
                        <span aria-hidden="true"> · </span>
                        {campus.booked_hours} h
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="overview-card" aria-labelledby="overview-audit-title">
            <div className="overview-card-heading">
              <div>
                <h2 id="overview-audit-title">Recent audit activity</h2>
                <p>Role, status and settings changes.</p>
              </div>
            </div>
            {audit.error ? (
              <WidgetError message={audit.error} onRetry={retry} />
            ) : audit.loading ? (
              <Skeleton lines={4} />
            ) : audit.rows.length === 0 ? (
              <p className="overview-empty">No audit events have been recorded yet.</p>
            ) : (
              <ul className="overview-audit-list">
                {audit.rows.slice(0, auditLimit).map((event) => (
                  <li key={event.id}>
                    <strong>{describeAuditAction(event)}</strong>
                    <span>
                      {event.actor_email || 'System'}
                      {' · '}
                      {formatTimestamp(event.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      {rejectTarget && (
        <div className="overview-modal-backdrop">
          <div
            aria-labelledby="overview-reject-title"
            aria-modal="true"
            className="overview-modal"
            ref={rejectDialogRef}
            role="dialog"
            tabIndex={-1}
          >
            <h2 id="overview-reject-title">Reject this booking?</h2>
            <p className="overview-modal-meta">
              {rejectTarget.resource_name} · {rejectTarget.requester_name || rejectTarget.requester_email}
            </p>
            <form className="overview-reject-form" onSubmit={submitReject}>
              <label htmlFor="overview-reject-reason">
                Reason for rejection
                <textarea
                  className="form-control"
                  id="overview-reject-reason"
                  onChange={(event) => setRejectReason(event.target.value)}
                  rows={3}
                  value={rejectReason}
                />
              </label>
              {rejectError && <p className="overview-reject-error" role="alert">{rejectError}</p>}
              <div className="overview-modal-actions">
                <button className="btn btn-outline-secondary" disabled={isRejecting} onClick={closeReject} type="button">
                  Cancel
                </button>
                <button className="btn overview-reject-submit" disabled={isRejecting} type="submit">
                  {isRejecting ? 'Rejecting…' : 'Reject booking'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  )
}
