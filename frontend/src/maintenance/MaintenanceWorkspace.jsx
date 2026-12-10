import { useEffect, useMemo, useState } from 'react'
import api from '../api/client.js'
import {
  campusDateBoundaryToIso,
  formatCampusDateTime,
} from '../utils/campusTime.js'
import MaintenanceDetailPanel from './MaintenanceDetailPanel.jsx'
import { parseMaintenanceError } from './maintenanceErrors.js'
import MaintenanceForm from './MaintenanceForm.jsx'

const pageSize = 20

const statusLabels = {
  scheduled: 'Scheduled',
  in_progress: 'In progress',
  completed: 'Completed',
  cancelled: 'Cancelled',
}

const defaultFilters = {
  campus_id: '',
  resource_id: '',
  status: '',
  date_from: '',
  date_to: '',
}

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

export default function MaintenanceWorkspace({
  initialParams = {},
  institutionId,
  role,
}) {
  const canManage = role === 'institution_admin' || role === 'campus_manager'
  const [catalogs, setCatalogs] = useState({
    campuses: [],
    buildings: [],
    resources: [],
  })
  const [catalogError, setCatalogError] = useState('')
  const [catalogLoading, setCatalogLoading] = useState(true)

  const initialFilters = {
    ...defaultFilters,
    campus_id: initialParams.campus_id ?? '',
    status: initialParams.status ?? '',
  }
  const [draftFilters, setDraftFilters] = useState(initialFilters)
  const [filters, setFilters] = useState(initialFilters)
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)

  const [records, setRecords] = useState([])
  const [totalCount, setTotalCount] = useState(0)
  const [listError, setListError] = useState('')
  const [listLoading, setListLoading] = useState(true)

  const [selectedId, setSelectedId] = useState(initialParams.record ?? initialParams.booking ?? null)
  const [detailRecord, setDetailRecord] = useState(null)
  const [detailError, setDetailError] = useState('')
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailRevision, setDetailRevision] = useState(0)

  const campusesById = useMemo(
    () => new Map(catalogs.campuses.map((campus) => [campus.id, campus])),
    [catalogs.campuses],
  )
  const buildingsById = useMemo(
    () => new Map(catalogs.buildings.map((building) => [building.id, building])),
    [catalogs.buildings],
  )
  const resourcesById = useMemo(
    () => new Map(catalogs.resources.map((resource) => [resource.id, resource])),
    [catalogs.resources],
  )

  useEffect(() => {
    if (!institutionId || !canManage) {
      return undefined
    }

    let isCurrent = true
    Promise.all([
      getAll('campuses/'),
      getAll('buildings/'),
      getAll('resources/'),
    ])
      .then(([campuses, buildings, resources]) => {
        if (!isCurrent) return
        setCatalogs({ campuses, buildings, resources })
        setCatalogError('')
        setCatalogLoading(false)
      })
      .catch((requestError) => {
        if (!isCurrent) return
        setCatalogError(parseMaintenanceError(requestError).message)
        setCatalogLoading(false)
      })

    return () => {
      isCurrent = false
    }
  }, [canManage, institutionId, revision])

  useEffect(() => {
    if (!institutionId || !canManage) {
      return undefined
    }

    let isCurrent = true
    const params = { page }
    if (filters.campus_id) params.campus_id = filters.campus_id
    if (filters.resource_id) params.resource_id = filters.resource_id
    if (filters.status) params.status = filters.status

    const filterCampus = filters.campus_id
      ? catalogs.campuses.find((campus) => campus.id === filters.campus_id)
      : null
    const filterTimeZone = filterCampus?.timezone || ''

    if (filters.date_from) {
      params.start_from = campusDateBoundaryToIso(
        filters.date_from,
        false,
        filterTimeZone,
      )
    }
    if (filters.date_to) {
      params.end_to = campusDateBoundaryToIso(
        filters.date_to,
        true,
        filterTimeZone,
      )
    }

    api
      .get('maintenance/', { params })
      .then(({ data }) => {
        if (!isCurrent) return
        const items = data.results ?? data
        setRecords(items)
        setTotalCount(data.count ?? items.length)
        setListError('')
        setListLoading(false)
      })
      .catch((requestError) => {
        if (!isCurrent) return
        setListError(parseMaintenanceError(requestError).message)
        setListLoading(false)
      })

    return () => {
      isCurrent = false
    }
  }, [canManage, catalogs.campuses, filters, institutionId, page, revision])

  useEffect(() => {
    if (!institutionId || !canManage || !selectedId) {
      return undefined
    }

    let isCurrent = true
    api
      .get(`maintenance/${selectedId}/`)
      .then(({ data }) => {
        if (!isCurrent) return
        setDetailRecord(data)
        setDetailError('')
        setDetailLoading(false)
      })
      .catch((requestError) => {
        if (!isCurrent) return
        setDetailError(parseMaintenanceError(requestError).message)
        setDetailLoading(false)
      })

    return () => {
      isCurrent = false
    }
  }, [canManage, detailRevision, institutionId, selectedId])

  if (!canManage) {
    return (
      <section className="maintenance-workspace">
        <p className="eyebrow">Maintenance</p>
        <h1>Maintenance access restricted</h1>
        <div className="alert alert-warning" role="alert">
          Only Institution Admins and assigned Campus Managers can view or manage
          resource maintenance.
        </div>
      </section>
    )
  }

  function getResourceMeta(resourceId) {
    const resource = resourcesById.get(resourceId)
    const building = resource ? buildingsById.get(resource.building_id) : null
    const campus = building ? campusesById.get(building.campus_id) : null
    return {
      resourceName: resource?.name ?? '',
      buildingName: building?.name ?? '',
      campusName: campus?.name ?? '',
      campusTimezone: campus?.timezone ?? '',
    }
  }

  function applyFilters(event) {
    event.preventDefault()
    setPage(1)
    setListLoading(true)
    setFilters({ ...draftFilters })
  }

  function clearFilters() {
    setDraftFilters(defaultFilters)
    setFilters(defaultFilters)
    setPage(1)
    setListLoading(true)
  }

  function retryLoad() {
    setCatalogError('')
    setListError('')
    setCatalogLoading(true)
    setListLoading(true)
    setRevision((current) => current + 1)
  }

  function handleCreated(createdRecord) {
    setSelectedId(createdRecord.id)
    setDetailRecord(createdRecord)
    setDetailError('')
    setListLoading(true)
    setRevision((current) => current + 1)
  }

  function handleActionSuccess(updatedRecord) {
    setDetailRecord(updatedRecord)
    setDetailError('')
    setListLoading(true)
    setRevision((current) => current + 1)
  }

  function selectRecord(recordId) {
    setSelectedId(recordId)
    setDetailError('')
    setDetailLoading(true)
    setDetailRevision((current) => current + 1)
  }

  const filterableResources = draftFilters.campus_id
    ? catalogs.resources.filter((resource) => {
        const building = buildingsById.get(resource.building_id)
        return building?.campus_id === draftFilters.campus_id
      })
    : catalogs.resources

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize))

  return (
    <div className="maintenance-workspace">
      <p className="eyebrow">Operations</p>
      <h1>Maintenance</h1>
      <p className="content-intro">
        Schedule, reschedule, and track resource maintenance across your
        authorized campuses.
      </p>

      {catalogError && (
        <div className="alert alert-danger d-flex justify-content-between align-items-center" role="alert">
          <span>{catalogError}</span>
          <button
            className="btn btn-outline-danger btn-sm"
            onClick={retryLoad}
            type="button"
          >
            Retry
          </button>
        </div>
      )}

      {!catalogLoading && !catalogError && (
        <MaintenanceForm
          buildingsById={buildingsById}
          campusesById={campusesById}
          onCreated={handleCreated}
          resources={catalogs.resources}
        />
      )}

      <form
        aria-label="Filter maintenance records"
        className="maintenance-filters"
        onSubmit={applyFilters}
      >
        <label htmlFor="filter-campus">
          Campus
          <select
            className="form-select"
            id="filter-campus"
            name="campus_id"
            onChange={(event) => {
              const nextCampusId = event.target.value
              setDraftFilters((current) => ({
                ...current,
                campus_id: nextCampusId,
                resource_id: '',
              }))
            }}
            value={draftFilters.campus_id}
          >
            <option value="">All authorized campuses</option>
            {catalogs.campuses.map((campus) => (
              <option key={campus.id} value={campus.id}>
                {campus.name}
              </option>
            ))}
          </select>
        </label>

        <label htmlFor="filter-resource">
          Resource
          <select
            className="form-select"
            id="filter-resource"
            name="resource_id"
            onChange={(event) =>
              setDraftFilters((current) => ({
                ...current,
                resource_id: event.target.value,
              }))
            }
            value={draftFilters.resource_id}
          >
            <option value="">All resources</option>
            {filterableResources.map((resource) => (
              <option key={resource.id} value={resource.id}>
                {resource.name}
              </option>
            ))}
          </select>
        </label>

        <label htmlFor="filter-status">
          Status
          <select
            className="form-select"
            id="filter-status"
            name="status"
            onChange={(event) =>
              setDraftFilters((current) => ({
                ...current,
                status: event.target.value,
              }))
            }
            value={draftFilters.status}
          >
            <option value="">All statuses</option>
            <option value="scheduled">Scheduled</option>
            <option value="in_progress">In progress</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </label>

        <label htmlFor="filter-date-from">
          From date
          <input
            className="form-control"
            id="filter-date-from"
            name="date_from"
            onChange={(event) =>
              setDraftFilters((current) => ({
                ...current,
                date_from: event.target.value,
              }))
            }
            type="date"
            value={draftFilters.date_from}
          />
        </label>

        <label htmlFor="filter-date-to">
          To date
          <input
            className="form-control"
            id="filter-date-to"
            name="date_to"
            onChange={(event) =>
              setDraftFilters((current) => ({
                ...current,
                date_to: event.target.value,
              }))
            }
            type="date"
            value={draftFilters.date_to}
          />
        </label>

        <div className="d-flex align-items-end gap-2">
          <button className="btn btn-primary btn-sm" type="submit">
            Apply filters
          </button>
          <button
            className="btn btn-outline-secondary btn-sm"
            onClick={clearFilters}
            type="button"
          >
            Clear
          </button>
        </div>
      </form>

      <div className="maintenance-layout">
        <section aria-label="Maintenance schedule list">
          {listError && (
            <div className="alert alert-danger d-flex justify-content-between align-items-center" role="alert">
              <span>{listError}</span>
              <button
                className="btn btn-outline-danger btn-sm"
                onClick={retryLoad}
                type="button"
              >
                Retry
              </button>
            </div>
          )}

          {listLoading ? (
            <div className="card">
              <div className="card-body text-body-secondary">
                Loading maintenance records…
              </div>
            </div>
          ) : !listError && records.length === 0 ? (
            <div className="card">
              <div className="card-body text-body-secondary">
                No maintenance records match the current filters.
              </div>
            </div>
          ) : (
            <>
              <ul className="maintenance-list">
                {records.map((record) => {
                  const meta = getResourceMeta(record.resource_id)
                  const campusTimezone =
                    record.campus_timezone || meta.campusTimezone
                  const resourceName =
                    record.resource_name || meta.resourceName || record.resource_id
                  const location = [
                    record.building_name || meta.buildingName,
                    record.campus_name || meta.campusName,
                  ]
                    .filter(Boolean)
                    .join(' · ')
                  const creator =
                    record.created_by_name ||
                    record.created_by_email ||
                    record.created_by_id
                  const isSelected = selectedId === record.id

                  return (
                    <li
                      className={`maintenance-record-card${isSelected ? ' is-selected' : ''}`}
                      key={record.id}
                    >
                      <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
                        <div>
                          <h2 className="h6 mb-0">{resourceName}</h2>
                          {location && (
                            <p className="text-body-secondary small mb-0">
                              {location}
                            </p>
                          )}
                        </div>
                        <span
                          className={`maintenance-status-badge maintenance-status-${record.status}`}
                        >
                          {statusLabels[record.status] ?? record.status}
                        </span>
                      </div>

                      <p className="small mb-2">{record.issue}</p>

                      <div className="small text-body-secondary mb-2">
                        <div>
                          {formatCampusDateTime(record.start_at, campusTimezone)} —{' '}
                          {formatCampusDateTime(record.end_at, campusTimezone)}
                        </div>
                        {creator && <div>Scheduled by {creator}</div>}
                      </div>

                      <button
                        aria-pressed={isSelected}
                        className="btn btn-outline-primary btn-sm"
                        onClick={() => selectRecord(record.id)}
                        type="button"
                      >
                        {isSelected ? 'Selected' : 'View details'}
                      </button>
                    </li>
                  )
                })}
              </ul>

              {totalPages > 1 && (
                <nav
                  aria-label="Maintenance pagination"
                  className="d-flex justify-content-between align-items-center mt-3"
                >
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page <= 1}
                    onClick={() => {
                      setListLoading(true)
                      setPage((current) => current - 1)
                    }}
                    type="button"
                  >
                    Previous
                  </button>
                  <span className="small text-body-secondary">
                    Page {page} of {totalPages} ({totalCount} total)
                  </span>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page >= totalPages}
                    onClick={() => {
                      setListLoading(true)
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

        <MaintenanceDetailPanel
          canManage={canManage}
          errorMessage={detailError}
          isLoading={detailLoading}
          key={detailRecord?.id ?? selectedId ?? 'empty'}
          onActionSuccess={handleActionSuccess}
          onRetry={() => selectRecord(selectedId)}
          record={detailRecord}
          resourceMeta={detailRecord ? getResourceMeta(detailRecord.resource_id) : null}
        />
      </div>
    </div>
  )
}
