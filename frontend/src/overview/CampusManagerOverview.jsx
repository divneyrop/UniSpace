import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { formatCampusDateTime, hasConfiguredTimezone } from '../utils/campusTime.js'
import { KpiCard, Skeleton, WidgetError } from './overviewParts.jsx'
import { countRows, getErrorText, getRows } from './overviewUtils.js'

const queueLimit = 5

function campusScopeLabel(campusNames) {
  if (campusNames.length === 0) return 'No campus assigned yet'
  if (campusNames.length === 1) return campusNames[0]
  if (campusNames.length === 2) return `${campusNames[0]} and ${campusNames[1]}`
  return `${campusNames[0]}, ${campusNames[1]} and ${campusNames.length - 2} more`
}

/**
 * Campus managers see only their assigned campuses. Every request below is
 * filtered by the backend to that scope; the campus list is only used for
 * labels and for the time-zone warning.
 */
export default function CampusManagerOverview({
  campusAssignments = [],
  firstName,
  institutionId,
  institutionName,
  onNavigate,
}) {
  const [overview, setOverview] = useState({ data: null, error: '', loading: true })
  const [queue, setQueue] = useState({ count: 0, error: '', loading: true, rows: [] })
  const [maintenance, setMaintenance] = useState({ count: 0, error: '', loading: true })
  const [campuses, setCampuses] = useState({ error: '', loading: true, rows: [] })
  const [activity, setActivity] = useState({ error: '', loading: true, rows: [] })
  const [revision, setRevision] = useState(0)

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
  }, [institutionId, revision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api.get('bookings/', { params: { ordering: 'start_at', status: 'pending' } })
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
        if (current) {
          setMaintenance({
            count: countRows(scheduled) + countRows(inProgress),
            error: '',
            loading: false,
          })
        }
      })
      .catch((error) => {
        if (current) setMaintenance({ count: 0, error: getErrorText(error), loading: false })
      })
    return () => { current = false }
  }, [institutionId, revision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    let response = null
    const rows = []
    async function load() {
      response = await api.get('campuses/')
      while (response) {
        const data = response.data
        rows.push(...getRows(data))
        response = data.next ? await api.get(data.next) : null
      }
      if (current) setCampuses({ error: '', loading: false, rows })
    }
    load().catch((error) => {
      if (current) setCampuses({ error: getErrorText(error), loading: false, rows: [] })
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
  }, [institutionId, revision])

  function retry() {
    setOverview((state) => ({ ...state, error: '', loading: true }))
    setQueue((state) => ({ ...state, error: '', loading: true }))
    setMaintenance((state) => ({ ...state, error: '', loading: true }))
    setCampuses((state) => ({ ...state, error: '', loading: true }))
    setActivity((state) => ({ ...state, error: '', loading: true }))
    setRevision((value) => value + 1)
  }

  const campusNames = campusAssignments.length
    ? campusAssignments.map((campus) => campus.name)
    : campuses.rows.map((campus) => campus.name)
  const unconfigured = campuses.rows.filter((campus) => !hasConfiguredTimezone(campus))
  const overviewData = overview.data
  const visibleQueue = queue.rows.slice(0, queueLimit)

  return (
    <section className="overview" aria-labelledby="overview-title">
      <header className="overview-hero">
        <div className="overview-hero-copy">
          <p className="overview-kicker">Campus command centre</p>
          <h1 id="overview-title">Welcome back, {firstName}</h1>
          <p className="overview-subtitle">
            {institutionName} · {campusScopeLabel(campusNames)}. Only your assigned campuses
            appear here.
          </p>
        </div>
        <button className="overview-cta" onClick={() => onNavigate('bookings')} type="button">
          Review approvals <span aria-hidden="true">→</span>
        </button>
      </header>

      {unconfigured.length > 0 && (
        <div className="overview-warning" role="status">
          <div>
            <strong>Campus time zones need setup</strong>
            <p>
              {unconfigured.map((campus) => campus.name).join(', ')}
              {unconfigured.length === 1 ? ' has' : ' have'} no time zone. Booking times and
              peak periods need a configured IANA time zone. Ask an Institution Admin to set it.
            </p>
          </div>
        </div>
      )}

      <div className="overview-kpis" role="group" aria-label="Campus summary">
        <KpiCard
          error={queue.error}
          hint="Bookings awaiting your review"
          label="Pending approvals"
          loading={queue.loading}
          onClick={() => onNavigate('bookings', { status: 'pending' })}
          onRetry={retry}
          value={queue.count}
        />
        <KpiCard
          error={overview.error}
          hint="Bookable spaces in your campuses"
          label="Active resources"
          loading={overview.loading}
          onClick={() => onNavigate('resources')}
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
          onClick={() => onNavigate('maintenance')}
          onRetry={retry}
          value={maintenance.count}
        />
      </div>

      <div className="overview-columns">
        <section className="overview-card overview-queue" aria-labelledby="overview-queue-title">
          <div className="overview-card-heading">
            <div>
              <h2 id="overview-queue-title">Pending booking approvals</h2>
              <p>Campus requests that need a decision.</p>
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
                  <div className="overview-approval-actions">
                    <button
                      className="btn btn-outline-secondary btn-sm"
                      onClick={() => onNavigate('bookings', { status: 'pending', booking: booking.id })}
                      type="button"
                    >
                      Open in approvals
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
                <p>Approved bookings and booked hours in this window.</p>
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

          <section className="overview-card" aria-labelledby="overview-scope-title">
            <div className="overview-card-heading">
              <div>
                <h2 id="overview-scope-title">Your campus scope</h2>
                <p>Assigned by an Institution Admin.</p>
              </div>
            </div>
            {campuses.loading ? (
              <Skeleton lines={2} />
            ) : campuses.error ? (
              <WidgetError message={campuses.error} onRetry={retry} />
            ) : campuses.rows.length === 0 ? (
              <p className="overview-empty">
                No campus is assigned to you yet. Ask an Institution Admin to assign one.
              </p>
            ) : (
              <ul className="overview-campus-list">
                {campuses.rows.map((campus) => (
                  <li key={campus.id}>
                    {campus.name}
                    <span className="overview-campus-stat">
                      {hasConfiguredTimezone(campus) ? campus.timezone : 'Time zone not set'}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </section>
  )
}
