import { useEffect, useMemo, useState } from 'react'
import api from '../api/client.js'
import { canManageCampusResources } from '../auth/roles.js'
import AccessNotice from '../shell/AccessNotice.jsx'

const defaultFilters = {
  start: '',
  end: '',
  campus_id: '',
  building_id: '',
  resource_type_id: '',
  ordering: '-booked_hours',
  limit: '10',
}

function getResults(data) {
  return data.results ?? data
}

async function getAll(endpoint) {
  let response = await api.get(endpoint)
  const items = []
  while (response) {
    const data = response.data
    items.push(...getResults(data))
    response = data.next ? await api.get(data.next) : null
  }
  return items
}

function errorMessage(error) {
  const data = error.response?.data
  if (!data) return 'Could not reach UniSpace. Check that the backend is running.'
  if (data.code === 'campus_timezone_not_configured') {
    return 'Peak periods are unavailable because a campus in this report has no configured timezone. Filter to a campus with its timezone set, or contact your institution admin.'
  }
  if (typeof data.detail === 'string') return data.detail
  const details = data.detail && typeof data.detail === 'object' ? data.detail : data
  const messages = Object.entries(details)
    .filter(([key]) => key !== 'code')
    .flatMap(([field, value]) => (Array.isArray(value) ? value : [value])
      .filter((item) => typeof item === 'string')
      .map((item) => field === 'detail' ? item : `${field}: ${item}`))
  return messages.length ? messages.join(' ') : 'Could not load analytics. Please try again.'
}

function localDateTimeToIso(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toISOString()
}

function formatWindow(value) {
  if (!value) return 'Unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit', timeZoneName: 'short',
  }).format(date)
}

function Metric({ label, value, suffix = '' }) {
  return (
    <div className="analytics-metric">
      <span>{label}</span>
      <strong>{value}{suffix}</strong>
    </div>
  )
}

export default function AnalyticsWorkspace({ institutionId, role }) {
  const canView = canManageCampusResources(role)
  const [catalogs, setCatalogs] = useState({ campuses: [], buildings: [], resourceTypes: [] })
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')
  const [catalogRevision, setCatalogRevision] = useState(0)
  const [draftFilters, setDraftFilters] = useState(defaultFilters)
  const [filters, setFilters] = useState(defaultFilters)
  const [filterError, setFilterError] = useState('')
  const [reports, setReports] = useState(null)
  const [reportLoading, setReportLoading] = useState(true)
  const [reportError, setReportError] = useState('')
  const [reportRevision, setReportRevision] = useState(0)

  const buildings = useMemo(() => {
    if (!draftFilters.campus_id) return catalogs.buildings
    return catalogs.buildings.filter(
      (building) => String(building.campus_id ?? building.campus?.id) === draftFilters.campus_id,
    )
  }, [catalogs.buildings, draftFilters.campus_id])

  useEffect(() => {
    if (!institutionId || !canView) return undefined
    let current = true
    Promise.all([
      getAll('campuses/'),
      getAll('buildings/'),
      getAll('resource-types/'),
    ]).then(([campuses, buildingRows, resourceTypes]) => {
      if (!current) return
      setCatalogs({ campuses, buildings: buildingRows, resourceTypes })
      setCatalogError('')
      setCatalogLoading(false)
    }).catch((error) => {
      if (!current) return
      setCatalogError(errorMessage(error))
      setCatalogLoading(false)
    })
    return () => { current = false }
  }, [canView, catalogRevision, institutionId])

  useEffect(() => {
    if (!institutionId || !canView) return undefined
    let current = true
    const params = {}
    for (const field of ['start', 'end', 'campus_id', 'building_id', 'resource_type_id']) {
      if (filters[field]) {
        params[field] = field === 'start' || field === 'end'
          ? localDateTimeToIso(filters[field])
          : filters[field]
      }
    }
    Promise.all([
      api.get('analytics/overview/', { params }),
      api.get('analytics/resources/', {
        params: { ...params, ordering: filters.ordering, limit: filters.limit },
      }),
      api.get('analytics/peak-periods/', { params }),
      api.get('analytics/campuses/', { params }),
    ]).then(([overview, resources, peakPeriods, campuses]) => {
      if (!current) return
      setReports({
        overview: overview.data,
        resources: getResults(resources.data),
        peakPeriods: peakPeriods.data,
        campuses: getResults(campuses.data),
      })
      setReportError('')
      setReportLoading(false)
    }).catch((error) => {
      if (!current) return
      setReportError(errorMessage(error))
      setReportLoading(false)
    })
    return () => { current = false }
  }, [canView, filters, institutionId, reportRevision])

  function updateDraft(event) {
    const { name, value } = event.target
    setDraftFilters((current) => ({
      ...current,
      [name]: value,
      ...(name === 'campus_id' ? { building_id: '' } : {}),
    }))
  }

  function applyFilters(event) {
    event.preventDefault()
    setFilterError('')
    if (draftFilters.start && !localDateTimeToIso(draftFilters.start)) {
      setFilterError('Enter a valid reporting window start.')
      return
    }
    if (draftFilters.end && !localDateTimeToIso(draftFilters.end)) {
      setFilterError('Enter a valid reporting window end.')
      return
    }
    if (draftFilters.start && draftFilters.end &&
      new Date(draftFilters.start) >= new Date(draftFilters.end)) {
      setFilterError('The reporting window end must be after its start.')
      return
    }
    setReportLoading(true)
    setReportError('')
    setFilters({ ...draftFilters })
  }

  function toLocalInput(date) {
    const pad = (value) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
  }

  function applyPreset(days) {
    const end = new Date()
    const start = new Date(end.getTime() - days * 24 * 60 * 60 * 1000)
    setDraftFilters((current) => ({ ...current, start: toLocalInput(start), end: toLocalInput(end) }))
    setFilterError('')
  }

  function clearFilters() {
    setDraftFilters(defaultFilters)
    setFilters(defaultFilters)
    setFilterError('')
    setReportLoading(true)
    setReportError('')
    setReportRevision((value) => value + 1)
  }

  function retry() {
    if (catalogError) {
      setCatalogLoading(true)
      setCatalogError('')
      setCatalogRevision((value) => value + 1)
    }
    if (reportError) {
      setReportLoading(true)
      setReportError('')
      setReportRevision((value) => value + 1)
    }
  }

  if (!canView) {
    return (
      <AccessNotice
        eyebrow="Reports"
        message="Reporting is available to Institution Admins and Campus Managers."
        title="Reporting access restricted"
      />
    )
  }

  if (!institutionId) {
    return (
      <section className="analytics-workspace" aria-labelledby="analytics-title">
        <p className="eyebrow">Reports</p>
        <h1 id="analytics-title">Select an institution</h1>
        <p className="notice">Choose an active institution to view its reports.</p>
      </section>
    )
  }

  return (
    <section className="analytics-workspace" aria-labelledby="analytics-title">
      <p className="eyebrow">Institution activity · Reports</p>
      <h1 id="analytics-title">Analytics</h1>
      <p className="content-intro">
        Booking activity in your authorised reporting scope. Campus Manager reports follow assigned-campus scope.
      </p>

      {filterError && <p className="alert alert-warning" role="alert">{filterError}</p>}
      {(catalogError || reportError) && (
        <div className="alert alert-danger" role="alert">
          <p className="mb-2">{catalogError || reportError}</p>
          <button className="btn btn-outline-danger btn-sm" disabled={catalogLoading || reportLoading} onClick={retry} type="button">
            Try again
          </button>
        </div>
      )}

      <form className="analytics-filters" onSubmit={applyFilters}>
        <p className="analytics-filter-heading">Report filters</p>
        <div className="analytics-filter-grid">
          <label>
            Window start <span>(campus-local time)</span>
            <input className="form-control" name="start" onChange={updateDraft} type="datetime-local" value={draftFilters.start} />
          </label>
          <label>
            Window end <span>(campus-local time)</span>
            <input className="form-control" name="end" onChange={updateDraft} type="datetime-local" value={draftFilters.end} />
          </label>
          <label>
            Campus
            <select className="form-select" name="campus_id" onChange={updateDraft} value={draftFilters.campus_id}>
              <option value="">All authorised campuses</option>
              {catalogs.campuses.map((campus) => <option key={campus.id} value={campus.id}>{campus.name}</option>)}
            </select>
          </label>
          <label>
            Building
            <select className="form-select" name="building_id" onChange={updateDraft} value={draftFilters.building_id}>
              <option value="">All authorised buildings</option>
              {buildings.map((building) => <option key={building.id} value={building.id}>{building.name}</option>)}
            </select>
          </label>
          <label>
            Resource type
            <select className="form-select" name="resource_type_id" onChange={updateDraft} value={draftFilters.resource_type_id}>
              <option value="">All resource types</option>
              {catalogs.resourceTypes.map((type) => <option key={type.id} value={type.id}>{type.name}</option>)}
            </select>
          </label>
          <label>
            Resource ranking
            <select className="form-select" name="ordering" onChange={updateDraft} value={draftFilters.ordering}>
              <option value="-booked_hours">Most booked hours</option>
              <option value="booked_hours">Fewest booked hours</option>
              <option value="resource_name">Resource name A–Z</option>
              <option value="-resource_name">Resource name Z–A</option>
            </select>
          </label>
          <label>
            Show resources
            <select className="form-select" name="limit" onChange={updateDraft} value={draftFilters.limit}>
              <option value="10">Top 10</option>
              <option value="25">Top 25</option>
              <option value="50">Top 50</option>
            </select>
          </label>
        </div>
        <div className="analytics-filter-actions">
          <button className="btn btn-outline-secondary" onClick={() => applyPreset(7)} type="button">Last 7 days</button>
          <button className="btn btn-outline-secondary" onClick={() => applyPreset(30)} type="button">Last 30 days</button>
          <button className="btn btn-primary" disabled={reportLoading} type="submit">Apply filters</button>
          <button className="btn btn-outline-secondary" onClick={clearFilters} type="button">Clear filters</button>
        </div>
        {catalogLoading && <p className="form-text mb-0" role="status">Loading authorised filter options…</p>}
      </form>

      {reportLoading && <p className="loading-message" role="status">Loading analytics reports…</p>}
      {!reportLoading && !reportError && reports && (
        <>
          <section className="analytics-report-section" aria-labelledby="analytics-overview-title">
            <div className="analytics-section-heading">
              <div>
                <p className="eyebrow mb-1">Summary</p>
                <h2 id="analytics-overview-title">Booking activity</h2>
              </div>
              <p className="analytics-window">
                {formatWindow(reports.overview.window.start)} – {formatWindow(reports.overview.window.end)}
              </p>
            </div>
            <div className="analytics-metrics">
              <Metric label="Active resources" value={reports.overview.active_resources} />
              <Metric label="Approved bookings" value={reports.overview.approved_bookings} />
              <Metric label="Booked hours" value={reports.overview.booked_hours} />
              <Metric label="Pending demand" value={reports.overview.pending_demand} />
            </div>
            <p className="analytics-deferred-note">
              Utilisation percentage not available. UniSpace does not have opening-hour calendars to define available hours.
            </p>
          </section>

          <div className="analytics-report-grid">
            <section className="analytics-report-section" aria-labelledby="analytics-resources-title">
              <div className="analytics-section-heading">
                <div><p className="eyebrow mb-1">Ranked usage</p><h2 id="analytics-resources-title">Resource activity</h2></div>
                <span>{reports.resources.length} shown</span>
              </div>
              {reports.resources.length ? (
                <div className="table-responsive">
                  <table className="table analytics-table">
                    <thead><tr><th scope="col">Resource</th><th scope="col">Campus</th><th scope="col">Type</th><th scope="col">Approved bookings</th><th scope="col">Booked hours</th></tr></thead>
                    <tbody>{reports.resources.map((row) => (
                      <tr key={row.resource_id}>
                        <th scope="row">{row.resource_name}</th><td>{row.campus_name}</td><td>{row.resource_type_name}</td>
                        <td>{row.approved_bookings}</td><td>{row.booked_hours}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : <p className="notice analytics-empty">No active resources match these filters.</p>}
            </section>

            <section className="analytics-report-section" aria-labelledby="analytics-campuses-title">
              <div className="analytics-section-heading">
                <div><p className="eyebrow mb-1">By location</p><h2 id="analytics-campuses-title">Campus activity</h2></div>
              </div>
              {reports.campuses.length ? (
                <div className="table-responsive">
                  <table className="table analytics-table">
                    <thead><tr><th scope="col">Campus</th><th scope="col">Approved bookings</th><th scope="col">Booked hours</th></tr></thead>
                    <tbody>{reports.campuses.map((row) => (
                      <tr key={row.campus_id}><th scope="row">{row.campus_name}</th><td>{row.approved_bookings}</td><td>{row.booked_hours}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : <p className="notice analytics-empty">No campus activity is available for this filter.</p>}
            </section>

            <section className="analytics-report-section analytics-peak-section" aria-labelledby="analytics-peak-title">
              <div className="analytics-section-heading">
                <div><p className="eyebrow mb-1">Weekly pattern</p><h2 id="analytics-peak-title">Peak booking periods</h2></div>
                <span>Campus-local time</span>
              </div>
              {reports.peakPeriods.peak ? (
                <p className="analytics-peak-callout">
                  Busiest period: <strong>{reports.peakPeriods.peak.weekday_name}, {String(reports.peakPeriods.peak.hour).padStart(2, '0')}:00</strong>
                  {' '}· {reports.peakPeriods.peak.booked_hours} booked hours
                </p>
              ) : <p className="notice analytics-empty">No approved bookings fall in this reporting window.</p>}
              {reports.peakPeriods.results.length > 0 && (
                <div className="table-responsive">
                  <table className="table analytics-table">
                    <thead><tr><th scope="col">Weekday</th><th scope="col">Campus-local hour</th><th scope="col">Booked hours</th></tr></thead>
                    <tbody>{reports.peakPeriods.results.map((row) => (
                      <tr key={`${row.weekday}-${row.hour}`}><th scope="row">{row.weekday_name}</th><td>{String(row.hour).padStart(2, '0')}:00</td><td>{row.booked_hours}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
              {reports.peakPeriods.results.length > 0 && (
                <div className="analytics-heatmap" aria-label="Peak booking heatmap" role="img">
                  {Array.from({ length: 7 }, (_, weekday) => (
                    <div className="analytics-heatmap-row" key={weekday}>
                      <span className="analytics-heatmap-label">
                        {reports.peakPeriods.results.find((row) => row.weekday === weekday)?.weekday_name
                          ?? ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][weekday]}
                      </span>
                      {Array.from({ length: 24 }, (_, hour) => {
                        const value = reports.peakPeriods.results.find(
                          (row) => row.weekday === weekday && row.hour === hour,
                        )?.booked_hours ?? 0
                        const max = Math.max(...reports.peakPeriods.results.map((row) => row.booked_hours), 1)
                        const intensity = Math.round((value / max) * 100)
                        return (
                          <span
                            className="analytics-heatmap-cell"
                            key={hour}
                            style={{ opacity: value ? 0.25 + intensity / 133 : 0.08 }}
                            title={`${value} booked hours`}
                          />
                        )
                      })}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </section>
  )
}
