import { useEffect, useRef, useState } from 'react'
import api from '../api/client.js'

const pageSize = 20

const typeLabels = {
  booking_submitted: 'Booking submitted',
  booking_approved: 'Booking approved',
  booking_rejected: 'Booking rejected',
  booking_cancelled: 'Booking cancelled',
  amendment_requested: 'Amendment requested',
  amendment_approved: 'Amendment approved',
  amendment_rejected: 'Amendment rejected',
}

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && detail.detail) return detail.detail
  if (!error.response) return 'Could not reach UniSpace. Check that the backend is running.'
  return 'Could not load notifications. Please try again.'
}

function formatCreatedAt(value) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date unavailable'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

export default function NotificationCenter({
  initialParams = {},
  onOpenBookings,
  onRouteChange,
  onUnreadCountChange,
}) {
  const [notifications, setNotifications] = useState([])
  const [count, setCount] = useState(0)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(() => Number(initialParams.page) || 1)
  const [readFilter, setReadFilter] = useState(() => (
    initialParams.is_read === 'true'
      ? 'read'
      : initialParams.is_read === 'false'
        ? 'unread'
        : 'all'
  ))
  const [typeFilter, setTypeFilter] = useState(() => initialParams.type ?? '')
  const unreadCallbackRef = useRef(onUnreadCountChange)
  const routeSyncRef = useRef(onRouteChange)
  useEffect(() => {
    routeSyncRef.current = onRouteChange
  }, [onRouteChange])
  useEffect(() => {
    const params = {}
    if (page > 1) params.page = page
    if (readFilter === 'read') params.is_read = 'true'
    if (readFilter === 'unread') params.is_read = 'false'
    if (typeFilter) params.type = typeFilter
    routeSyncRef.current?.(params)
  }, [page, readFilter, typeFilter])
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [isMarkingAll, setIsMarkingAll] = useState(false)

  useEffect(() => {
    unreadCallbackRef.current = onUnreadCountChange
  }, [onUnreadCountChange])

  useEffect(() => {
    let current = true
    const params = { page }
    if (readFilter !== 'all') params.is_read = readFilter === 'read' ? 'true' : 'false'
    if (typeFilter) params.type = typeFilter

    Promise.all([
      api.get('notifications/', { params, skipInstitutionContext: true }),
      api.get('notifications/unread-count/', { skipInstitutionContext: true }),
    ]).then(([listResponse, countResponse]) => {
      if (!current) return
      const data = listResponse.data
      const rows = data.results ?? data
      setNotifications(rows)
      setTotal(data.count ?? rows.length)
      setCount(countResponse.data.unread_count)
      unreadCallbackRef.current?.(countResponse.data.unread_count ?? 0)
      setError('')
      setLoading(false)
    }).catch((requestError) => {
      if (!current) return
      setError(getErrorMessage(requestError))
      setLoading(false)
    })

    return () => { current = false }
  }, [page, readFilter, revision, typeFilter])

  async function markRead(notification) {
    if (notification.is_read) return true
    if (busyId || isMarkingAll) return false
    setBusyId(notification.id)
    setActionError('')
    setNotice('')
    try {
      await api.post(
        'notifications/' + notification.id + '/read/',
        undefined,
        { skipInstitutionContext: true },
      )
      setNotice('Notification marked as read.')
      setLoading(true)
      setRevision((value) => value + 1)
      return true
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
      return false
    } finally {
      setBusyId(null)
    }
  }

  async function markAllRead() {
    if (isMarkingAll || busyId || count === 0) return
    setIsMarkingAll(true)
    setActionError('')
    setNotice('')
    try {
      const { data } = await api.post(
        'notifications/read-all/',
        undefined,
        { skipInstitutionContext: true },
      )
      setNotice(data.updated === 1
        ? '1 notification marked as read.'
        : `${data.updated} notifications marked as read.`)
      setPage(1)
      setLoading(true)
      setRevision((value) => value + 1)
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
    } finally {
      setIsMarkingAll(false)
    }
  }

  async function openBooking(notification) {
    if (notification.target_type !== 'booking' || !notification.target_id) return
    if (!await markRead(notification)) return
    onOpenBookings?.(notification.target_id)
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  return (
    <section className="notification-center" aria-labelledby="notification-center-title">
      <p className="eyebrow">Your account · Activity</p>
      <div className="notification-center-heading">
        <div>
          <h1 id="notification-center-title">Notifications</h1>
          <p className="content-intro">Booking updates for your account.</p>
        </div>
        <span className="notification-unread-count" aria-label={`${count} unread notifications`}>
          {count} unread
        </span>
      </div>

      {notice && <p className="alert alert-success" role="status">{notice}</p>}
      {(error || actionError) && (
        <div className="alert alert-danger" role="alert">
          <p className="mb-2">{error || actionError}</p>
          <button
            className="btn btn-outline-danger btn-sm"
            disabled={loading}
            onClick={() => {
              setError('')
              setActionError('')
              setLoading(true)
              setRevision((value) => value + 1)
            }}
            type="button"
          >
            Try again
          </button>
        </div>
      )}

      <div className="notification-toolbar">
        <label className="notification-filter">
          <span>Show</span>
          <select
            className="form-select"
            onChange={(event) => {
              setReadFilter(event.target.value)
              setPage(1)
              setLoading(true)
            }}
            value={readFilter}
          >
            <option value="all">All notifications</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
          </select>
        </label>
        <label className="notification-filter">
          <span>Type</span>
          <select
            className="form-select"
            onChange={(event) => {
              setTypeFilter(event.target.value)
              setPage(1)
              setLoading(true)
            }}
            value={typeFilter}
          >
            <option value="">All types</option>
            {Object.entries(typeLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        <button
          className="btn btn-outline-secondary"
          disabled={count === 0 || isMarkingAll || Boolean(busyId)}
          onClick={markAllRead}
          type="button"
        >
          {isMarkingAll ? 'Marking all read…' : 'Mark all as read'}
        </button>
      </div>

      {loading && <p className="loading-message" role="status">Loading notifications…</p>}
      {!loading && !error && notifications.length === 0 && (
        <p className="notice notification-empty">
          {readFilter === 'unread'
            ? 'You have no unread notifications.'
            : readFilter === 'read'
              ? 'You have no read notifications.'
              : 'You have no notifications yet.'}
        </p>
      )}

      {!loading && notifications.length > 0 && (
        <>
          <ul className="notification-list" aria-label="Your notifications">
            {notifications.map((notification) => (
              <li className={'notification-item' + (notification.is_read ? ' is-read' : ' is-unread')} key={notification.id}>
                <div className="notification-item-heading">
                  <span className="notification-type">{typeLabels[notification.type] ?? 'Booking update'}</span>
                  {!notification.is_read && <span className="notification-unread-mark">Unread</span>}
                </div>
                <p className="notification-message">{notification.message}</p>
                <time className="notification-time" dateTime={notification.created_at}>
                  {formatCreatedAt(notification.created_at)}
                </time>
                <div className="notification-actions">
                  {!notification.is_read && (
                    <button
                      className="btn btn-outline-secondary btn-sm"
                      disabled={Boolean(busyId) || isMarkingAll}
                      onClick={() => markRead(notification)}
                      type="button"
                    >
                      {busyId === notification.id ? 'Marking read…' : 'Mark as read'}
                    </button>
                  )}
                  {notification.target_type === 'booking' && notification.target_id && (
                    <button
                      className="btn btn-link btn-sm"
                      disabled={Boolean(busyId) || isMarkingAll}
                      onClick={() => openBooking(notification)}
                      type="button"
                    >
                      Open booking workspace
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {totalPages > 1 && (
            <nav className="notification-pagination" aria-label="Notification pages">
              <button
                className="btn btn-outline-secondary btn-sm"
                disabled={page <= 1 || loading}
                onClick={() => { setPage((value) => value - 1); setLoading(true) }}
                type="button"
              >Previous</button>
              <span>Page {page} of {totalPages}</span>
              <button
                className="btn btn-outline-secondary btn-sm"
                disabled={page >= totalPages || loading}
                onClick={() => { setPage((value) => value + 1); setLoading(true) }}
                type="button"
              >Next</button>
            </nav>
          )}
        </>
      )}
    </section>
  )
}
