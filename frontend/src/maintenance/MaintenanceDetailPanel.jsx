import { useState } from 'react'
import api from '../api/client.js'
import {
  campusLocalInputToIso,
  formatCampusDateTime,
  formatCampusDateTimeInput,
  hasConfiguredTimezone,
} from '../utils/campusTime.js'
import { parseMaintenanceError } from './maintenanceErrors.js'

const statusLabels = {
  scheduled: 'Scheduled',
  in_progress: 'In progress',
  completed: 'Completed',
  cancelled: 'Cancelled',
}

const eventLabels = {
  maintenance_created: 'Maintenance created',
  maintenance_rescheduled: 'Maintenance rescheduled',
  maintenance_started: 'Maintenance started',
  maintenance_completed: 'Maintenance completed',
  maintenance_cancelled: 'Maintenance cancelled',
}

export default function MaintenanceDetailPanel({
  canManage,
  errorMessage,
  isLoading,
  onActionSuccess,
  onRetry,
  record,
  resourceMeta,
}) {
  const [activeAction, setActiveAction] = useState(null)
  const [actionReason, setActionReason] = useState('')
  const [rescheduleStart, setRescheduleStart] = useState('')
  const [rescheduleEnd, setRescheduleEnd] = useState('')
  const [actionError, setActionError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')
  const [isMutating, setIsMutating] = useState(false)

  if (isLoading) {
    return (
      <aside aria-label="Maintenance details" className="card maintenance-detail-card">
        <div className="card-body">
          <p className="text-body-secondary mb-0">Loading maintenance details…</p>
        </div>
      </aside>
    )
  }

  if (errorMessage) {
    return (
      <aside aria-label="Maintenance details" className="card maintenance-detail-card">
        <div className="card-body">
          <div className="alert alert-danger mb-3" role="alert">
            {errorMessage}
          </div>
          <button className="btn btn-outline-secondary btn-sm" onClick={onRetry} type="button">
            Retry
          </button>
        </div>
      </aside>
    )
  }

  if (!record) {
    return (
      <aside aria-label="Maintenance details" className="card maintenance-detail-card">
        <div className="card-body">
          <h2 className="h5 mb-2">Maintenance details</h2>
          <p className="text-body-secondary mb-0">
            Select a maintenance record from the list to inspect its details,
            history, and available lifecycle actions.
          </p>
        </div>
      </aside>
    )
  }

  const campusTimezone = record.campus_timezone || resourceMeta?.campusTimezone || ''
  const timezoneConfigured = hasConfiguredTimezone({ timezone: campusTimezone })
  const resourceName = record.resource_name || resourceMeta?.resourceName || record.resource_id
  const buildingName = record.building_name || resourceMeta?.buildingName || ''
  const campusName = record.campus_name || resourceMeta?.campusName || ''
  const locationText = [buildingName, campusName].filter(Boolean).join(' · ')
  const creatorText =
    record.created_by_name ||
    record.created_by_email ||
    record.created_by_id ||
    'Unavailable'
  const isTerminal =
    record.status === 'completed' || record.status === 'cancelled'
  const canStart = canManage && record.status === 'scheduled'
  const canReschedule = canManage && record.status === 'scheduled'
  const canComplete =
    canManage &&
    (record.status === 'scheduled' || record.status === 'in_progress')
  const canCancel =
    canManage &&
    (record.status === 'scheduled' || record.status === 'in_progress')

  function openAction(actionType) {
    setActionError('')
    setActionSuccess('')
    setActiveAction(actionType)
    setActionReason('')
    if (actionType === 'reschedule') {
      setRescheduleStart(
        timezoneConfigured
          ? formatCampusDateTimeInput(record.start_at, campusTimezone)
          : '',
      )
      setRescheduleEnd(
        timezoneConfigured
          ? formatCampusDateTimeInput(record.end_at, campusTimezone)
          : '',
      )
    }
  }

  function closeAction() {
    setActiveAction(null)
    setActionError('')
  }

  async function executeAction(endpoint, payload, successText) {
    setActionError('')
    setActionSuccess('')
    setIsMutating(true)
    try {
      const { data } = await api.post(
        `maintenance/${record.id}/${endpoint}/`,
        payload,
      )
      setActiveAction(null)
      setActionReason('')
      setActionSuccess(successText)
      onActionSuccess(data)
    } catch (requestError) {
      setActionError(parseMaintenanceError(requestError).message)
    } finally {
      setIsMutating(false)
    }
  }

  async function handleStart() {
    await executeAction('start', {}, 'Maintenance marked in progress.')
  }

  async function handleRescheduleSubmit(event) {
    event.preventDefault()
    setActionError('')

    if (!timezoneConfigured) {
      setActionError(
        'This campus does not have a configured timezone. Rescheduling is blocked until configured.',
      )
      return
    }
    if (!rescheduleStart || !rescheduleEnd) {
      setActionError('New start and end date/time are required.')
      return
    }
    if (!actionReason.trim()) {
      setActionError('A rescheduling reason is required.')
      return
    }

    let isoStart
    let isoEnd
    try {
      isoStart = campusLocalInputToIso(rescheduleStart, campusTimezone)
      isoEnd = campusLocalInputToIso(rescheduleEnd, campusTimezone)
    } catch (conversionError) {
      setActionError(conversionError.message)
      return
    }

    if (new Date(isoStart) >= new Date(isoEnd)) {
      setActionError('End date/time must be after start date/time.')
      return
    }

    await executeAction(
      'reschedule',
      {
        start_at: isoStart,
        end_at: isoEnd,
        reason: actionReason.trim(),
      },
      'Maintenance rescheduled.',
    )
  }

  async function handleCompleteSubmit(event) {
    event.preventDefault()
    const payload = actionReason.trim() ? { reason: actionReason.trim() } : {}
    await executeAction('complete', payload, 'Maintenance marked completed.')
  }

  async function handleCancelSubmit(event) {
    event.preventDefault()
    if (!actionReason.trim()) {
      setActionError('A cancellation reason is required.')
      return
    }
    await executeAction(
      'cancel',
      { reason: actionReason.trim() },
      'Maintenance cancelled.',
    )
  }

  return (
    <aside
      aria-labelledby="maintenance-detail-title"
      className="card maintenance-detail-card"
    >
      <div className="card-body">
        <div className="d-flex justify-content-between align-items-start gap-2 mb-3">
          <div>
            <p className="eyebrow mb-1">Maintenance record</p>
            <h2 className="h5 mb-0" id="maintenance-detail-title">
              {resourceName}
            </h2>
            {locationText && (
              <p className="text-body-secondary small mb-0">{locationText}</p>
            )}
          </div>
          <span
            className={`maintenance-status-badge maintenance-status-${record.status}`}
          >
            {statusLabels[record.status] ?? record.status}
          </span>
        </div>

        {actionError && (
          <div className="alert alert-danger" role="alert">
            {actionError}
          </div>
        )}
        {actionSuccess && (
          <div className="alert alert-success" role="status">
            {actionSuccess}
          </div>
        )}

        <dl className="row small mb-3">
          <dt className="col-sm-4 text-body-secondary">Start</dt>
          <dd className="col-sm-8">
            {formatCampusDateTime(record.start_at, campusTimezone)}
          </dd>

          <dt className="col-sm-4 text-body-secondary">End</dt>
          <dd className="col-sm-8">
            {formatCampusDateTime(record.end_at, campusTimezone)}
          </dd>

          <dt className="col-sm-4 text-body-secondary">Campus timezone</dt>
          <dd className="col-sm-8">
            {campusTimezone || 'Not configured'}
          </dd>

          <dt className="col-sm-4 text-body-secondary">Reason</dt>
          <dd className="col-sm-8">{record.issue}</dd>

          {record.resolution && (
            <>
              <dt className="col-sm-4 text-body-secondary">Resolution</dt>
              <dd className="col-sm-8">{record.resolution}</dd>
            </>
          )}

          <dt className="col-sm-4 text-body-secondary">Created by</dt>
          <dd className="col-sm-8">{creatorText}</dd>

          <dt className="col-sm-4 text-body-secondary">Created</dt>
          <dd className="col-sm-8">
            {formatCampusDateTime(record.created_at, campusTimezone)}
          </dd>

          <dt className="col-sm-4 text-body-secondary">Updated</dt>
          <dd className="col-sm-8 mb-0">
            {formatCampusDateTime(record.updated_at, campusTimezone)}
          </dd>
        </dl>

        {canManage && (
          <div className="border-top pt-3 mb-3">
            <h3 className="h6 mb-2">Actions</h3>
            {isTerminal ? (
              <p className="text-body-secondary small mb-0">
                This maintenance record is {statusLabels[record.status].toLowerCase()} and
                cannot be reopened or modified.
              </p>
            ) : (
              <div className="d-flex flex-wrap gap-2">
                {canReschedule && (
                  <button
                    className="btn btn-outline-primary btn-sm"
                    disabled={isMutating}
                    onClick={() => openAction('reschedule')}
                    type="button"
                  >
                    Reschedule
                  </button>
                )}
                {canStart && (
                  <button
                    className="btn btn-outline-primary btn-sm"
                    disabled={isMutating}
                    onClick={handleStart}
                    type="button"
                  >
                    {isMutating ? 'Updating…' : 'Start maintenance'}
                  </button>
                )}
                {canComplete && (
                  <button
                    className="btn btn-outline-success btn-sm"
                    disabled={isMutating}
                    onClick={() => openAction('complete')}
                    type="button"
                  >
                    Complete
                  </button>
                )}
                {canCancel && (
                  <button
                    className="btn btn-outline-danger btn-sm"
                    disabled={isMutating}
                    onClick={() => openAction('cancel')}
                    type="button"
                  >
                    Cancel maintenance
                  </button>
                )}
              </div>
            )}

            {activeAction === 'reschedule' && (
              <form
                aria-label="Reschedule maintenance"
                className="mt-3 p-3 border rounded bg-light"
                noValidate
                onSubmit={handleRescheduleSubmit}
              >
                <h4 className="h6 mb-2">Reschedule maintenance</h4>
                <div className="maintenance-form-grid">
                  <label htmlFor="reschedule-start">
                    New start ({campusTimezone || 'campus local time'})
                    <input
                      className="form-control form-control-sm"
                      id="reschedule-start"
                      onChange={(event) => setRescheduleStart(event.target.value)}
                      required
                      type="datetime-local"
                      value={rescheduleStart}
                    />
                  </label>
                  <label htmlFor="reschedule-end">
                    New end ({campusTimezone || 'campus local time'})
                    <input
                      className="form-control form-control-sm"
                      id="reschedule-end"
                      onChange={(event) => setRescheduleEnd(event.target.value)}
                      required
                      type="datetime-local"
                      value={rescheduleEnd}
                    />
                  </label>
                  <label className="maintenance-form-full" htmlFor="reschedule-reason">
                    Reschedule reason
                    <input
                      className="form-control form-control-sm"
                      id="reschedule-reason"
                      onChange={(event) => setActionReason(event.target.value)}
                      required
                      type="text"
                      value={actionReason}
                    />
                  </label>
                </div>
                <div className="d-flex gap-2 mt-3">
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={isMutating}
                    type="submit"
                  >
                    {isMutating ? 'Saving…' : 'Confirm reschedule'}
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={isMutating}
                    onClick={closeAction}
                    type="button"
                  >
                    Dismiss
                  </button>
                </div>
              </form>
            )}

            {activeAction === 'complete' && (
              <form
                aria-label="Confirm complete maintenance"
                className="mt-3 p-3 border rounded bg-light"
                noValidate
                onSubmit={handleCompleteSubmit}
              >
                <h4 className="h6 mb-1">Confirm completion</h4>
                <p className="small text-body-secondary mb-2">
                  Completing maintenance ends its availability block permanently.
                </p>
                <label className="d-grid gap-1 small fw-semibold" htmlFor="complete-resolution">
                  Resolution notes (optional)
                  <input
                    className="form-control form-control-sm"
                    id="complete-resolution"
                    onChange={(event) => setActionReason(event.target.value)}
                    type="text"
                    value={actionReason}
                  />
                </label>
                <div className="d-flex gap-2 mt-3">
                  <button
                    className="btn btn-success btn-sm"
                    disabled={isMutating}
                    type="submit"
                  >
                    {isMutating ? 'Completing…' : 'Confirm complete'}
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={isMutating}
                    onClick={closeAction}
                    type="button"
                  >
                    Dismiss
                  </button>
                </div>
              </form>
            )}

            {activeAction === 'cancel' && (
              <form
                aria-label="Confirm cancel maintenance"
                className="mt-3 p-3 border rounded bg-light"
                noValidate
                onSubmit={handleCancelSubmit}
              >
                <h4 className="h6 mb-1">Confirm cancellation</h4>
                <p className="small text-body-secondary mb-2">
                  Cancelling maintenance cannot be undone and immediately releases the
                  blocked interval.
                </p>
                <label className="d-grid gap-1 small fw-semibold" htmlFor="cancel-reason">
                  Cancellation reason
                  <input
                    className="form-control form-control-sm"
                    id="cancel-reason"
                    onChange={(event) => setActionReason(event.target.value)}
                    required
                    type="text"
                    value={actionReason}
                  />
                </label>
                <div className="d-flex gap-2 mt-3">
                  <button
                    className="btn btn-danger btn-sm"
                    disabled={isMutating}
                    type="submit"
                  >
                    {isMutating ? 'Cancelling…' : 'Confirm cancel'}
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={isMutating}
                    onClick={closeAction}
                    type="button"
                  >
                    Dismiss
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {Array.isArray(record.events) && (
          <div className="border-top pt-3">
            <h3 className="h6 mb-2">Event history</h3>
            {record.events.length === 0 ? (
              <p className="text-body-secondary small mb-0">No events recorded.</p>
            ) : (
              <ol className="maintenance-timeline">
                {record.events.map((event) => (
                  <li key={event.id}>
                    <div className="d-flex justify-content-between gap-2">
                      <strong>{eventLabels[event.event_type] ?? event.event_type}</strong>
                      <span className="text-body-secondary">
                        {formatCampusDateTime(event.occurred_at, campusTimezone)}
                      </span>
                    </div>
                    <div className="text-body-secondary">
                      By {event.actor_name || event.actor_email || event.actor_id}
                    </div>
                    {event.reason && <div className="mt-1">Note: {event.reason}</div>}
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </aside>
  )
}
