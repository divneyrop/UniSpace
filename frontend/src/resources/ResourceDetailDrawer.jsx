import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { useDialogA11y } from '../hooks/useDialogA11y.js'
import {
  campusLocalInputToIso,
  formatCampusDateTime,
  formatCampusZoneLabel,
  hasConfiguredTimezone,
} from '../utils/campusTime.js'
import { resourceErrorMessage } from './errors.js'

export default function ResourceDetailDrawer({
  canManage,
  campuses = [],
  onClose,
  onEdit,
  onOpenInstitutionSettings,
  onRequestBooking,
  onScheduleMaintenance,
  onStatusChange,
  resourceId,
  statusBusy,
}) {
  const dialogRef = useDialogA11y(onClose)
  const [state, setState] = useState({ id: '', loading: true, error: '', data: null })
  const [slot, setSlot] = useState({ from: '', to: '' })
  const [slotError, setSlotError] = useState('')
  const [checking, setChecking] = useState(false)
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!resourceId) return undefined
    let current = true
    api.get(`resources/${resourceId}/`)
      .then(({ data }) => {
        if (current) setState({ id: resourceId, loading: false, error: '', data })
      })
      .catch((error) => {
        if (current) {
          setState({
            id: resourceId,
            loading: false,
            error: resourceErrorMessage(error, 'Could not load this resource.'),
            data: null,
          })
        }
      })
    return () => { current = false }
  }, [resourceId])

  const resource = state.id === resourceId ? state.data : null
  const loading = state.id !== resourceId && !state.error
  // The resource payload nests the campus without its time zone, so resolve it
  // from the campus catalog. Never guess or fall back to the browser zone.
  const campusId = resource?.building?.campus?.id
  const campus = campuses.find((item) => item.id === campusId) ?? resource?.building?.campus
  const timezone = campus?.timezone
  const hasTimezone = hasConfiguredTimezone(campus)

  async function checkAvailability(event) {
    event.preventDefault()
    setSlotError('')
    setResult(null)

    if (!slot.from || !slot.to) {
      setSlotError('Enter both the start and end times.')
      return
    }
    if (!hasTimezone) {
      setSlotError('Set a campus time zone before checking availability.')
      return
    }

    let startAt
    let endAt
    try {
      startAt = campusLocalInputToIso(slot.from, timezone)
      endAt = campusLocalInputToIso(slot.to, timezone)
    } catch (error) {
      setSlotError(error.message)
      return
    }
    if (new Date(endAt) <= new Date(startAt)) {
      setSlotError('The end time must be after the start time.')
      return
    }

    setChecking(true)
    try {
      const { data } = await api.get('bookings/availability/', {
        params: { resource_id: resourceId, start_at: startAt, end_at: endAt },
      })
      setResult(data)
    } catch (error) {
      setSlotError(resourceErrorMessage(error, 'Could not check this slot.'))
    } finally {
      setChecking(false)
    }
  }

  function requestBooking() {
    const prefill = { resource: resourceId }
    if (slot.from && slot.to && hasTimezone) {
      try {
        prefill.start_at = campusLocalInputToIso(slot.from, timezone)
        prefill.end_at = campusLocalInputToIso(slot.to, timezone)
      } catch {
        // Keep the resource; the user can pick the time in the booking form.
      }
    }
    onRequestBooking(prefill)
  }

  return (
    <div
      className="resource-drawer-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <aside
        aria-labelledby="resource-drawer-title"
        aria-modal="true"
        className="resource-drawer"
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <div className="resource-drawer-heading">
          <span className="visually-hidden" id="resource-drawer-title">Resource details</span>
          <button aria-label="Close resource details" className="resource-modal-close" onClick={onClose} type="button">
            ×
          </button>
        </div>

        {loading && (
          <div aria-hidden="true" className="resource-skeleton">
            <span /><span /><span /><span />
          </div>
        )}

        {state.error && state.id === resourceId && (
          <p className="notice error-notice" role="alert">{state.error}</p>
        )}

        {resource && (
          <>
            <div className="resource-drawer-title">
              <div>
                <span className="resource-type">{resource.resource_type?.name}</span>
                <h2>{resource.name}</h2>
                <p className="resource-location">
                  {resource.building?.campus?.name} › {resource.building?.name}
                </p>
              </div>
              <span className={`badge-status ${resource.status === 'active' ? 'is-positive' : 'is-negative'}`}>
                {resource.status === 'active' ? 'Active' : 'Inactive'}
              </span>
            </div>

            <dl className="resource-drawer-facts">
              <div>
                <dt>Capacity</dt>
                <dd>{resource.capacity == null ? 'Not specified' : resource.capacity}</dd>
              </div>
              <div>
                <dt>Campus time zone</dt>
                <dd>{hasTimezone ? formatCampusZoneLabel(timezone) : 'Not configured'}</dd>
              </div>
              <div>
                <dt>Features</dt>
                <dd>
                  {resource.features?.length
                    ? resource.features.map((feature) => feature.name).join(', ')
                    : 'None recorded'}
                </dd>
              </div>
            </dl>

            {resource.description && <p className="resource-drawer-copy">{resource.description}</p>}

            <div className="resource-drawer-actions">
              {canManage && (
                <>
                  <button className="btn btn-primary btn-sm" onClick={() => onEdit(resource)} type="button">
                    Edit resource
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={statusBusy}
                    onClick={() => onStatusChange(resource)}
                    type="button"
                  >
                    {resource.status === 'active' ? 'Deactivate' : 'Activate'}
                  </button>
                  <button className="btn btn-outline-secondary btn-sm" onClick={onScheduleMaintenance} type="button">
                    Schedule maintenance
                  </button>
                </>
              )}
              <button className="btn btn-outline-secondary btn-sm" onClick={requestBooking} type="button">
                Request booking
              </button>
            </div>

            <section className="resource-slot-check" aria-labelledby="resource-slot-title">
              <h3 id="resource-slot-title">Check slot availability</h3>
              {!hasTimezone ? (
                <div className="resource-timezone-notice" role="status">
                  <span>
                    <strong>{campus?.name ?? 'This campus'} needs a time zone.</strong>
                    {' '}Local times cannot be checked until an Institution Admin sets it.
                  </span>
                  {onOpenInstitutionSettings && (
                    <button className="text-button" onClick={onOpenInstitutionSettings} type="button">
                      Set campus time zone
                    </button>
                  )}
                </div>
              ) : (
                <form className="resource-slot-form" onSubmit={checkAvailability}>
                  <label>
                    Start · campus time
                    <input
                      className="form-control"
                      onChange={(event) => setSlot((current) => ({ ...current, from: event.target.value }))}
                      type="datetime-local"
                      value={slot.from}
                    />
                  </label>
                  <label>
                    End · campus time
                    <input
                      className="form-control"
                      onChange={(event) => setSlot((current) => ({ ...current, to: event.target.value }))}
                      type="datetime-local"
                      value={slot.to}
                    />
                  </label>
                  <button className="btn btn-outline-secondary btn-sm" disabled={checking} type="submit">
                    {checking ? 'Checking…' : 'Check availability'}
                  </button>
                </form>
              )}
              {slotError && <p className="field-error" role="alert">{slotError}</p>}
              {result !== null && (
                <p className={`resource-slot-result ${result.available ? 'is-free' : 'is-blocked'}`} role="status">
                  {result.available ? (
                    'Available for your selected time.'
                  ) : (
                    <>
                      {result.blocked_by?.includes('booking') && result.blocked_by?.includes('maintenance')
                        ? 'This resource is not available for that interval because of an existing booking and scheduled maintenance.'
                        : result.blocked_by?.includes('maintenance')
                          ? 'This resource is not available for that interval due to scheduled maintenance.'
                          : 'This resource is already booked during that interval.'}
                      {result.blockers?.filter((blocker) => blocker.type === 'booking').map((blocker) => (
                        ` The booking runs ${formatCampusDateTime(blocker.start_at, timezone)}–${formatCampusDateTime(blocker.end_at, timezone)}.`
                      ))}
                      {result.blockers?.filter((blocker) => blocker.type === 'maintenance').map((blocker) => (
                        ` ${blocker.reason} (scheduled ${formatCampusDateTime(blocker.start_at, timezone)}–${formatCampusDateTime(blocker.end_at, timezone)}).`
                      ))}
                      {result.next_available_at
                        ? ` Next available for the same duration from ${formatCampusDateTime(result.next_available_at, timezone)}.`
                        : ' Choose another time; the next available window could not be determined.'}
                    </>
                  )}
                  {' '}UniSpace checks conflicts again when you request and when a manager approves.
                </p>
              )}
            </section>
          </>
        )}
      </aside>
    </div>
  )
}
