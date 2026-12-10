export const resourceFilters = {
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

export const resourceTabs = ['resources', 'hierarchy', 'catalog']

export const resourceOrderings = [
  { label: 'Name A to Z', value: 'name' },
  { label: 'Name Z to A', value: '-name' },
  { label: 'Capacity high to low', value: '-capacity' },
  { label: 'Capacity low to high', value: 'capacity' },
  { label: 'Newest first', value: '-created_at' },
  { label: 'Oldest first', value: 'created_at' },
]

const idPattern = /^[A-Za-z0-9_-]{1,64}$/
const isoPattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/

function cleanId(value) {
  const text = String(value ?? '').trim()
  return idPattern.test(text) ? text : ''
}

function cleanCapacity(value) {
  const text = String(value ?? '').trim()
  return /^\d{1,6}$/.test(text) ? text : ''
}

function cleanDate(value) {
  const text = String(value ?? '').trim()
  if (!isoPattern.test(text)) return ''
  return Number.isNaN(new Date(text).getTime()) ? '' : text
}

/**
 * Read the resource workspace state from URL params. Unknown or malformed
 * values are dropped, never trusted, and the user is told when something was
 * ignored so a broken link does not silently show the wrong rooms.
 */
export function readResourceRoute(params = {}) {
  const filters = { ...resourceFilters }
  let dropped = false

  for (const key of Object.keys(resourceFilters)) {
    if (!Object.prototype.hasOwnProperty.call(params, key)) continue
    const value = params[key]
    let next
    if (key === 'search') next = String(value).slice(0, 200)
    else if (key === 'capacity_min' || key === 'capacity_max') next = cleanCapacity(value)
    else if (key === 'available_from' || key === 'available_to') next = cleanDate(value)
    else if (key === 'status') next = ['active', 'inactive'].includes(value) ? value : ''
    else next = cleanId(value)
    if (!next) dropped = true
    filters[key] = next
  }

  if (!filters.available_from !== !filters.available_to) {
    filters.available_from = ''
    filters.available_to = ''
    dropped = true
  }

  const tab = resourceTabs.includes(params.tab) ? params.tab : 'resources'
  if (params.tab && tab !== params.tab) dropped = true

  const ordering = resourceOrderings.some((option) => option.value === params.ordering)
    ? params.ordering
    : ''
  if (params.ordering && !ordering) dropped = true

  const rawPage = Number.parseInt(params.page ?? '1', 10)
  const page = Number.isFinite(rawPage) && rawPage > 0 ? rawPage : 1
  if (params.page && String(page) !== params.page) dropped = true

  const resourceId = cleanId(params.resource)

  return { dropped, filters, ordering, page, resourceId, tab }
}

/**
 * Build the URL params for the current resource workspace state. Defaults are
 * left out so a plain directory link stays short and readable.
 */
export function buildResourceRoute({ filters, ordering, page, resourceId, tab }) {
  const params = {}
  for (const [key, value] of Object.entries(filters)) {
    if (value) params[key] = value
  }
  if (tab && tab !== 'resources') params.tab = tab
  if (ordering) params.ordering = ordering
  if (page > 1) params.page = String(page)
  if (resourceId) params.resource = resourceId
  return params
}
