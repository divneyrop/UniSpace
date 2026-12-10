import { useState } from 'react'
import api from '../api/client.js'
import {
  campusLocalInputToIso,
  hasConfiguredTimezone,
} from '../utils/campusTime.js'
import { parseMaintenanceError } from './maintenanceErrors.js'

export default function MaintenanceForm({
  buildingsById,
  campusesById,
  onCreated,
  resources,
}) {
  const [resourceId, setResourceId] = useState('')
  const [startAt, setStartAt] = useState('')
  const [endAt, setEndAt] = useState('')
  const [issue, setIssue] = useState('')
  const [formError, setFormError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const activeResources = resources.filter((resource) => {
    const building = buildingsById.get(resource.building_id)
    const campus = building ? campusesById.get(building.campus_id) : null
    return (
      resource.status === 'active' &&
      building?.status === 'active' &&
      campus?.status === 'active'
    )
  })

  const selectedResource = activeResources.find(
    (resource) => resource.id === resourceId,
  )
  const selectedBuilding = selectedResource
    ? buildingsById.get(selectedResource.building_id)
    : null
  const selectedCampus = selectedBuilding
    ? campusesById.get(selectedBuilding.campus_id)
    : null
  const timezoneConfigured = selectedCampus
    ? hasConfiguredTimezone(selectedCampus)
    : true

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError('')
    setSuccessMessage('')

    if (!resourceId) {
      setFormError('Select a resource before scheduling maintenance.')
      return
    }
    if (!selectedCampus || !hasConfiguredTimezone(selectedCampus)) {
      setFormError(
        'This campus does not have a configured timezone. Ask an Institution Admin to set it in Institution settings before scheduling maintenance.',
      )
      return
    }
    if (!startAt || !endAt) {
      setFormError('Start and end date/time are required.')
      return
    }
    if (!issue.trim()) {
      setFormError('A maintenance reason or description is required.')
      return
    }

    let isoStart
    let isoEnd
    try {
      isoStart = campusLocalInputToIso(startAt, selectedCampus.timezone)
      isoEnd = campusLocalInputToIso(endAt, selectedCampus.timezone)
    } catch (conversionError) {
      setFormError(conversionError.message)
      return
    }

    if (new Date(isoStart) >= new Date(isoEnd)) {
      setFormError('End date/time must be after start date/time.')
      return
    }

    setIsSubmitting(true)
    try {
      const { data } = await api.post('maintenance/', {
        resource_id: resourceId,
        start_at: isoStart,
        end_at: isoEnd,
        issue: issue.trim(),
      })
      setResourceId('')
      setStartAt('')
      setEndAt('')
      setIssue('')
      setSuccessMessage('Maintenance scheduled.')
      onCreated(data)
    } catch (requestError) {
      setFormError(parseMaintenanceError(requestError).message)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <section
      aria-labelledby="schedule-maintenance-heading"
      className="card maintenance-create-card mb-4"
    >
      <div className="card-body">
        <h2 className="h5 mb-1" id="schedule-maintenance-heading">
          Schedule maintenance
        </h2>
        <p className="text-body-secondary small mb-3">
          Maintenance blocks resource availability using the selected resource&apos;s
          configured campus timezone.
        </p>

        {formError && (
          <div className="alert alert-danger" role="alert">
            {formError}
          </div>
        )}
        {successMessage && (
          <div className="alert alert-success" role="status">
            {successMessage}
          </div>
        )}

        <form className="maintenance-form-grid" noValidate onSubmit={handleSubmit}>
          <label className="maintenance-form-full" htmlFor="maintenance-resource">
            Resource
            <select
              className="form-select"
              id="maintenance-resource"
              name="resource_id"
              onChange={(event) => {
                setResourceId(event.target.value)
                setFormError('')
              }}
              required
              value={resourceId}
            >
              <option value="">Select an active resource</option>
              {activeResources.map((resource) => {
                const building = buildingsById.get(resource.building_id)
                const campus = building
                  ? campusesById.get(building.campus_id)
                  : null
                return (
                  <option key={resource.id} value={resource.id}>
                    {resource.name} — {building?.name ?? 'Building'} ({campus?.name ?? 'Campus'})
                  </option>
                )
              })}
            </select>
          </label>

          {selectedCampus && (
            <div className="maintenance-form-full">
              {timezoneConfigured ? (
                <p className="small text-body-secondary mb-0">
                  Campus timezone: <strong>{selectedCampus.timezone}</strong>
                </p>
              ) : (
                <p className="alert alert-warning mb-0" role="alert">
                  Campus <strong>{selectedCampus.name}</strong> has no configured
                  timezone. Scheduling is blocked until an Institution Admin sets its
                  IANA timezone.
                </p>
              )}
            </div>
          )}

          <label htmlFor="maintenance-start">
            Start ({selectedCampus?.timezone || 'campus local time'})
            <input
              className="form-control"
              id="maintenance-start"
              name="start_at"
              onChange={(event) => setStartAt(event.target.value)}
              required
              type="datetime-local"
              value={startAt}
            />
          </label>

          <label htmlFor="maintenance-end">
            End ({selectedCampus?.timezone || 'campus local time'})
            <input
              className="form-control"
              id="maintenance-end"
              name="end_at"
              onChange={(event) => setEndAt(event.target.value)}
              required
              type="datetime-local"
              value={endAt}
            />
          </label>

          <label className="maintenance-form-full" htmlFor="maintenance-issue">
            Reason / description
            <textarea
              className="form-control"
              id="maintenance-issue"
              name="issue"
              onChange={(event) => setIssue(event.target.value)}
              placeholder="Describe the maintenance work required"
              required
              rows="2"
              value={issue}
            />
          </label>

          <div className="maintenance-form-full">
            <button
              className="btn btn-primary"
              disabled={
                isSubmitting ||
                !activeResources.length ||
                (Boolean(selectedCampus) && !timezoneConfigured)
              }
              type="submit"
            >
              {isSubmitting ? 'Scheduling…' : 'Schedule maintenance'}
            </button>
          </div>
        </form>
      </div>
    </section>
  )
}
