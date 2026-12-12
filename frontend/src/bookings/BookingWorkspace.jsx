import { useEffect, useMemo, useRef, useState } from 'react'
import api from '../api/client.js'
import { campusLocalInputToIso, formatCampusDateTime, formatCampusDateTimeInput } from '../utils/campusTime.js'

const pageSize = 20
const labels = { pending: 'Pending review', approved: 'Approved', rejected: 'Declined', cancelled: 'Cancelled', completed: 'Completed' }

function messageFor(error) {
  const detail = error.response?.data?.detail
  if (detail && typeof detail === 'object' && detail.detail) return detail.detail
  if (typeof detail === 'string') return detail
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const errors = Object.entries(data).flatMap(([field, value]) =>
      (Array.isArray(value) ? value : [value]).filter((item) => typeof item === 'string').map((item) => field + ': ' + item))
    if (errors.length) return errors.join(' ')
  }
  return error.response ? 'The booking could not be completed. Please try again.' : 'Could not reach UniSpace. Check that the backend is running.'
}

function availabilityMessage(data, timezone) {
  const blockers = data.blockers ?? []
  const maintenance = blockers.filter((item) => item.type === 'maintenance')
  const bookings = blockers.filter((item) => item.type === 'booking')
  let message = data.blocked_by?.includes('maintenance')
    ? 'This resource is not available for that interval due to scheduled maintenance.'
    : 'This resource is already booked during that interval.'
  if (maintenance.length) {
    message += maintenance.map((item) => ` ${item.reason} (scheduled ${formatCampusDateTime(item.start_at, timezone)}–${formatCampusDateTime(item.end_at, timezone)}).`).join('')
  }
  if (bookings.length) {
    message += bookings.map((item) => ` A booking runs ${formatCampusDateTime(item.start_at, timezone)}–${formatCampusDateTime(item.end_at, timezone)}.`).join('')
  }
  message += data.next_available_at
    ? ` Next available for the same duration from ${formatCampusDateTime(data.next_available_at, timezone)}.`
    : ' Choose another time; the next available window could not be determined.'
  return message
}

async function getAll(endpoint, params) {
  let response = await api.get(endpoint, { params })
  const rows = []
  while (response) {
    const data = response.data
    rows.push(...(data.results ?? data))
    response = data.next ? await api.get(data.next) : null
  }
  return rows
}

function locationFor(resource, buildings, campuses) {
  const building = buildings.get(resource?.building_id) ?? resource?.building
  const campus = campuses.get(building?.campus_id ?? building?.campus?.id) ?? building?.campus
  return {
    building: building?.name ?? 'Building unavailable',
    campus: campus?.name ?? 'Campus unavailable',
    timezone: campus?.timezone ?? '',
  }
}

function Status({ value }) {
  return <span className={'booking-status booking-status-' + value}>{labels[value] ?? value}</span>
}

export default function BookingWorkspace({ initialParams = {}, institutionId }) {
  const [revision, setRevision] = useState(0)
  const [catalog, setCatalog] = useState({ resources: [], buildings: [], campuses: [] })
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')
  const [bookings, setBookings] = useState([])
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [selected, setSelected] = useState(null)
  const [editing, setEditing] = useState(false)
  const launchResource = initialParams.resource ?? ''
  const launchStart = initialParams.start_at ?? ''
  const launchEnd = initialParams.end_at ?? ''
  const launchBooking = initialParams.booking ?? ''
  const [resourceId, setResourceId] = useState(launchResource)
  const prefillRef = useRef(false)
  const bookingPrefillRef = useRef(false)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [purpose, setPurpose] = useState('')
  const [available, setAvailable] = useState(false)
  const [checking, setChecking] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [notice, setNotice] = useState('')
  const [cancelMode, setCancelMode] = useState(false)
  const [reason, setReason] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const [now, setNow] = useState(() => Date.now())

  const buildings = useMemo(() => new Map(catalog.buildings.map((item) => [item.id, item])), [catalog.buildings])
  const campuses = useMemo(() => new Map(catalog.campuses.map((item) => [item.id, item])), [catalog.campuses])
  const resources = useMemo(() => new Map(catalog.resources.map((item) => [item.id, item])), [catalog.resources])
  const resource = resources.get(resourceId)
  const location = locationFor(resource, buildings, campuses)

  useEffect(() => {
    let current = true
    Promise.all([
      getAll('resources/', { status: 'active' }),
      getAll('buildings/'),
      getAll('campuses/'),
    ]).then(([items, nextBuildings, nextCampuses]) => {
      if (!current) return
      setCatalog({ resources: items, buildings: nextBuildings, campuses: nextCampuses })
      setCatalogError('')
      setCatalogLoading(false)
      if (!prefillRef.current) {
        prefillRef.current = true
        const requested = items.find((item) => item.id === launchResource)
        if (!requested && launchResource) setResourceId('')
        if (requested) {
          const itemBuildings = new Map(nextBuildings.map((item) => [item.id, item]))
          const itemCampuses = new Map(nextCampuses.map((item) => [item.id, item]))
          const itemLocation = locationFor(requested, itemBuildings, itemCampuses)
          if (launchStart) {
            setStart(formatCampusDateTimeInput(launchStart, itemLocation.timezone))
          }
          if (launchEnd) {
            setEnd(formatCampusDateTimeInput(launchEnd, itemLocation.timezone))
          }
          setNotice(
            'Resource and time filled from your resource check. Check availability before you submit.',
          )
        }
      }
    }).catch((error) => {
      if (!current) return
      setCatalogError(messageFor(error))
      setCatalogLoading(false)
    })
    return () => { current = false }
  }, [institutionId, launchEnd, launchResource, launchStart, revision])

  useEffect(() => {
    let current = true
    const params = { page }
    if (status) params.status = status
    api.get('bookings/', { params }).then(({ data }) => {
      if (!current) return
      const rows = data.results ?? data
      setBookings(rows)
      setCount(data.count ?? rows.length)
      setListError('')
      setListLoading(false)
      if (launchBooking && !bookingPrefillRef.current) {
        bookingPrefillRef.current = true
        const requested = rows.find((row) => row.id === launchBooking)
        if (requested) setSelected(requested)
      }
    }).catch((error) => {
      if (!current) return
      setListError(messageFor(error))
      setListLoading(false)
    })
    return () => { current = false }
  }, [institutionId, launchBooking, page, revision, status])

  useEffect(() => {
    if (!selected?.id) return undefined
    let current = true
    api.get('bookings/' + selected.id + '/').then(({ data }) => {
      if (current) setSelected(data)
    }).catch(() => {})
    return () => { current = false }
  }, [selected?.id, revision])

  function clearForm() {
    setEditing(false)
    setResourceId('')
    setStart('')
    setEnd('')
    setPurpose('')
    setAvailable(false)
    setFormError('')
  }

  function startEdit(booking) {
    const itemLocation = locationFor(resources.get(booking.resource_id), buildings, campuses)
    setSelected(booking)
    setEditing(true)
    setResourceId(booking.resource_id)
    setStart(formatCampusDateTimeInput(booking.start_at, itemLocation.timezone))
    setEnd(formatCampusDateTimeInput(booking.end_at, itemLocation.timezone))
    setPurpose(booking.purpose)
    setAvailable(false)
    setFormError('')
    setNotice('')
  }

  function toInterval() {
    const startAt = campusLocalInputToIso(start, location.timezone)
    const endAt = campusLocalInputToIso(end, location.timezone)
    if (new Date(endAt) <= new Date(startAt)) throw new Error('End time must be after start time.')
    if (new Date(startAt) <= new Date()) throw new Error('Choose a future start time.')
    if (new Date(endAt) - new Date(startAt) > 4 * 60 * 60 * 1000) {
      throw new Error('Bookings can be up to four hours. Your institution may set a shorter limit.')
    }
    if (new Date(startAt) > Date.now() + 60 * 24 * 60 * 60 * 1000) {
      throw new Error('Bookings can be requested up to 60 days ahead. Your institution may set a shorter limit.')
    }
    return { startAt, endAt }
  }

  async function checkAvailability(event) {
    event.preventDefault()
    setAvailable(false)
    setFormError('')
    let interval
    try { interval = toInterval() } catch (error) {
      setFormError(error.message)
      return
    }
    setChecking(true)
    try {
      const { data } = await api.get('bookings/availability/', {
        params: { resource_id: resourceId, start_at: interval.startAt, end_at: interval.endAt },
      })
      setAvailable(Boolean(data.available))
      if (!data.available) setFormError(availabilityMessage(data, location.timezone))
    } catch (error) {
      setFormError(messageFor(error))
    } finally {
      setChecking(false)
    }
  }

  async function submit(event) {
    event.preventDefault()
    setFormError('')
    if (!available) {
      setFormError('Check availability before submitting this request.')
      return
    }
    let interval
    try { interval = toInterval() } catch (error) {
      setFormError(error.message)
      return
    }
    setSaving(true)
    try {
      const payload = { resource_id: resourceId, start_at: interval.startAt, end_at: interval.endAt, purpose: purpose.trim() }
      if (editing) await api.patch('bookings/' + selected.id + '/', payload)
      else await api.post('bookings/', payload)
      setNotice(editing ? 'Your pending request was updated.' : 'Your booking request was submitted.')
      setSelected(null)
      clearForm()
      setPage(1)
      setListLoading(true)
      setCatalogLoading(true)
      setListError('')
      setCatalogError('')
      setRevision((value) => value + 1)
    } catch (error) {
      setFormError(messageFor(error))
      setAvailable(false)
    } finally {
      setSaving(false)
    }
  }

  async function cancel(event) {
    event.preventDefault()
    if (!selected || !reason.trim()) return
    setCancelling(true)
    setFormError('')
    try {
      const { data } = await api.post('bookings/' + selected.id + '/cancel/', { reason: reason.trim() })
      setSelected(data)
      setCancelMode(false)
      setReason('')
      setNotice('Booking cancelled.')
      setListLoading(true)
      setListError('')
      setRevision((value) => value + 1)
    } catch (error) {
      setFormError(messageFor(error))
    } finally {
      setCancelling(false)
    }
  }

  function retry() {
    setCatalogLoading(true)
    setListLoading(true)
    setCatalogError('')
    setListError('')
    setRevision((value) => value + 1)
  }

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30000)
    return () => clearInterval(timer)
  }, [])

  const pages = Math.max(1, Math.ceil(count / pageSize))
  return (
    <section className="booking-workspace" aria-labelledby="booking-title">
      <p className="eyebrow">Bookings</p>
      <h1 id="booking-title">My bookings</h1>
      <p className="content-intro">Find a resource, check its availability, and manage your requests.</p>
      {notice && <p className="alert alert-success" role="status">{notice}</p>}
      {(catalogError || listError) && <div className="alert alert-danger" role="alert">
        <p className="mb-2">{catalogError || listError}</p>
        <button className="btn btn-outline-danger btn-sm" onClick={retry} type="button">Try again</button>
      </div>}

      <div className="booking-workspace-grid">
        <section className="booking-panel card" aria-labelledby="booking-request-title">
          <div className="card-body">
            <div className="booking-panel-heading">
              <div><p className="eyebrow mb-1">Requester workspace</p><h2 id="booking-request-title">{editing ? 'Edit pending request' : 'Request a resource'}</h2></div>
              {editing && <button className="btn btn-link btn-sm" onClick={clearForm} type="button">Stop editing</button>}
            </div>
            {catalogLoading ? <p role="status">Loading available resources…</p> : <form className="booking-form" onSubmit={submit}>
              <label className="form-label">Resource
                <select className="form-select" required value={resourceId} onChange={(event) => { setResourceId(event.target.value); setAvailable(false); setFormError('') }}>
                  <option value="">Choose a resource</option>
                  {catalog.resources.map((item) => {
                    const itemLocation = locationFor(item, buildings, campuses)
                    return <option key={item.id} value={item.id}>{item.name} · {itemLocation.building}, {itemLocation.campus}</option>
                  })}
                </select>
              </label>
              {resource && <p className="booking-timezone-note">{location.timezone ? 'Times shown in ' + location.timezone + '.' : 'Bookings are unavailable because this campus has no configured timezone. An Institution Admin can set it in Institution settings.'}</p>}
              <div className="booking-time-grid">
                <label className="form-label">Start time<input className="form-control" disabled={!location.timezone} required type="datetime-local" value={start} onChange={(event) => { setStart(event.target.value); setAvailable(false) }} /></label>
                <label className="form-label">End time<input className="form-control" disabled={!location.timezone} required type="datetime-local" value={end} onChange={(event) => { setEnd(event.target.value); setAvailable(false) }} /></label>
              </div>
              <label className="form-label">Purpose<textarea className="form-control" required rows="3" value={purpose} onChange={(event) => setPurpose(event.target.value)} /></label>
              {formError && <p className="alert alert-danger mb-0" role="alert">{formError}</p>}
              {available && <p className="alert alert-success mb-0" role="status">Available for this interval. Availability is checked again when a manager approves.</p>}
              <div className="booking-form-actions">
                <button className="btn btn-outline-primary" disabled={!resource || !location.timezone || !start || !end || checking || saving} onClick={checkAvailability} type="button">{checking ? 'Checking…' : 'Check availability'}</button>
                <button className="btn btn-primary" disabled={saving || checking || !available || !purpose.trim()} type="submit">{saving ? 'Submitting…' : editing ? 'Save changes' : 'Submit request'}</button>
              </div>
              <p className="form-text mb-0">Requests remain pending until approved. The server validates all booking limits and conflicts.</p>
            </form>}
          </div>
        </section>

        <section className="booking-panel card" aria-labelledby="my-bookings-title">
          <div className="card-body">
            <div className="booking-panel-heading">
              <div><p className="eyebrow mb-1">Your activity</p><h2 id="my-bookings-title">Booking history</h2></div>
              <label className="booking-status-filter">Status<select className="form-select form-select-sm" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); setListLoading(true); setListError('') }}>
                <option value="">All</option>{Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select></label>
            </div>
            {listLoading && <p className="loading-message" role="status">Loading your bookings…</p>}
            {!listLoading && !listError && bookings.length === 0 && <div className="alert alert-light border mb-0">No bookings found. Submit a request when you find a resource.</div>}
            {!listLoading && bookings.length > 0 && <>
              <ul className="booking-list" aria-label="Your bookings">
                {bookings.map((booking) => {
                  const itemLocation = locationFor(resources.get(booking.resource_id), buildings, campuses)
                  return <li key={booking.id}><button className={'booking-list-item' + (selected?.id === booking.id ? ' is-selected' : '')} onClick={() => { setSelected(booking); setCancelMode(false); setFormError('') }} type="button">
                    <span className="booking-list-title">{resources.get(booking.resource_id)?.name ?? 'Resource booking'}</span>
                    <Status value={booking.status} />
                    <span className="booking-list-meta">{itemLocation.campus} · {formatCampusDateTime(booking.start_at, itemLocation.timezone)}</span>
                  </button></li>
                })}
              </ul>
              {count > pageSize && <nav className="booking-pagination" aria-label="Booking pages">
                <button className="btn btn-outline-secondary btn-sm" disabled={page <= 1 || listLoading} onClick={() => { setListLoading(true); setListError(''); setPage((value) => value - 1) }} type="button">Previous</button>
                <span>Page {page} of {pages}</span>
                <button className="btn btn-outline-secondary btn-sm" disabled={page >= pages || listLoading} onClick={() => { setListLoading(true); setListError(''); setPage((value) => value + 1) }} type="button">Next</button>
              </nav>}
            </>}
            {selected && <BookingDetail
              booking={selected}
              resource={resources.get(selected.resource_id)}
              location={locationFor(resources.get(selected.resource_id), buildings, campuses)}
              onEdit={() => startEdit(selected)}
              onCancelStart={() => { setCancelMode(true); setReason(''); setFormError('') }}
              cancelMode={cancelMode}
              reason={reason}
              setReason={setReason}
              cancel={cancel}
              cancelling={cancelling}
              onDismiss={() => { setSelected(null); setCancelMode(false); setFormError('') }}
              formError={formError}
              now={now}
            />}
          </div>
        </section>
      </div>
    </section>
  )
}

function BookingDetail({ booking, resource, location, onEdit, onCancelStart, cancelMode, reason, setReason, cancel, cancelling, onDismiss, formError, now }) {
  const canCancel = ['pending', 'approved'].includes(booking.status) && new Date(booking.start_at).getTime() > now
  return <aside className="booking-detail" aria-labelledby="booking-detail-title">
    <div className="booking-panel-heading"><div><p className="eyebrow mb-1">Booking details</p><h3 id="booking-detail-title">{resource?.name ?? 'Resource booking'}</h3></div><button className="btn-close" aria-label="Close booking details" onClick={onDismiss} type="button" /></div>
    <p><Status value={booking.status} /></p>
    <dl className="booking-detail-list">
      <div><dt>Campus</dt><dd>{location.campus}</dd></div>
      <div><dt>Building</dt><dd>{location.building}</dd></div>
      <div><dt>Starts</dt><dd>{formatCampusDateTime(booking.start_at, location.timezone)}</dd></div>
      <div><dt>Ends</dt><dd>{formatCampusDateTime(booking.end_at, location.timezone)}</dd></div>
      <div><dt>Purpose</dt><dd>{booking.purpose}</dd></div>
      {booking.review_note && <div><dt>Review note</dt><dd>{booking.review_note}</dd></div>}
    </dl>
    <div className="booking-detail-actions">
      {booking.status === 'pending' && <button className="btn btn-outline-primary btn-sm" onClick={onEdit} type="button">Edit pending request</button>}
      {canCancel && !cancelMode && <button className="btn btn-outline-danger btn-sm" onClick={onCancelStart} type="button">Cancel booking</button>}
    </div>
    {cancelMode && <form className="booking-cancel-form" onSubmit={cancel}>
      <label className="form-label">Reason for cancellation<textarea className="form-control" required rows="2" value={reason} onChange={(event) => setReason(event.target.value)} /></label>
      {formError && <p className="alert alert-danger" role="alert">{formError}</p>}
      <p className="form-text">Cancelling releases this booking interval. This action cannot be undone.</p>
      <div className="booking-form-actions"><button className="btn btn-outline-secondary btn-sm" type="button" disabled={cancelling} onClick={() => setReason('')}>Clear reason</button><button className="btn btn-danger btn-sm" type="submit" disabled={cancelling || !reason.trim()}>{cancelling ? 'Cancelling…' : 'Confirm cancellation'}</button></div>
    </form>}
  </aside>
}
