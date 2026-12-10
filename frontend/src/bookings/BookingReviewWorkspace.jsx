import { useEffect, useMemo, useState } from 'react'
import api from '../api/client.js'
import { canManageCampusResources, isCampusManager } from '../auth/roles.js'
import AccessNotice from '../shell/AccessNotice.jsx'
import { formatCampusDateTime, hasConfiguredTimezone } from '../utils/campusTime.js'
import { parseReviewError } from './reviewErrors.js'

const pageSize = 20

const statusLabels = {
  pending: 'Awaiting review',
  approved: 'Approved',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
  completed: 'Completed',
}

const eventLabels = {
  booking_requested: 'Requested',
  booking_approved: 'Approved',
  booking_rejected: 'Rejected',
  booking_cancelled: 'Cancelled',
  booking_completed: 'Completed',
  booking_edited: 'Edited while pending',
  amendment_requested: 'Amendment requested',
  amendment_approved: 'Amendment approved',
  amendment_rejected: 'Amendment rejected',
}

const sortOptions = [
  { value: '-start_at', label: 'Newest start first' },
  { value: 'start_at', label: 'Soonest start first' },
  { value: '-created_at', label: 'Recently requested' },
  { value: 'created_at', label: 'Oldest request first' },
]

const emptyFilters = { campus_id: '', ordering: '-start_at', resource_id: '', search: '' }

function eventLabel(eventType) {
  return eventLabels[eventType] ?? String(eventType ?? '').replaceAll('_', ' ')
}

function formatDuration(startIso, endIso) {
  const minutes = Math.round((new Date(endIso) - new Date(startIso)) / 60000)
  if (!Number.isFinite(minutes) || minutes <= 0) return 'Unknown'
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (!hours) return `${rest} min`
  return rest ? `${hours} h ${rest} min` : `${hours} h`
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

function BookingStatus({ status }) {
  return (
    <span className={'booking-status booking-status-' + status}>
      {statusLabels[status] ?? status}
    </span>
  )
}

function ScopeBanner({ campusAssignments, campuses, institutionName, role }) {
  const assignedNames = campusAssignments.map((campus) => campus.name).filter(Boolean)
  const fallbackNames = campuses.map((campus) => campus.name).filter(Boolean)
  const names = assignedNames.length ? assignedNames : fallbackNames
  const scope = isCampusManager(role)
    ? names.length
      ? `Assigned campuses: ${names.join(', ')}`
      : 'No campus assigned to you yet'
    : `All campuses in ${institutionName || 'this institution'}`

  return (
    <div className="booking-review-scope">
      <p className="booking-review-scope-chip">
        {isCampusManager(role) ? 'Campus manager scope' : 'Institution-wide scope'} · {scope}
      </p>
      <p className="booking-review-scope-note">
        Only approved bookings block availability. A pending request does not reserve
        the space until you approve it.
      </p>
    </div>
  )
}

export default function BookingReviewWorkspace({
  campusAssignments = [],
  currentUserEmail = '',
  initialParams = {},
  institutionId,
  institutionName = '',
  role,
}) {
  const canReview = canManageCampusResources(role)
  const [campuses, setCampuses] = useState([])
  const [resources, setResources] = useState([])
  const [catalogRevision, setCatalogRevision] = useState(0)
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')

  const initialFilters = useMemo(() => ({
    ...emptyFilters,
    campus_id: initialParams.campus_id ?? '',
  }), [initialParams.campus_id])
  const [draftFilters, setDraftFilters] = useState(initialFilters)
  const [filters, setFilters] = useState(initialFilters)

  const [bookings, setBookings] = useState([])
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [listRevision, setListRevision] = useState(0)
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

  const [amendmentMode, setAmendmentMode] = useState('')
  const [amendmentReason, setAmendmentReason] = useState('')
  const [amendmentError, setAmendmentError] = useState('')
  const [amendmentBusy, setAmendmentBusy] = useState(false)

  const visibleResources = useMemo(() => {
    if (!draftFilters.campus_id) return resources
    return resources.filter(
      (resource) =>
        String(resource.building?.campus?.id ?? resource.building?.campus_id) ===
        draftFilters.campus_id,
    )
  }, [draftFilters.campus_id, resources])

  const filtersActive = Boolean(filters.search || filters.campus_id || filters.resource_id)
  const isOwnRequest = Boolean(
    currentUserEmail && selectedBooking && selectedBooking.requester_email === currentUserEmail,
  )
  const pendingAmendment = selectedBooking?.amendments?.find(
    (amendment) => amendment.status === 'pending',
  )
  const timezoneConfigured = hasConfiguredTimezone({
    timezone: selectedBooking?.campus_timezone,
  })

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
        setCatalogError(parseReviewError(error, 'Could not load campus and resource filters.').message)
        setCatalogLoading(false)
      })
    return () => {
      current = false
    }
  }, [canReview, catalogRevision, institutionId])

  useEffect(() => {
    if (!institutionId || !canReview) return undefined
    let current = true
    const params = { ordering: filters.ordering, page, status: 'pending' }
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
        setListError(parseReviewError(error, 'Could not load pending requests.').message)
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
        const parsed = parseReviewError(error, 'Could not load this request.')
        setDetailError(parsed.message)
        setDetailLoading(false)
        if (parsed.refresh) {
          setSelectedId(null)
          setSelectedBooking(null)
        }
      })
    return () => {
      current = false
    }
  }, [canReview, detailRevision, institutionId, selectedId])

  function reloadQueue() {
    setListLoading(true)
    setListError('')
    setPage(1)
    setListRevision((revision) => revision + 1)
  }

  function updateDraftFilter(event) {
    const { name, value } = event.target
    setDraftFilters((current) => ({
      ...current,
      [name]: value,
      ...(name === 'campus_id' ? { resource_id: '' } : {}),
    }))
  }

  function resetSelection() {
    setSelectedId(null)
    setSelectedBooking(null)
    setDetailError('')
    setActionError('')
    setRejectMode(false)
    setRejectReason('')
    setAmendmentMode('')
    setAmendmentReason('')
    setAmendmentError('')
  }

  function applyFilters(event) {
    event.preventDefault()
    resetSelection()
    setPage(1)
    setListLoading(true)
    setListError('')
    setFilters({ ...draftFilters })
  }

  function clearFilters() {
    setDraftFilters(emptyFilters)
    setFilters(emptyFilters)
    resetSelection()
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
    setNotice('')
    setRejectMode(false)
    setRejectReason('')
    setAmendmentMode('')
    setAmendmentReason('')
    setAmendmentError('')
  }

  function handleActionError(error, fallback) {
    const parsed = parseReviewError(error, fallback)
    setActionError(parsed.message)
    if (parsed.refresh) {
      reloadQueue()
      setDetailRevision((revision) => revision + 1)
    }
  }

  async function reviewBooking(actionName, reason) {
    if (!selectedId || action) return
    if (isOwnRequest) {
      setActionError('You cannot approve or reject your own request. Another reviewer must decide.')
      return
    }
    setAction(actionName)
    setActionError('')
    setNotice('')
    try {
      const response = actionName === 'reject'
        ? await api.post('bookings/' + selectedId + '/reject/', { reason: reason.trim() })
        : await api.post('bookings/' + selectedId + '/approve/')
      setSelectedBooking(response.data)
      setDetailError('')
      setRejectMode(false)
      setRejectReason('')
      setNotice(actionName === 'approve' ? 'Request approved. The slot is now reserved.' : 'Request rejected. The requester will see your reason.')
      setListLoading(true)
      setListError('')
      setPage(1)
      setListRevision((revision) => revision + 1)
      setDetailRevision((revision) => revision + 1)
    } catch (error) {
      handleActionError(
        error,
        actionName === 'approve' ? 'Could not approve this request.' : 'Could not reject this request.',
      )
    } finally {
      setAction('')
    }
  }

  async function reviewAmendment(actionName) {
    if (!selectedId || !pendingAmendment || amendmentBusy) return
    if (isOwnRequest) {
      setAmendmentError('You cannot approve or reject your own amendment. Another reviewer must decide.')
      return
    }
    const reason = amendmentReason.trim()
    if (actionName === 'reject' && !reason) {
      setAmendmentError('Enter a reason before rejecting the amendment.')
      return
    }
    setAmendmentBusy(true)
    setAmendmentError('')
    setNotice('')
    const endpoint =
      'bookings/' + selectedId + '/amendments/' + pendingAmendment.id + '/' + actionName + '/'
    try {
      const response = actionName === 'reject'
        ? await api.post(endpoint, { reason })
        : await api.post(endpoint)
      setSelectedBooking((current) => ({
        ...(current ?? {}),
        ...(actionName === 'approve'
          ? {
              resource_name: response.data.proposed_resource_name,
              building_name: response.data.proposed_building_name,
              campus_name: response.data.proposed_campus_name,
              campus_timezone: response.data.proposed_campus_timezone,
              start_at: response.data.proposed_start_at,
              end_at: response.data.proposed_end_at,
              purpose: response.data.proposed_purpose,
            }
          : {}),
      }))
      setAmendmentMode('')
      setAmendmentReason('')
      setNotice(actionName === 'approve' ? 'Amendment approved. The booking now uses the new details.' : 'Amendment rejected. The original booking is unchanged.')
      setListLoading(true)
      setListError('')
      setListRevision((revision) => revision + 1)
      setDetailRevision((revision) => revision + 1)
    } catch (error) {
      const parsed = parseReviewError(error, 'Could not review this amendment.')
      setAmendmentError(parsed.message)
      if (parsed.refresh) {
        setDetailRevision((revision) => revision + 1)
        reloadQueue()
      }
    } finally {
      setAmendmentBusy(false)
    }
  }

  function retry() {
    if (catalogError) {
      setCatalogLoading(true)
      setCatalogError('')
      setCatalogRevision((revision) => revision + 1)
    }
    if (listError) reloadQueue()
    if (detailError && selectedId) {
      setDetailLoading(true)
      setDetailError('')
      setDetailRevision((revision) => revision + 1)
    }
  }

  const totalPages = Math.max(1, Math.ceil(count / pageSize))

  if (!canReview) {
    return (
      <AccessNotice
        eyebrow="Booking review"
        message="Only Institution Admins and Campus Managers can review bookings."
        title="Review access restricted"
      />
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
        Review pending requests inside your campus scope. Times use each campus's own
        time zone, never this browser's.
      </p>

      <ScopeBanner
        campusAssignments={campusAssignments}
        campuses={campuses}
        institutionName={institutionName}
        role={role}
      />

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
                disabled={catalogLoading}
                name="campus_id"
                onChange={updateDraftFilter}
                title="All authorised campuses"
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
                disabled={catalogLoading}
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
                {sortOptions.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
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

          {listLoading && (
            <>
              <p className="loading-message" role="status">Loading pending bookings…</p>
              <ul aria-hidden="true" className="booking-review-list booking-review-skeletons">
                {[0, 1, 2].map((index) => (
                  <li className="booking-review-skeleton" key={index}>
                    <span /><span /><span />
                  </li>
                ))}
              </ul>
            </>
          )}

          {!listLoading && !listError && bookings.length === 0 && (
            <div className="booking-review-empty">
              <h3>{filtersActive ? 'No requests match these filters' : 'No pending requests'}</h3>
              <p>
                {filtersActive
                  ? 'Change a filter or clear them all to see every pending request.'
                  : 'Every request in your scope has been reviewed. New requests appear here.'}
              </p>
              {filtersActive && (
                <button className="btn btn-outline-secondary btn-sm" onClick={clearFilters} type="button">
                  Clear filters
                </button>
              )}
            </div>
          )}

          {!listLoading && bookings.length > 0 && (
            <>
              <ul aria-label="Pending bookings" className="booking-review-list">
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
                      <span className="booking-review-row-context">
                        {[booking.campus_name, booking.building_name].filter(Boolean).join(' · ') || 'Campus not set'}
                      </span>
                      <span className="booking-review-row-requester">
                        {booking.requester_name || booking.requester_email || 'Requester'}
                      </span>
                      <span className="booking-review-row-time">
                        {formatCampusDateTime(booking.start_at, booking.campus_timezone)}
                        {' → '}
                        {formatCampusDateTime(booking.end_at, booking.campus_timezone)}
                      </span>
                      {booking.purpose && (
                        <span className="booking-review-row-purpose">{booking.purpose}</span>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
              {count > pageSize && (
                <nav aria-label="Booking queue pages" className="booking-review-pagination">
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page <= 1 || listLoading}
                    onClick={() => {
                      resetSelection()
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
                      resetSelection()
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

        <section
          aria-labelledby="booking-review-detail-title"
          className="booking-review-panel booking-review-detail-panel"
        >
          {!selectedId && (
            <div className="booking-review-detail-empty">
              <p className="eyebrow mb-1">Request details</p>
              <h2 id="booking-review-detail-title">Select a request</h2>
              <p className="content-intro">
                Choose a pending request on the left to inspect its requester, times,
                purpose and immutable history before you decide.
              </p>
            </div>
          )}

          {selectedId && detailLoading && (
            <div aria-hidden="true" className="booking-review-detail-skeleton">
              <span /><span /><span /><span /><span />
            </div>
          )}
          {selectedId && detailLoading && (
            <p className="loading-message" role="status">Loading request details…</p>
          )}

          {selectedId && !detailLoading && detailError && (
            <div className="alert alert-danger" role="alert">
              <p className="mb-2">{detailError}</p>
              <button className="btn btn-outline-danger btn-sm" onClick={retry} type="button">
                Try again
              </button>
            </div>
          )}

          {selectedId && !detailLoading && !detailError && selectedBooking && (
            <BookingReviewDetail
              action={action}
              actionError={actionError}
              amendmentBusy={amendmentBusy}
              amendmentError={amendmentError}
              amendmentMode={amendmentMode}
              amendmentReason={amendmentReason}
              booking={selectedBooking}
              isOwnRequest={isOwnRequest}
              onApprove={() => reviewBooking('approve')}
              onApproveAmendment={() => reviewAmendment('approve')}
              onBeginReject={() => {
                setActionError('')
                setRejectMode(true)
                setRejectReason('')
              }}
              onReject={(event) => {
                event.preventDefault()
                if (rejectReason.trim()) reviewBooking('reject', rejectReason)
              }}
              onRejectAmendment={(event) => {
                event.preventDefault()
                reviewAmendment('reject')
              }}
              pendingAmendment={pendingAmendment}
              rejectMode={rejectMode}
              rejectReason={rejectReason}
              setAmendmentMode={(mode) => {
                setAmendmentError('')
                setAmendmentMode(mode)
                setAmendmentReason('')
              }}
              setAmendmentReason={setAmendmentReason}
              setRejectReason={setRejectReason}
              timezoneConfigured={timezoneConfigured}
            />
          )}
        </section>
      </div>
    </section>
  )
}

function AmendmentCard({
  amendment,
  amendmentBusy,
  amendmentError,
  amendmentMode,
  amendmentReason,
  booking,
  disabled,
  onApprove,
  onReject,
  setAmendmentMode,
  setAmendmentReason,
}) {
  const rows = [
    {
      label: 'Resource',
      current: booking.resource_name || 'Current resource',
      proposed: amendment.proposed_resource_name,
    },
    {
      label: 'Location',
      current: [booking.building_name, booking.campus_name].filter(Boolean).join(' · '),
      proposed: [amendment.proposed_building_name, amendment.proposed_campus_name]
        .filter(Boolean)
        .join(' · '),
    },
    {
      label: 'Start',
      current: formatCampusDateTime(booking.start_at, booking.campus_timezone),
      proposed: formatCampusDateTime(amendment.proposed_start_at, amendment.proposed_campus_timezone),
    },
    {
      label: 'End',
      current: formatCampusDateTime(booking.end_at, booking.campus_timezone),
      proposed: formatCampusDateTime(amendment.proposed_end_at, amendment.proposed_campus_timezone),
    },
    {
      label: 'Purpose',
      current: booking.purpose || '—',
      proposed: amendment.proposed_purpose || '—',
    },
  ].filter((row) => row.current !== row.proposed)

  return (
    <section aria-labelledby="booking-amendment-title" className="booking-review-amendment">
      <div className="booking-review-panel-heading">
        <div>
          <p className="eyebrow mb-1">Change to an approved booking</p>
          <h3 id="booking-amendment-title">Amendment awaiting review</h3>
        </div>
        <span className="booking-status booking-status-pending">Pending amendment</span>
      </div>
      <p className="booking-review-amendment-intro">
        The original approved slot stays reserved until you approve this change. Rejecting it
        keeps the booking exactly as it is now.
      </p>
      <ul className="booking-review-amendment-diff">
        {rows.map((row) => (
          <li key={row.label}>
            <strong>{row.label}</strong>
            <span className="booking-review-diff-current">{row.current}</span>
            <span aria-hidden="true" className="booking-review-diff-arrow">→</span>
            <span className="booking-review-diff-proposed">{row.proposed}</span>
          </li>
        ))}
      </ul>

      {amendmentError && <p className="alert alert-danger" role="alert">{amendmentError}</p>}

      {!amendmentMode && (
        <div className="booking-review-actions">
          <button
            className="btn btn-primary btn-sm"
            disabled={disabled || amendmentBusy}
            onClick={onApprove}
            type="button"
          >
            {amendmentBusy ? 'Saving…' : 'Approve amendment'}
          </button>
          <button
            className="btn btn-outline-danger btn-sm"
            disabled={disabled || amendmentBusy}
            onClick={() => setAmendmentMode('reject')}
            type="button"
          >
            Reject amendment
          </button>
        </div>
      )}

      {amendmentMode === 'reject' && (
        <form className="booking-review-reject-form" onSubmit={onReject}>
          <label htmlFor="booking-amendment-reason">Reason for rejecting the amendment</label>
          <textarea
            className="form-control"
            id="booking-amendment-reason"
            onChange={(event) => setAmendmentReason(event.target.value)}
            required
            rows="3"
            value={amendmentReason}
          />
          <p className="form-text">The requester will see this reason. The original booking stays approved.</p>
          <div className="booking-review-actions">
            <button
              className="btn btn-outline-secondary btn-sm"
              disabled={amendmentBusy}
              onClick={() => setAmendmentMode('')}
              type="button"
            >
              Cancel
            </button>
            <button
              className="btn btn-danger btn-sm"
              disabled={!amendmentReason.trim() || amendmentBusy}
              type="submit"
            >
              {amendmentBusy ? 'Rejecting…' : 'Confirm amendment rejection'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

function BookingReviewDetail({
  action,
  actionError,
  amendmentBusy,
  amendmentError,
  amendmentMode,
  amendmentReason,
  booking,
  isOwnRequest,
  onApprove,
  onApproveAmendment,
  onBeginReject,
  onReject,
  onRejectAmendment,
  pendingAmendment,
  rejectMode,
  rejectReason,
  setAmendmentMode,
  setAmendmentReason,
  setRejectReason,
  timezoneConfigured,
}) {
  const canAct = booking.status === 'pending' && !action && !isOwnRequest
  const reviewedBy = booking.reviewed_by_name || booking.reviewed_by_email

  return (
    <div aria-labelledby="booking-review-detail-title" className="booking-review-detail">
      <div className="booking-review-panel-heading">
        <div>
          <p className="eyebrow mb-1">Request details</p>
          <h2 id="booking-review-detail-title">{booking.resource_name || 'Resource booking'}</h2>
          <p className="booking-review-detail-subtitle">
            {[booking.campus_name, booking.building_name].filter(Boolean).join(' · ')}
          </p>
        </div>
        <BookingStatus status={booking.status} />
      </div>

      {!timezoneConfigured && (
        <p className="alert alert-warning" role="alert">
          This campus has no IANA time zone, so times cannot be shown in campus local time.
          An Institution Admin must set it in Institution settings.
        </p>
      )}

      {isOwnRequest && booking.status === 'pending' && (
        <p className="alert alert-warning" role="alert">
          This is your own request. You cannot approve or reject it. Another reviewer must decide.
        </p>
      )}

      <dl className="booking-review-facts">
        <div><dt>Requester</dt><dd>{booking.requester_name || 'Unknown requester'}</dd></div>
        <div><dt>Email</dt><dd>{booking.requester_email || 'Not provided'}</dd></div>
        <div><dt>Campus</dt><dd>{booking.campus_name || 'Unknown campus'}</dd></div>
        <div><dt>Building</dt><dd>{booking.building_name || 'Unknown building'}</dd></div>
        <div>
          <dt>Starts</dt>
          <dd>{formatCampusDateTime(booking.start_at, booking.campus_timezone)}</dd>
        </div>
        <div>
          <dt>Ends</dt>
          <dd>{formatCampusDateTime(booking.end_at, booking.campus_timezone)}</dd>
        </div>
        <div><dt>Duration</dt><dd>{formatDuration(booking.start_at, booking.end_at)}</dd></div>
        <div><dt>Purpose</dt><dd>{booking.purpose || 'No purpose recorded'}</dd></div>
        <div><dt>Requested</dt><dd>{formatCampusDateTime(booking.created_at, booking.campus_timezone)}</dd></div>
        {reviewedBy && (
          <div>
            <dt>Reviewed by</dt>
            <dd>
              {reviewedBy}
              {booking.reviewed_at && (
                <span className="booking-review-interval-end">
                  {formatCampusDateTime(booking.reviewed_at, booking.campus_timezone)}
                </span>
              )}
            </dd>
          </div>
        )}
        {booking.review_note && (
          <div><dt>Review note</dt><dd>{booking.review_note}</dd></div>
        )}
      </dl>

      {actionError && <p className="alert alert-danger" role="alert">{actionError}</p>}

      {pendingAmendment && (
        <AmendmentCard
          amendment={pendingAmendment}
          amendmentBusy={amendmentBusy}
          amendmentError={amendmentError}
          amendmentMode={amendmentMode}
          amendmentReason={amendmentReason}
          booking={booking}
          disabled={isOwnRequest}
          onApprove={onApproveAmendment}
          onReject={onRejectAmendment}
          setAmendmentMode={setAmendmentMode}
          setAmendmentReason={setAmendmentReason}
        />
      )}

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
              className="btn btn-outline-secondary btn-sm"
              disabled={Boolean(action)}
              onClick={() => setRejectReason('')}
              type="button"
            >
              Clear reason
            </button>
            <button className="btn btn-danger btn-sm" disabled={!rejectReason.trim() || Boolean(action)} type="submit">
              {action === 'reject' ? 'Rejecting…' : 'Confirm rejection'}
            </button>
          </div>
        </form>
      )}

      <section aria-labelledby="booking-history-title" className="booking-review-history">
        <div className="booking-review-panel-heading">
          <div>
            <p className="eyebrow mb-1">Immutable record</p>
            <h3 id="booking-history-title">History</h3>
          </div>
        </div>
        {booking.events?.length ? (
          <ol className="booking-review-events">
            {booking.events.map((event) => (
              <li key={event.id}>
                <strong>{eventLabel(event.event_type)}</strong>
                <span>{event.actor_name || event.actor_email || 'System'}</span>
                <time dateTime={event.occurred_at}>
                  {formatCampusDateTime(event.occurred_at, booking.campus_timezone)}
                </time>
                {event.reason && <p>{event.reason}</p>}
                {event.changes && Object.entries(event.changes).length > 0 && (
                  <ul className="booking-review-changes">
                    {Object.entries(event.changes).map(([field, change]) => (
                      <li key={field}>
                        <strong>{field.replaceAll('_', ' ')}:</strong> {String(change)}
                      </li>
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
            <h4>All amendments</h4>
            <ul>
              {booking.amendments.map((amendment) => (
                <li key={amendment.id}>
                  <strong>{statusLabels[amendment.status] ?? amendment.status}</strong>
                  {' · '}
                  {amendment.proposed_resource_name || 'Resource change'}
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
