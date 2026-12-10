import { useEffect, useMemo, useRef, useState } from 'react'
import api from '../api/client.js'
import { canManageCampusResources, canManageInstitutionCatalog } from '../auth/roles.js'
import { campusLocalInputToIso, hasConfiguredTimezone } from '../utils/campusTime.js'
import { buildResourceCsv } from './csv.js'
import { buildResourceRoute, readResourceRoute, resourceOrderings } from './resourceRoute.js'
import CatalogPanel from './CatalogPanel.jsx'
import HierarchyPanel from './HierarchyPanel.jsx'
import ResourceDetailDrawer from './ResourceDetailDrawer.jsx'
import ResourceForm from './ResourceForm.jsx'
import { resourceErrorMessage } from './errors.js'

const pageSize = 20
const maxAvailabilityDays = 7

const emptyCatalogs = { campuses: [], buildings: [], resourceTypes: [], features: [] }

const defaultFilters = {
  search: '',
  campus_id: '',
  building_id: '',
  resource_type_id: '',
  feature_id: '',
  capacity_min: '',
  capacity_max: '',
  status: '',
  available_from: '',
  available_to: '',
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

// The tabs follow the backend permissions: campus and building management
// belongs to Institution Admins and Campus Managers, and the type/feature
// catalog belongs to Institution Admins only.
const tabs = [
  { id: 'resources', label: 'Resources and availability' },
  { id: 'hierarchy', label: 'Campus and buildings', managerOnly: true },
  { id: 'catalog', label: 'Types and features', adminOnly: true },
]

export default function ResourceBrowser({
  initialParams = {},
  institutionId,
  onOpenInstitutionSettings,
  onOpenMaintenance,
  onRequestBooking,
  onRouteChange,
  role,
}) {
  const canManage = canManageCampusResources(role)
  const isAdmin = canManageInstitutionCatalog(role)
  // The link is read once on mount. Later changes flow the other way: the
  // workspace state is written back to the URL so a copied link reproduces it.
  const [initialRoute] = useState(() => readResourceRoute(initialParams))
  const [routeNotice, setRouteNotice] = useState(
    initialRoute.dropped ? 'Some filters in this link were not valid and have been ignored.' : '',
  )
  const [selectedTab, setSelectedTab] = useState(initialRoute.tab)
  const [catalogState, setCatalogState] = useState({
    institutionId: null,
    revision: -1,
    catalogs: emptyCatalogs,
  })
  const [catalogErrorState, setCatalogErrorState] = useState({ institutionId: null, revision: -1, message: '' })
  const [revision, setRevision] = useState(0)
  const [draftFilters, setDraftFilters] = useState(initialRoute.filters)
  const [filters, setFilters] = useState(initialRoute.filters)
  const [searchText, setSearchText] = useState(initialRoute.filters.search)
  const [ordering, setOrdering] = useState(initialRoute.ordering)
  const [page, setPage] = useState(initialRoute.page)
  const [list, setList] = useState({ key: '', loading: true, error: '', rows: [], count: 0 })
  const [filterError, setFilterError] = useState('')
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [statusBusy, setStatusBusy] = useState(false)
  const [selectedIds, setSelectedIds] = useState([])
  const [bulkBusy, setBulkBusy] = useState(false)
  const [bulkTypeId, setBulkTypeId] = useState('')
  const [isExporting, setIsExporting] = useState(false)
  const [detailId, setDetailId] = useState(initialRoute.resourceId)
  const [formState, setFormState] = useState(null)

  const catalogs = catalogState.institutionId === institutionId
    ? catalogState.catalogs
    : emptyCatalogs
  const catalogLoading = Boolean(
    institutionId &&
    (catalogState.institutionId !== institutionId || catalogState.revision !== revision) &&
    !catalogErrorState.message,
  )
  const catalogError = catalogErrorState.institutionId === institutionId &&
    catalogErrorState.revision === revision
    ? catalogErrorState.message
    : ''

  const availableTabs = tabs.filter(
    (tab) => (!tab.managerOnly || canManage) && (!tab.adminOnly || isAdmin),
  )
  // A remembered or shared link may name a tab this role cannot open.
  const activeTab = availableTabs.some((tab) => tab.id === selectedTab) ? selectedTab : 'resources'

  const campus = catalogs.campuses.find((item) => item.id === draftFilters.campus_id)
  const timezone = hasConfiguredTimezone(campus) ? campus.timezone : ''
  const listKey = JSON.stringify({ institutionId, page, revision, filters, ordering })
  const resources = list.key === listKey ? list.rows : []
  const totalCount = list.key === listKey ? list.count : 0
  const resourceError = list.key === listKey ? list.error : ''
  const resourceLoading = Boolean(institutionId && list.key !== listKey)

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    Promise.all([
      getAll('campuses/'),
      getAll('buildings/'),
      getAll('resource-types/'),
      getAll('resource-features/'),
    ]).then(([campuses, buildings, resourceTypes, features]) => {
      if (!current) return
      setCatalogState({
        institutionId,
        revision,
        catalogs: { campuses, buildings, resourceTypes, features },
      })
      setCatalogErrorState({ institutionId, revision, message: '' })
    }).catch((error) => {
      if (current) {
        setCatalogErrorState({
          institutionId,
          revision,
          message: resourceErrorMessage(error, 'Could not load campus and catalog data.'),
        })
      }
    })
    return () => { current = false }
  }, [institutionId, revision])

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    const params = { page }
    for (const [key, value] of Object.entries(filters)) {
      if (value !== '') params[key] = value
    }
    if (ordering) params.ordering = ordering
    if (!canManage) params.status = 'active'
    api.get('resources/', { params }).then(({ data }) => {
      if (!current) return
      setList({
        key: listKey,
        loading: false,
        error: '',
        rows: data.results ?? data,
        count: data.count ?? (data.results ?? data).length,
      })
    }).catch((error) => {
      if (current) {
        setList({
          key: listKey,
          loading: false,
          error: resourceErrorMessage(error, 'Could not load resources.'),
          rows: [],
          count: 0,
        })
      }
    })
    return () => { current = false }
  }, [canManage, filters, institutionId, listKey, ordering, page])

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => (current.search === searchText ? current : { ...current, search: searchText }))
      setPage(1)
    }, 350)
    return () => clearTimeout(timer)
  }, [searchText])

  const routeSyncRef = useRef(onRouteChange)
  useEffect(() => {
    routeSyncRef.current = onRouteChange
  }, [onRouteChange])
  useEffect(() => {
    routeSyncRef.current?.(buildResourceRoute({
      filters,
      ordering,
      page,
      resourceId: detailId,
      tab: activeTab,
    }))
  }, [activeTab, detailId, filters, ordering, page])

  function updateDraft(event) {
    const { name, value } = event.target
    setDraftFilters((current) => ({
      ...current,
      [name]: value,
      ...(name === 'campus_id' ? { building_id: '' } : {}),
    }))
  }

  const buildingsForCampus = useMemo(
    () => (draftFilters.campus_id
      ? catalogs.buildings.filter((building) => building.campus_id === draftFilters.campus_id)
      : catalogs.buildings),
    [catalogs.buildings, draftFilters.campus_id],
  )

  function applyFilters(event) {
    event.preventDefault()
    setFilterError('')
    const next = { ...draftFilters }

    const hasStart = Boolean(next.available_from)
    const hasEnd = Boolean(next.available_to)
    if (hasStart !== hasEnd) {
      setFilterError('Enter both the start and end times to filter by availability.')
      return
    }

    if (hasStart) {
      if (!next.campus_id) {
        setFilterError('Choose a campus before checking availability so UniSpace can use its local time.')
        return
      }
      if (!timezone) {
        setFilterError('Set a time zone for this campus before checking availability.')
        return
      }
      let startAt
      let endAt
      try {
        startAt = campusLocalInputToIso(next.available_from, timezone)
        endAt = campusLocalInputToIso(next.available_to, timezone)
      } catch (error) {
        setFilterError(error.message)
        return
      }
      if (new Date(endAt) <= new Date(startAt)) {
        setFilterError('The end time must be after the start time.')
        return
      }
      if (new Date(endAt) - new Date(startAt) > maxAvailabilityDays * 24 * 60 * 60 * 1000) {
        setFilterError('The availability window cannot be longer than 7 days.')
        return
      }
      next.available_from = startAt
      next.available_to = endAt
    }

    if (next.capacity_min && next.capacity_max && Number(next.capacity_min) > Number(next.capacity_max)) {
      setFilterError('The minimum capacity cannot be greater than the maximum.')
      return
    }

    setPage(1)
    setSelectedIds([])
    setFilters(next)
  }

  function clearFilters() {
    setSelectedIds([])
    setDraftFilters(defaultFilters)
    setFilters(defaultFilters)
    setSearchText('')
    setFilterError('')
    setOrdering('')
    setPage(1)
  }

  function clearOne(key) {
    setSelectedIds([])
    setDraftFilters((current) => ({
      ...current,
      [key]: '',
      ...(key === 'available_from' || key === 'available_to' ? { available_from: '', available_to: '' } : {}),
      ...(key === 'campus_id' ? { building_id: '' } : {}),
    }))
    setFilters((current) => ({
      ...current,
      [key]: '',
      ...(key === 'available_from' || key === 'available_to' ? { available_from: '', available_to: '' } : {}),
      ...(key === 'campus_id' ? { building_id: '' } : {}),
    }))
    if (key === 'search') setSearchText('')
    setPage(1)
  }

  async function changeStatus(resource) {
    setActionError('')
    setNotice('')
    setStatusBusy(true)
    const action = resource.status === 'active' ? 'deactivate' : 'activate'
    try {
      await api.post(`resources/${resource.id}/${action}/`)
      setNotice(`${resource.name} ${action}d.`)
      setDetailId('')
      setRevision((current) => current + 1)
    } catch (error) {
      setActionError(resourceErrorMessage(error, 'Could not change the resource status.'))
    } finally {
      setStatusBusy(false)
    }
  }

  function openCreate() {
    setActionError('')
    setFormState({ mode: 'create', resource: null })
  }

  function toggleSelected(id) {
    setSelectedIds((current) => (
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    ))
  }

  function toggleSelectAll() {
    setSelectedIds((current) => (
      current.length === resources.length ? [] : resources.map((resource) => resource.id)
    ))
  }

  async function bulkStatus(action) {
    if (!selectedIds.length || bulkBusy) return
    setBulkBusy(true)
    setActionError('')
    setNotice('')
    let done = 0
    let firstError = ''
    for (const id of selectedIds) {
      try {
        await api.post(`resources/${id}/${action}/`)
        done += 1
      } catch (error) {
        if (!firstError) firstError = resourceErrorMessage(error, 'Could not change a resource status.')
      }
    }
    if (done) {
      setNotice(`${done} ${done === 1 ? 'resource' : 'resources'} ${action === 'activate' ? 'activated' : 'deactivated'}.`)
    }
    if (firstError) {
      setActionError(`${selectedIds.length - done} could not change. ${firstError}`)
    }
    setSelectedIds([])
    setRevision((value) => value + 1)
    setBulkBusy(false)
  }

  async function bulkTypeChange() {
    if (!bulkTypeId || !selectedIds.length || bulkBusy) return
    setBulkBusy(true)
    setActionError('')
    setNotice('')
    let done = 0
    let firstError = ''
    for (const id of selectedIds) {
      try {
        await api.patch(`resources/${id}/`, { resource_type_id: bulkTypeId })
        done += 1
      } catch (error) {
        if (!firstError) firstError = resourceErrorMessage(error, 'Could not change a resource type.')
      }
    }
    if (done) {
      setNotice(`${done} ${done === 1 ? 'resource' : 'resources'} moved to the new type.`)
    }
    if (firstError) {
      setActionError(`${selectedIds.length - done} could not change. ${firstError}`)
    }
    setSelectedIds([])
    setBulkTypeId('')
    setRevision((value) => value + 1)
    setBulkBusy(false)
  }

  async function exportCsv() {
    if (isExporting) return
    setIsExporting(true)
    setActionError('')
    setNotice('')
    try {
      const params = {}
      for (const [key, value] of Object.entries(filters)) {
        if (value !== '') params[key] = value
      }
      if (ordering) params.ordering = ordering
      if (!canManage) params.status = 'active'
      let response = await api.get('resources/', { params })
      const rows = []
      while (response) {
        const data = response.data
        rows.push(...(data.results ?? data))
        response = data.next ? await api.get(data.next) : null
      }
      const blob = new Blob([buildResourceCsv(rows)], { type: 'text/csv;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'unispace-resources.csv'
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
      setNotice(`${rows.length} ${rows.length === 1 ? 'resource' : 'resources'} exported to CSV.`)
    } catch (error) {
      setActionError(resourceErrorMessage(error, 'Could not export the resource list.'))
    } finally {
      setIsExporting(false)
    }
  }

  const activeChips = []
  if (filters.search) activeChips.push({ key: 'search', label: `Search: ${filters.search}` })
  if (filters.campus_id) activeChips.push({ key: 'campus_id', label: campus?.name ?? 'Campus' })
  if (filters.building_id) {
    activeChips.push({
      key: 'building_id',
      label: catalogs.buildings.find((item) => item.id === filters.building_id)?.name ?? 'Building',
    })
  }
  if (filters.resource_type_id) {
    activeChips.push({
      key: 'resource_type_id',
      label: catalogs.resourceTypes.find((item) => item.id === filters.resource_type_id)?.name ?? 'Type',
    })
  }
  if (filters.feature_id) {
    activeChips.push({
      key: 'feature_id',
      label: catalogs.features.find((item) => item.id === filters.feature_id)?.name ?? 'Feature',
    })
  }
  if (filters.capacity_min) activeChips.push({ key: 'capacity_min', label: `Capacity ≥ ${filters.capacity_min}` })
  if (filters.capacity_max) activeChips.push({ key: 'capacity_max', label: `Capacity ≤ ${filters.capacity_max}` })
  if (filters.status) activeChips.push({ key: 'status', label: `Status: ${filters.status}` })
  if (filters.available_from) {
    activeChips.push({ key: 'available_from', label: 'Availability window applied' })
  }

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize))
  const hasResources = !resourceLoading && !resourceError && resources.length > 0
  const showEmpty = !resourceLoading && !resourceError && resources.length === 0
  const filtersActive = activeChips.length > 0
  const noCatalogYet = !catalogLoading && catalogs.campuses.length === 0

  return (
    <div className="resource-workspace">
      <div className="resource-page-intro">
        <div>
          <p className="wayfinding-kicker">Campus directory</p>
          <h1>{canManage ? 'Resource management' : 'Find a space'}</h1>
          <p className="content-intro">
            Campuses, buildings and bookable spaces in your authorised scope.
          </p>
        </div>
        {canManage && (
          <button className="btn btn-primary" onClick={openCreate} type="button">
            Create resource
          </button>
        )}
      </div>

      {!institutionId && <p className="notice">Select an active institution to view its resources.</p>}

      {availableTabs.length > 1 && (
        <div aria-label="Resource workspace sections" className="resource-tabs" role="tablist">
          {availableTabs.map((tab) => (
            <button
              aria-selected={activeTab === tab.id}
              className={`resource-tab${activeTab === tab.id ? ' is-active' : ''}`}
              key={tab.id}
              onClick={() => setSelectedTab(tab.id)}
              role="tab"
              type="button"
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}

      {catalogError && (
        <div className="notice error-notice" role="alert">
          <p className="mb-2">{catalogError}</p>
          <button className="btn btn-outline-danger btn-sm" onClick={() => setRevision((value) => value + 1)} type="button">
            Retry
          </button>
        </div>
      )}

      {activeTab === 'resources' && (
        <>
          <form className="resource-filters" onSubmit={applyFilters}>
            <label className="filter-search">
              Search
              <input
                name="search"
                onChange={(event) => setSearchText(event.target.value)}
                placeholder="Name, building, or campus"
                value={searchText}
              />
            </label>
            <label>
              Campus
              <select name="campus_id" onChange={updateDraft} value={draftFilters.campus_id}>
                <option value="">All campuses</option>
                {catalogs.campuses.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              Building
              <select name="building_id" onChange={updateDraft} value={draftFilters.building_id}>
                <option value="">All buildings</option>
                {buildingsForCampus.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <label>
              Resource type
              <select name="resource_type_id" onChange={updateDraft} value={draftFilters.resource_type_id}>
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
              <select name="feature_id" onChange={updateDraft} value={draftFilters.feature_id}>
                <option value="">Any feature</option>
                {catalogs.features.map((feature) => (
                  <option key={feature.id} value={feature.id}>{feature.name}</option>
                ))}
              </select>
            </label>
            <label>
              Minimum capacity
              <input min="0" name="capacity_min" onChange={updateDraft} type="number" value={draftFilters.capacity_min} />
            </label>
            <label>
              Maximum capacity
              <input min="0" name="capacity_max" onChange={updateDraft} type="number" value={draftFilters.capacity_max} />
            </label>
            {canManage && (
              <label>
                Status
                <select name="status" onChange={updateDraft} value={draftFilters.status}>
                  <option value="">Active and inactive</option>
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </label>
            )}
            <label className="resource-availability-field">
              Available from · campus time
              <input
                disabled={!timezone}
                name="available_from"
                onChange={updateDraft}
                type="datetime-local"
                value={draftFilters.available_from}
              />
            </label>
            <label className="resource-availability-field">
              Available to · campus time
              <input
                disabled={!timezone}
                name="available_to"
                onChange={updateDraft}
                type="datetime-local"
                value={draftFilters.available_to}
              />
            </label>

            {campus && !timezone && (
              <div className="resource-timezone-notice" role="status">
                <span>
                  <strong>{campus.name} needs a time zone.</strong>
                  {' '}Availability search uses campus local time, so it stays off until one is set.
                </span>
                {isAdmin && onOpenInstitutionSettings && (
                  <button className="text-button" onClick={onOpenInstitutionSettings} type="button">
                    Set campus time zone
                  </button>
                )}
              </div>
            )}

            <div className="filter-actions">
              <button className="btn btn-primary btn-sm" type="submit">Apply filters</button>
              <button className="text-button" onClick={clearFilters} type="button">Reset filters</button>
            </div>
            {filters.available_from && (
              <p className="form-text resource-availability-note">
                Availability is a snapshot for this window. UniSpace checks conflicts again at booking and approval.
              </p>
            )}
          </form>

          {routeNotice && (
            <p className="notice" role="status">
              {routeNotice}{' '}
              <button className="text-button" onClick={() => setRouteNotice('')} type="button">
                Dismiss
              </button>
            </p>
          )}
          {filterError && <p className="notice error-notice" role="alert">{filterError}</p>}
          {actionError && <p className="notice error-notice" role="alert">{actionError}</p>}
          {notice && <p className="notice success-notice" role="status">{notice}</p>}

          {activeChips.length > 0 && (
            <div className="resource-chip-row" aria-label="Active filters">
              {activeChips.map((chip) => (
                <span className="resource-filter-chip" key={chip.key}>
                  {chip.label}
                  <button
                    aria-label={`Remove ${chip.label}`}
                    onClick={() => clearOne(chip.key)}
                    type="button"
                  >
                    ×
                  </button>
                </span>
              ))}
              <button className="text-button" onClick={clearFilters} type="button">Clear all filters</button>
            </div>
          )}

          {resourceLoading && (
            <div aria-hidden="true" className="resource-card-grid">
              {[0, 1, 2, 3].map((index) => (
                <div className="resource-plan-card" key={index}>
                  <div className="resource-skeleton">
                    <span /><span /><span />
                  </div>
                </div>
              ))}
            </div>
          )}

          {resourceError && (
            <div className="notice error-notice" role="alert">
              <p className="mb-2">{resourceError}</p>
              <button className="btn btn-outline-danger btn-sm" onClick={() => setRevision((value) => value + 1)} type="button">
                Retry
              </button>
            </div>
          )}

          {showEmpty && (noCatalogYet || !filtersActive ? (
            <div className="resource-empty-state">
              <h2>{noCatalogYet ? 'No campuses or resources yet' : 'No resources yet'}</h2>
              <p>
                {canManage && isAdmin
                  ? 'Start with a campus and a building, then create the first resource.'
                  : canManage
                    ? 'Ask an Institution Admin to create a campus, then add buildings and resources here.'
                    : 'Your institution has not published any spaces yet.'}
              </p>
              {canManage && (
                <button className="btn btn-primary" onClick={() => setSelectedTab('hierarchy')} type="button">
                  {isAdmin ? (noCatalogYet ? 'Create campus' : 'Add a campus or building') : 'View campus and buildings'}
                </button>
              )}
            </div>
          ) : (
            <div className="resource-empty-state">
              <h2>No resources match these filters</h2>
              <p>Change a filter, or clear them all to see every space.</p>
              <button className="btn btn-outline-secondary" onClick={clearFilters} type="button">
                Clear all filters
              </button>
            </div>
          ))}

          {hasResources && (
            <>
              <div className="resource-results-heading">
                <div>
                  <h2>Spaces</h2>
                  <p>
                    Showing {resources.length} of {totalCount}{' '}
                    {totalCount === 1 ? 'resource' : 'resources'} in scope
                  </p>
                </div>
                <div className="resource-results-tools">
                  <label className="resource-sort">
                    Sort by
                    <select
                      className="form-select form-select-sm"
                      onChange={(event) => {
                        setOrdering(event.target.value)
                        setPage(1)
                      }}
                      value={ordering}
                    >
                      <option value="">Default order</option>
                      {resourceOrderings.map((option) => (
                        <option key={option.value} value={option.value}>{option.label}</option>
                      ))}
                    </select>
                  </label>
                  {filters.available_from && (
                    <span className="badge-status is-info">Availability snapshot</span>
                  )}
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={isExporting}
                    onClick={exportCsv}
                    type="button"
                  >
                    {isExporting ? 'Exporting…' : 'Export CSV'}
                  </button>
                </div>
              </div>

              {canManage && (
                <div className="resource-bulk-bar" role="group" aria-label="Bulk resource actions">
                  <label className="resource-select-all">
                    <input
                      checked={resources.length > 0 && selectedIds.length === resources.length}
                      onChange={toggleSelectAll}
                      type="checkbox"
                    />
                    Select loaded
                  </label>
                  <span className="resource-bulk-count">
                    {selectedIds.length} selected
                  </span>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={!selectedIds.length || bulkBusy}
                    onClick={() => bulkStatus('activate')}
                    type="button"
                  >
                    Activate
                  </button>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={!selectedIds.length || bulkBusy}
                    onClick={() => bulkStatus('deactivate')}
                    type="button"
                  >
                    Deactivate
                  </button>
                  <label className="resource-bulk-type">
                    Change type
                    <select
                      className="form-select form-select-sm"
                      onChange={(event) => setBulkTypeId(event.target.value)}
                      value={bulkTypeId}
                    >
                      <option value="">Select a type</option>
                      {catalogs.resourceTypes
                        .filter((type) => type.is_active)
                        .map((type) => (
                          <option key={type.id} value={type.id}>{type.name}</option>
                        ))}
                    </select>
                  </label>
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={!selectedIds.length || !bulkTypeId || bulkBusy}
                    onClick={bulkTypeChange}
                    type="button"
                  >
                    Apply type
                  </button>
                  {selectedIds.length > 0 && (
                    <button className="text-button" onClick={() => setSelectedIds([])} type="button">
                      Clear selection
                    </button>
                  )}
                </div>
              )}

              <div className="resource-card-grid" aria-live="polite">
                {resources.map((resource) => (
                  <article className="resource-plan-card" key={resource.id}>
                    <div className="resource-plan-heading">
                      <div>
                        {canManage && (
                          <input
                            aria-label={`Select ${resource.name}`}
                            checked={selectedIds.includes(resource.id)}
                            className="resource-select"
                            onChange={() => toggleSelected(resource.id)}
                            type="checkbox"
                          />
                        )}
                        <span className="resource-type">{resource.resource_type?.name}</span>
                        <h2>{resource.name}</h2>
                      </div>
                      <span className={`badge-status ${resource.status === 'active' ? 'is-positive' : 'is-negative'}`}>
                        {resource.status === 'active' ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                    <p className="resource-location">
                      {resource.building?.campus?.name} › {resource.building?.name}
                    </p>
                    <div className="resource-plan-meta">
                      <span>
                        {resource.capacity == null ? 'Capacity not specified' : `Capacity ${resource.capacity}`}
                      </span>
                      {resource.features?.map((feature) => (
                        <span className="feature-chip" key={feature.id}>{feature.name}</span>
                      ))}
                    </div>
                    <div className="resource-plan-actions">
                      {filters.available_from && (
                        <span className="badge-status is-info">Available for this window</span>
                      )}
                      <button className="btn btn-outline-secondary btn-sm" onClick={() => setDetailId(resource.id)} type="button">
                        View details
                      </button>
                    </div>
                  </article>
                ))}
              </div>

              {totalCount > pageSize && (
                <nav className="pagination" aria-label="Resource pages">
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page <= 1 || resourceLoading}
                    onClick={() => setPage((current) => current - 1)}
                    type="button"
                  >
                    Previous
                  </button>
                  <span>Page {page} of {totalPages}</span>
                  <button
                    className="btn btn-outline-secondary btn-sm"
                    disabled={page >= totalPages || resourceLoading}
                    onClick={() => setPage((current) => current + 1)}
                    type="button"
                  >
                    Next
                  </button>
                </nav>
              )}
            </>
          )}
        </>
      )}

      {activeTab === 'hierarchy' && (
        <HierarchyPanel
          buildings={catalogs.buildings}
          campuses={catalogs.campuses}
          canManage={canManage}
          isAdmin={isAdmin}
          loading={catalogLoading}
          onChanged={() => setRevision((value) => value + 1)}
        />
      )}

      {activeTab === 'catalog' && (
        <CatalogPanel
          features={catalogs.features}
          loading={catalogLoading}
          onChanged={() => setRevision((value) => value + 1)}
          resourceTypes={catalogs.resourceTypes}
        />
      )}

      {detailId && (
        <ResourceDetailDrawer
          canManage={canManage}
          campuses={catalogs.campuses}
          onClose={() => setDetailId('')}
          onEdit={(resource) => {
            setDetailId('')
            setFormState({ mode: 'edit', resource })
          }}
          onOpenInstitutionSettings={onOpenInstitutionSettings}
          onRequestBooking={onRequestBooking ?? (() => {})}
          onScheduleMaintenance={onOpenMaintenance ?? (() => {})}
          onStatusChange={changeStatus}
          resourceId={detailId}
          statusBusy={statusBusy}
        />
      )}

      {formState && (
        <ResourceForm
          buildings={catalogs.buildings}
          campuses={catalogs.campuses}
          features={catalogs.features}
          onClose={() => setFormState(null)}
          onSaved={(message) => {
            setFormState(null)
            setNotice(message)
            setRevision((value) => value + 1)
          }}
          resource={formState.resource}
          resourceTypes={catalogs.resourceTypes}
        />
      )}
    </div>
  )
}
