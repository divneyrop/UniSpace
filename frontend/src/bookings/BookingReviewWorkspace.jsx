import { useEffect, useMemo, useState } from 'react'
import api from '../api/client.js'
import { formatCampusDateTime } from '../utils/campusTime.js'

const pageSize = 20

const statusLabels = {
  pending: 'Awaiting review',
  approved: 'Approved',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
  completed: 'Completed',
}

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (detail && typeof detail === 'object' && detail.detail) return detail.detail
  if (typeof detail === 'string') return detail
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const messages = Object.entries(data).flatMap(([field, value]) =>
      (Array.isArray(value) ? value : [value])
        .filter((item) => typeof item === 'string')
        .map((item) => field + ': ' + item),
    )
    if (messages.length) return messages.join(' ')
  }
  return error.response
    ? 'The booking request could not be completed. Please try again.'
    : 'Could not reach UniSpace. Check that the backend is running.'
}

async function getAll(endpoint) {
  let response = await api.get(endpoint)
  const rows = []
  while (response) {
    const data = response.data
    rows.push(...(data.results ?? data))
    response = data.next ? await api.get(data.next) : null
  }
  return rows
}

function formatEventType(eventType) {
  return String(eventType ?? '').replaceAll('_', ' ')
}

function BookingStatus({ status }) {
  return (
    <span className={'booking-status booking-status-' + status}>
      {statusLabels[status] ?? status}
    </span>
  )
}

export default function BookingReviewWorkspace({ initialParams = {}, institutionId, role }) {
  const canReview = role === 'institution_admin' || role === 'campus_manager'
  const [catalogRevision, setCatalogRevision] = useState(0)
  const [listRevision, setListRevision] = useState(0)
  const [campuses, setCampuses] = useState([])
  const [resources, setResources] = useState([])
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')
  const [bookings, setBookings] = useState([])
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [draftFilters, setDraftFilters] = useState({
    campus_id: initialParams.campus_id ?? '',
    resource_id: '',
    search: '',
    ordering: '-start_at',
  })
  const [filters, setFilters] = useState({
    campus_id: initialParams.campus_id ?? '',
    resource_id: '',
    search: '',
    ordering: '-start_at',
  })
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [selectedId, setSelectedId] = useState(initialParams.booking ?? null)
  const [selectedBooking, setSelectedBooking] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [detailRevision, setDetailRevision] = useState(0)
  const [rejectMode, setRejectMode] = useState(false)
  const [rejectReason, setRejectReason] = useState('')
  const [action, setAction] = useState('')
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')

  const visibleResources = useMemo(() => {
    if (!draftFilters.campus_id) return resources
    return resources.filter(
      (resource) => String(resource.building?.campus?.id ?? resource.building?.campus_id) === draftFilters.campus_id,
    )
  }, [draftFilters.campus_id, resources])

  useEffect(() => {
    if (!institutionId || !canReview) return undefined
    let current = true
    Promise.all([getAll('campuses/'), getAll('resources/')])
      .then(([campusRows, resourceRows]) => {
        if (!current) return
        setCampuses(campusRows)
        setResources(resourceRows)
        setCatalogError('')
        setCatalogLoading(false)
      })
      .catch((error) => {
        if (!current) return
        setCatalogError(getErrorMessage(error))
        setCatalogLoading(false)
      })
    return () => {
      current = false
    }
  }, [canReview, catalogRevision, institutionId])

  useEffect(() => {
    if (!institutionId || !canReview) return undefined
    let current = true
    const params = {
      page,
      status: 'pending',
      ordering: filters.ordering,
    }
    if (filters.campus_id) params.campus_id = filters.campus_id
    if (filters.resource_id) params.resource_id = filters.resource_id
    if (filters.search) params.search = filters.search

    api.get('bookings/', { params })
      .then(({ data }) => {
        if (!current) return
        const rows = data.results ?? data
        setBookings(rows)
        setCount(data.count ?? rows.length)
        setListError('')
        setListLoading(false)
      })
      .catch((error) => {
        if (!current) return
        setListError(getErrorMessage(error))
        setListLoading(false)
      })
    return () => {
      current = false
    }
  }, [canReview, filters, institutionId, listRevision, page])

  useEffect(() => {
    if (!institutionId || !canReview || !selectedId) return undefined
    let current = true
    api.get('bookings/' + selectedId + '/')
      .then(({ data }) => {
        if (!current) return
        setSelectedBooking(data)
        setDetailError('')
        setDetailLoading(false)
      })
      .catch((error) => {
        if (!current) return
        setDetailError(getErrorMessage(error))
        setDetailLoading(false)
      })
    return () => {
      current = false
    }
  }, [canReview, detailRevision, institutionId, selectedId])

  function updateDraftFilter(event) {
    const { name, value } = event.target
    setDraftFilters((current) => ({
      ...current,
      [name]: value,
      ...(name === 'campus_id' ? { resource_id: '' } : {}),
    }))
  }

  function applyFilters(event) {
    event.preventDefault()
    setSelectedId(null)
    setSelectedBooking(null)
    setRejectMode(false)
    setPage(1)
    setListLoading(true)
    setListError('')
    setFilters({ ...draftFilters })
  }

  function clearFilters() {
    const nextFilters = {
      campus_id: '',
      resource_id: '',
      search: '',
      ordering: '-start_at',
    }
    setDraftFilters(nextFilters)
    setFilters(nextFilters)
    setSelectedId(null)
    setSelectedBooking(null)
    setRejectMode(false)
    setPage(1)
    setListLoading(true)
    setListError('')
  }

  function selectBooking(booking) {
    setSelectedId(booking.id)
    setSelectedBooking(null)
    setDetailLoading(true)
    setDetailError('')
    setActionError('')
    setRejectMode(false)
    setRejectReason('')
  }

  async function reviewBooking(actionName, reason) {
    if (!selectedId || action) return
    setAction(actionName)
    setActionError('')
    setNotice('')
    try {
      const payload = actionName === 'reject' ? { reason: reason.trim() } : undefined
      const response = payload
        ? await api.post('bookings/' + selectedId + '/' + actionName + '/', payload)
        : await api.post('bookings/' + selectedId + '/' + actionName + '/')
      setSelectedBooking(response.data)
      setDetailError('')
      setRejectMode(false)
      setRejectReason('')
      setNotice(actionName === 'approve' ? 'Booking approved.' : 'Booking rejected.')
      setListLoading(true)
      setListError('')
      setPage(1)
      setListRevision((revision) => revision + 1)
      setDetailRevision((revision) => revision + 1)
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setAction('')
    }
  }

  function retry() {
    if (catalogError) {
      setCatalogLoading(true)
      setCatalogError('')
      setCatalogRevision((revision) => revision + 1)
    }
    if (listError) {
      setListLoading(true)
      setListError('')
      setListRevision((revision) => revision + 1)
    }
    if (detailError && selectedId) {
      setDetailLoading(true)
      setDetailError('')
      setDetailRevision((revision) => revision + 1)
    }
  }

  const totalPages = Math.max(1, Math.ceil(count / pageSize))

  if (!canReview) {
    return (
      <section className="booking-review" aria-labelledby="booking-review-title">
        <p className="eyebrow">Booking review</p>
        <h1 id="booking-review-title">Review access restricted</h1>
        <p className="alert alert-warning" role="alert">
          Only Institution Admins and Campus Managers can review bookings.
        </p>
      </section>
    )
  }

  if (!institutionId) {
    return (
      <section className="booking-review" aria-labelledby="booking-review-title">
        <p className="eyebrow">Booking review</p>
        <h1 id="booking-review-title">Select an institution</h1>
        <p className="notice">Choose an active institution to review its bookings.</p>
      </section>
    )
  }

  return (
    <section className="booking-review" aria-labelledby="booking-review-title">
      <p className="eyebrow">Bookings · Reviewer workspace</p>
      <h1 id="booking-review-title">Booking approvals</h1>
      <p className="content-intro">
        Review pending requests within your authorised institution and campus scope.
      </p>

      {notice && <p className="alert alert-success" role="status">{notice}</p>}
      {(catalogError || listError) && (
        <div className="alert alert-danger" role="alert">
          <p className="mb-2">{catalogError || listError}</p>
          <button className="btn btn-outline-danger btn-sm" onClick={retry} type="button">
            Try again
          </button>
        </div>
      )}

      <div className="booking-review-grid">
        <section className="booking-review-panel" aria-labelledby="review-queue-title">
          <div className="booking-review-panel-heading">
            <div>
              <p className="eyebrow mb-1">Pending requests</p>
              <h2 id="review-queue-title">Review queue</h2>
            </div>
            <span className="booking-queue-count" aria-label={count + ' pending bookings'}>
              {count} pending
            </span>
          </div>

          <form className="booking-review-filters" onSubmit={applyFilters}>
            <label>
              Search
              <input
                className="form-control"
                name="search"
                onChange={updateDraftFilter}
                placeholder="Requester, resource, campus, or purpose"
                value={draftFilters.search}
              />
            </label>
            <label>
              Campus
              <select
                className="form-select"
                name="campus_id"
                onChange={updateDraftFilter}
                value={draftFilters.campus_id}
              >
                <option value="">All authorised campuses</option>
                {campuses.map((campus) => (
                  <option key={campus.id} value={campus.id}>{campus.name}</option>
                ))}
              </select>
            </label>
            <label>
              Resource
              <select
                className="form-select"
                name="resource_id"
                onChange={updateDraftFilter}
                value={draftFilters.resource_id}
              >
                <option value="">All resources</option>
                {visibleResources.map((resource) => (
                  <option key={resource.id} value={resource.id}>{resource.name}</option>
                ))}
              </select>
            </label>
            <label>
              Sort by
              <select
                className="form-select"
                name="ordering"
                onChange={updateDraftFilter}
                value={draftFilters.ordering}
              >
                <option value="-start_at">Newest start first</option>
                <option value="start_at">Soonest start first</option>
                <option value="-created_at">Recently requested</option>
                <option value="created_at">Oldest request first</option>
              </select>
            </label>
            <div className="booking-review-filter-actions">
              <button className="btn btn-primary btn-sm" disabled={listLoading} type="submit">
                Apply filters
              </button>
              <button className="btn btn-link btn-sm" onClick={clearFilters} type="button">
                Clear
              </button>
            </div>
          </form>

          {catalogLoading && <p className="loading-message" role="status">Loading reviewer filters…</p>}
          {listLoading && <p className="loading-message" role="status">Loading pending bookings…</p>}
          {!listLoading && !listError && bookings.length === 0 && (
            <p className="notice booking-review-empty">No pending bookings match these filters.</p>
          )}

          {!listLoading && bookings.length > 0 && (
            <>
              <ul className="booking-review-list" aria-label="Pending bookings">
                {bookings.map((booking) => (
                  <li key={booking.id}>
                    <button
                      aria-current={selectedId === booking.id ? 'true' : undefined}
                      className={'booking-review-row' + (selectedId === booking.id ? ' is-selected' : '')}
                      onClick={() => selectBooking(booking)}
                      type="button"
                    >
                      <span className="booking-review-row-title">
                        {booking.resource_name || 'Resource booking'}
                      </span>
                      <BookingStatus status={booking.status} />
                      <span className="booking-review-row-requester">
                        {booking.requester_name || booking.requester_email || 'Requester'}
                      </span>
                      <span className="booking-review-row-context">
                        {booking.campus_name} · {booking.building_name}
                      </span>
                      <span className="booking-review-row-time">
                        {formatCampusDateTime(booking.start_at, booking.campus_timezone)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              {count > pageSize && (
                <nav className="booking-review-pagination" aria-label="Booking queue pages">
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page <= 1 || listLoading}
                    onClick={() => {
                      setSelectedId(null)
                      setSelectedBooking(null)
                      setListLoading(true)
                      setListError('')
                      setPage((current) => current - 1)
                    }}
                    type="button"
                  >
                    Previous
                  </button>
                  <span>Page {page} of {totalPages}</span>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page >= totalPages || listLoading}
                    onClick={() => {
                      setSelectedId(null)
                      setSelectedBooking(null)
                      setListLoading(true)
                      setListError('')
                      setPage((current) => current + 1)
                    }}
                    type="button"
                  >
                    Next
                  </button>
                </nav>
              )}
            </>
          )}
        </section>

        <section className="booking-review-panel booking-review-detail-panel" aria-labelledby="booking-review-detail-title">
          {!selectedId && (
            <div className="booking-review-detail-empty">
              <p className="eyebrow mb-1">Request details</p>
              <h2 id="booking-review-detail-title">Select a booking</h2>
              <p className="content-intro">Choose a pending request to review its details and history.</p>
            </div>
          )}
          {selectedId && detailLoading && (
            <p className="loading-message" role="status">Loading booking details…</p>
          )}
          {selectedId && detailError && (
            <div className="alert alert-danger" role="alert">
              <p className="mb-2">{detailError}</p>
              <button className="btn btn-outline-danger btn-sm" onClick={retry} type="button">
                Try again
              </button>
            </div>
          )}
          {selectedBooking && (
            <BookingReviewDetail
              booking={selectedBooking}
              action={action}
              actionError={actionError}
              onApprove={() => reviewBooking('approve')}
              onBeginReject={() => {
                setActionError('')
                setRejectMode(true)
                setRejectReason('')
              }}
              onReject={(event) => {
                event.preventDefault()
                if (rejectReason.trim()) reviewBooking('reject', rejectReason)
              }}
              rejectMode={rejectMode}
              rejectReason={rejectReason}
              setRejectReason={setRejectReason}
            />
          )}
        </section>
      </div>
    </section>
  )
}

function BookingReviewDetail({
  booking,
  action,
  actionError,
  onApprove,
  onBeginReject,
  onReject,
  rejectMode,
  rejectReason,
  setRejectReason,
}) {
  const canAct = booking.status === 'pending' && !action
  return (
    <div className="booking-review-detail" aria-labelledby="booking-review-detail-title">
      <div className="booking-review-panel-heading">
        <div>
          <p className="eyebrow mb-1">Request details</p>
          <h2 id="booking-review-detail-title">{booking.resource_name || 'Resource booking'}</h2>
        </div>
        <BookingStatus status={booking.status} />
      </div>

      <dl className="booking-review-facts">
        <div><dt>Requester</dt><dd>{booking.requester_name || booking.requester_email || 'Unknown requester'}</dd></div>
        <div><dt>Email</dt><dd>{booking.requester_email || 'Not provided'}</dd></div>
        <div><dt>Campus</dt><dd>{booking.campus_name || 'Unknown campus'}</dd></div>
        <div><dt>Building</dt><dd>{booking.building_name || 'Unknown building'}</dd></div>
        <div><dt>Resource</dt><dd>{booking.resource_name || 'Unknown resource'}</dd></div>
        <div>
          <dt>Requested interval</dt>
          <dd>
            <span>{formatCampusDateTime(booking.start_at, booking.campus_timezone)}</span>
            <span className="booking-review-interval-end">
              to {formatCampusDateTime(booking.end_at, booking.campus_timezone)}
            </span>
          </dd>
        </div>
        <div><dt>Purpose</dt><dd>{booking.purpose}</dd></div>
      </dl>

      {actionError && <p className="alert alert-danger" role="alert">{actionError}</p>}
      {booking.status === 'pending' && !rejectMode && (
        <div className="booking-review-actions">
          <button className="btn btn-primary" disabled={!canAct} onClick={onApprove} type="button">
            {action === 'approve' ? 'Approving…' : 'Approve booking'}
          </button>
          <button className="btn btn-outline-danger" disabled={!canAct} onClick={onBeginReject} type="button">
            Reject booking
          </button>
        </div>
      )}
      {rejectMode && booking.status === 'pending' && (
        <form className="booking-review-reject-form" onSubmit={onReject}>
          <label htmlFor="booking-rejection-reason">Reason for rejection</label>
          <textarea
            className="form-control"
            id="booking-rejection-reason"
            onChange={(event) => setRejectReason(event.target.value)}
            required
            rows="3"
            value={rejectReason}
          />
          <p className="form-text">The requester will see this reason.</p>
          <div className="booking-review-actions">
            <button
              className="btn btn-outline-secondary"
              disabled={Boolean(action)}
              onClick={() => setRejectReason('')}
              type="button"
            >
              Clear reason
            </button>
            <button className="btn btn-danger" disabled={!rejectReason.trim() || Boolean(action)} type="submit">
              {action === 'reject' ? 'Rejecting…' : 'Confirm rejection'}
            </button>
          </div>
        </form>
      )}

      <section className="booking-review-history" aria-labelledby="booking-history-title">
        <div className="booking-review-panel-heading">
          <div>
            <p className="eyebrow mb-1">Immutable record</p>
            <h3 id="booking-history-title">Booking history</h3>
          </div>
        </div>
        {booking.events?.length ? (
          <ol className="booking-review-events">
            {booking.events.map((event) => (
              <li key={event.id}>
                <strong>{formatEventType(event.event_type)}</strong>
                <span>{event.actor_name || event.actor_email || 'System'}</span>
                <time dateTime={event.occurred_at}>
                  {formatCampusDateTime(event.occurred_at, booking.campus_timezone)}
                </time>
                {event.reason && <p>{event.reason}</p>}
                {event.changes && Object.entries(event.changes).length > 0 && (
                  <ul className="booking-review-changes">
                    {Object.entries(event.changes).map(([field, change]) => (
                      <li key={field}><strong>{field.replaceAll('_', ' ')}:</strong> {String(change)}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        ) : (
          <p className="booking-review-history-empty">No history events are available.</p>
        )}
        {booking.amendments?.length > 0 && (
          <div className="booking-review-amendments">
            <h4>Amendments</h4>
            <ul>
              {booking.amendments.map((amendment) => (
                <li key={amendment.id}>
                  <strong>{amendment.status}</strong> · {amendment.proposed_resource_name}
                  {amendment.review_note && <p>{amendment.review_note}</p>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </div>
  )
}
