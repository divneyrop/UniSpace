import { useEffect, useState } from 'react'
import api from '../api/client.js'
import ResourceManagementPanel from './ResourceManagementPanel.jsx'
import { campusLocalInputToIso, hasConfiguredTimezone } from '../utils/campusTime.js'

const pageSize = 20

async function getAll(endpoint, params) {
  let response = await api.get(endpoint, { params })
  const results = []

  while (response) {
    const data = response.data
    results.push(...(data.results ?? data))
    response = data.next ? await api.get(data.next) : null
  }

  return results
}

function getErrorMessage(error) {
  const responseData = error.response?.data
  if (typeof responseData?.detail === 'string') {
    return responseData.detail
  }
  if (responseData) {
    return JSON.stringify(responseData)
  }
  return 'Could not reach UniSpace. Check that the backend is running.'
}

const emptyCatalogs = {
  campuses: [],
  buildings: [],
  resourceTypes: [],
  features: [],
  memberships: [],
  assignments: [],
}

const defaultFilters = {
  search: '',
  campus_id: '',
  building_id: '',
  resource_type_id: '',
  feature_id: '',
  capacity_min: '',
  capacity_max: '',
  status: 'active',
  available_from: '',
  available_to: '',
}

export default function ResourceBrowser({ institutionId, role, onOpenInstitutionSettings }) {
  const [catalogState, setCatalogState] = useState({
    institutionId: null,
    revision: -1,
    catalogs: emptyCatalogs,
  })
  const [catalogErrorState, setCatalogErrorState] = useState({
    institutionId: null,
    revision: -1,
    message: '',
  })
  const [revision, setRevision] = useState(0)
  const [draftFilters, setDraftFilters] = useState(defaultFilters)
  const [filters, setFilters] = useState(defaultFilters)
  const [page, setPage] = useState(1)
  const [resourceState, setResourceState] = useState({
    institutionId: null,
    filters: null,
    page: 1,
    revision: -1,
    resources: [],
    totalCount: 0,
  })
  const [resourceErrorState, setResourceErrorState] = useState({
    institutionId: null,
    filters: null,
    page: 1,
    revision: -1,
    message: '',
  })
  const [statusMessage, setStatusMessage] = useState('')
  const [statusError, setStatusError] = useState('')
  const [filterError, setFilterError] = useState('')
  const canManage = role === 'institution_admin' || role === 'campus_manager'
  const isAdmin = role === 'institution_admin'
  const catalogs = catalogState.institutionId === institutionId
    ? catalogState.catalogs
    : emptyCatalogs
  const availabilityCampus = catalogs.campuses.find((campus) => campus.id === draftFilters.campus_id)
  const availabilityTimezone = hasConfiguredTimezone(availabilityCampus)
    ? availabilityCampus.timezone
    : ''
  const catalogError =
    catalogErrorState.institutionId === institutionId &&
    catalogErrorState.revision === revision
      ? catalogErrorState.message
      : ''
  const catalogLoading = Boolean(
    institutionId &&
    (catalogState.institutionId !== institutionId ||
      catalogState.revision !== revision) &&
    !catalogError,
  )
  const isCurrentResourceState =
    resourceState.institutionId === institutionId &&
    resourceState.page === page &&
    resourceState.revision === revision &&
    JSON.stringify(resourceState.filters) === JSON.stringify(filters)
  const resources = isCurrentResourceState ? resourceState.resources : []
  const totalCount = isCurrentResourceState ? resourceState.totalCount : 0
  const resourceError =
    resourceErrorState.institutionId === institutionId &&
    resourceErrorState.page === page &&
    resourceErrorState.revision === revision &&
    JSON.stringify(resourceErrorState.filters) === JSON.stringify(filters)
      ? resourceErrorState.message
      : ''
  const resourceLoading = Boolean(
    institutionId && !isCurrentResourceState && !resourceError,
  )

  useEffect(() => {
    if (!institutionId) {
      return undefined
    }

    let isCurrent = true

    const requests = [
      getAll('campuses/'),
      getAll('buildings/'),
      getAll('resource-types/'),
      getAll('resource-features/'),
    ]

    if (isAdmin) {
      requests.push(
        getAll('memberships/', { role: 'campus_manager', status: 'active' }),
        getAll('campus-assignments/'),
      )
    }

    Promise.all(requests)
      .then((responses) => {
        if (!isCurrent) return
        setCatalogState({
          institutionId,
          revision,
          catalogs: {
            campuses: responses[0],
            buildings: responses[1],
            resourceTypes: responses[2],
            features: responses[3],
            memberships: isAdmin ? responses[4] : [],
            assignments: isAdmin ? responses[5] : [],
          },
        })
        setCatalogErrorState({ institutionId, revision, message: '' })
      })
      .catch((error) => {
        if (isCurrent) {
          setCatalogErrorState({
            institutionId,
            revision,
            message: getErrorMessage(error),
          })
        }
      })

    return () => {
      isCurrent = false
    }
  }, [institutionId, isAdmin, revision])

  useEffect(() => {
    if (!institutionId) {
      return undefined
    }

    let isCurrent = true
    const params = { page }
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== '') params[key] = value
    })

    api.get('resources/', { params })
      .then(({ data }) => {
        if (!isCurrent) return
        setResourceState({
          institutionId,
          filters,
          page,
          revision,
          resources: data.results ?? data,
          totalCount: data.count ?? data.length,
        })
        setResourceErrorState({
          institutionId,
          filters,
          page,
          revision,
          message: '',
        })
      })
      .catch((error) => {
        if (isCurrent) {
          setResourceErrorState({
            institutionId,
            filters,
            page,
            revision,
            message: getErrorMessage(error),
          })
        }
      })

    return () => {
      isCurrent = false
    }
  }, [filters, institutionId, page, revision])

  function updateDraftFilter(event) {
    const { name, value } = event.target
    setDraftFilters((current) => ({ ...current, [name]: value }))
  }

  function applyFilters(event) {
    event.preventDefault()
    setFilterError('')
    const nextFilters = { ...draftFilters }
    const hasAvailabilityStart = Boolean(nextFilters.available_from)
    const hasAvailabilityEnd = Boolean(nextFilters.available_to)

    if (hasAvailabilityStart !== hasAvailabilityEnd) {
      setFilterError('Enter both the start and end times to filter by availability.')
      return
    }
    if (hasAvailabilityStart) {
      if (!nextFilters.campus_id) {
        setFilterError('Choose a campus before checking availability so UniSpace can use its local time.')
        return
      }
      if (!availabilityTimezone) {
        setFilterError('Set a timezone for this campus before checking availability.')
        return
      }
      try {
        nextFilters.available_from = campusLocalInputToIso(nextFilters.available_from, availabilityTimezone)
        nextFilters.available_to = campusLocalInputToIso(nextFilters.available_to, availabilityTimezone)
      } catch (error) {
        setFilterError(error.message)
        return
      }
      if (new Date(nextFilters.available_to) <= new Date(nextFilters.available_from)) {
        setFilterError('The end time must be after the start time.')
        return
      }
    }
    setPage(1)
    setFilters(nextFilters)
  }

  function clearFilters() {
    setDraftFilters(defaultFilters)
    setFilters(defaultFilters)
    setFilterError('')
    setPage(1)
  }

  async function updateResourceStatus(resource) {
    const action = resource.status === 'active' ? 'deactivate' : 'activate'
    setStatusError('')
    setStatusMessage('')
    try {
      await api.post(`resources/${resource.id}/${action}/`)
      setStatusMessage(`Resource ${action}d.`)
      setRevision((current) => current + 1)
    } catch (error) {
      setStatusError(getErrorMessage(error))
    }
  }

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize))

  return (
    <div className="resource-browser">
      <div className="resource-page-intro">
        <p className="wayfinding-kicker">Campus directory</p>
        <h1>{canManage ? 'Campus resources' : 'Find a space'}</h1>
        <p className="content-intro">
          Search rooms, labs, and shared equipment by place, capacity, and time.
        </p>
      </div>

      {!institutionId && (
        <p className="notice">Select an active institution to view its resources.</p>
      )}

      {catalogError && <p className="notice error-notice" role="alert">{catalogError}</p>}
      {catalogLoading && <p className="loading-message">Loading campus and resource filters…</p>}

      <form className="resource-filters" onSubmit={applyFilters}>
        <div className="resource-finder-heading">
          <h2>Where and when?</h2>
          <p>Start with a campus and time. Add details only if you need them.</p>
        </div>
        <label className="filter-search">
          Search
          <input
            name="search"
            onChange={updateDraftFilter}
            placeholder="Name, building, or campus"
            value={draftFilters.search}
          />
        </label>
        <label>
          Campus
          <select
            name="campus_id"
            onChange={updateDraftFilter}
            value={draftFilters.campus_id}
          >
            <option value="">All campuses</option>
            {catalogs.campuses.map((campus) => (
              <option key={campus.id} value={campus.id}>{campus.name}</option>
            ))}
          </select>
        </label>
        <label className="resource-availability-field">
          Available from · campus time
          <input
            disabled={!availabilityTimezone}
            name="available_from"
            onChange={updateDraftFilter}
            type="datetime-local"
            value={draftFilters.available_from}
          />
        </label>
        <label className="resource-availability-field">
          Available to · campus time
          <input
            disabled={!availabilityTimezone}
            name="available_to"
            onChange={updateDraftFilter}
            type="datetime-local"
            value={draftFilters.available_to}
          />
        </label>
        {availabilityCampus && !availabilityTimezone && (
          <div className="resource-timezone-notice" role="status">
            <span><strong>{availabilityCampus.name} needs a timezone.</strong> Availability search and bookings use campus local time. Ask an Institution Admin to set it in Institution settings.</span>
            {isAdmin && onOpenInstitutionSettings && (
              <button className="text-button" onClick={onOpenInstitutionSettings} type="button">Set campus timezone</button>
            )}
          </div>
        )}
        <details className="resource-more-filters">
          <summary>More filters</summary>
          <div className="resource-more-filter-grid">
        <label>
          Building
          <select
            name="building_id"
            onChange={updateDraftFilter}
            value={draftFilters.building_id}
          >
            <option value="">All buildings</option>
            {catalogs.buildings.map((building) => (
              <option key={building.id} value={building.id}>{building.name}</option>
            ))}
          </select>
        </label>
        <label>
          Resource type
          <select
            name="resource_type_id"
            onChange={updateDraftFilter}
            value={draftFilters.resource_type_id}
          >
            <option value="">All types</option>
            {catalogs.resourceTypes
              .filter((type) => type.is_active)
              .map((type) => (
                <option key={type.id} value={type.id}>{type.name}</option>
              ))}
          </select>
        </label>
        <label>
          Feature
          <select
            name="feature_id"
            onChange={updateDraftFilter}
            value={draftFilters.feature_id}
          >
            <option value="">Any feature</option>
            {catalogs.features.map((feature) => (
              <option key={feature.id} value={feature.id}>{feature.name}</option>
            ))}
          </select>
        </label>
        <label>
          Minimum capacity
          <input
            min="0"
            name="capacity_min"
            onChange={updateDraftFilter}
            type="number"
            value={draftFilters.capacity_min}
          />
        </label>
        <label>
          Maximum capacity
          <input
            min="0"
            name="capacity_max"
            onChange={updateDraftFilter}
            type="number"
            value={draftFilters.capacity_max}
          />
        </label>
        {canManage && (
          <label>
            Status
            <select
              name="status"
              onChange={updateDraftFilter}
              value={draftFilters.status}
            >
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
        )}
          </div>
        </details>
        <div className="filter-actions">
          <button className="secondary-button" type="submit">Apply filters</button>
          <button className="text-button" onClick={clearFilters} type="button">
            Clear
          </button>
        </div>
        {availabilityTimezone && (draftFilters.available_from || draftFilters.available_to) && (
          <p className="form-text resource-availability-note">
            Availability is a point-in-time result. Booking requests are checked again at submission and approval.
          </p>
        )}
      </form>

      {filterError && <p className="notice error-notice" role="alert">{filterError}</p>}
      {resourceError && <p className="notice error-notice" role="alert">{resourceError}</p>}
      {statusError && <p className="notice error-notice" role="alert">{statusError}</p>}
      {statusMessage && <p className="notice success-notice" role="status">{statusMessage}</p>}
      {resourceLoading && <p className="loading-message">Loading resources…</p>}

      {!resourceLoading && !resourceError && resources.length > 0 && (
        <div className="resource-results-heading">
          <div>
            <h2>Spaces to consider</h2>
            <p>{totalCount} {totalCount === 1 ? 'space' : 'spaces'} match your search</p>
          </div>
          {filters.available_from && (
            <span className="resource-results-time">Availability checked for this time</span>
          )}
        </div>
      )}

      {!resourceLoading && !resourceError && resources.length === 0 && (
        <p className="notice">No resources match these filters.</p>
      )}

      <div className="resource-grid" aria-live="polite">
        {resources.map((resource) => (
          <article className="resource-card" key={resource.id}>
            <div className="resource-card-heading">
              <span className="resource-type">{resource.resource_type.name}</span>
              {filters.available_from && (
                <span className="status-pill status-active">Available for selected time</span>
              )}
              {canManage && (
                <span className={`status-pill status-${resource.status}`}>
                  {resource.status}
                </span>
              )}
            </div>
            <h2>{resource.name}</h2>
            <p className="resource-location">
              {resource.building.name} · {resource.building.campus.name}
            </p>
            {resource.description && <p>{resource.description}</p>}
            <div className="resource-details">
              <span>
                {resource.capacity == null ? 'Capacity not specified' : `Capacity ${resource.capacity}`}
              </span>
              {resource.features.map((feature) => (
                <span className="feature-chip" key={feature.id}>{feature.name}</span>
              ))}
            </div>
            {canManage && (
              <button
                className="text-button resource-status-button"
                onClick={() => updateResourceStatus(resource)}
                type="button"
              >
                {resource.status === 'active' ? 'Deactivate resource' : 'Activate resource'}
              </button>
            )}
          </article>
        ))}
      </div>

      {totalCount > pageSize && (
        <nav className="pagination" aria-label="Resource pages">
          <button
            className="secondary-button"
            disabled={page <= 1 || resourceLoading}
            onClick={() => setPage((current) => current - 1)}
            type="button"
          >
            Previous
          </button>
          <span>Page {page} of {totalPages}</span>
          <button
            className="secondary-button"
            disabled={page >= totalPages || resourceLoading}
            onClick={() => setPage((current) => current + 1)}
            type="button"
          >
            Next
          </button>
        </nav>
      )}
      {canManage && institutionId && (
        <section className="resource-management-section" aria-label="Manage campus resources">
          <ResourceManagementPanel
            {...catalogs}
            onChanged={() => setRevision((current) => current + 1)}
            role={role}
          />
        </section>
      )}
    </div>
  )
}
