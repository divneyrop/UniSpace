// The app uses the hash for navigation state so that a refresh, a bookmark or
// a link pasted into chat restores the exact screen. Public auth links also use
// the hash, but they never start with "#/", so the two formats do not clash.
const ROUTE_EVENT = 'unispace:routechange'

export function readRoute(hash = '') {
  const raw = typeof hash === 'string' && hash.startsWith('#/') ? hash.slice(2) : ''
  if (!raw) return { params: {}, view: '' }
  const queryIndex = raw.indexOf('?')
  const path = queryIndex === -1 ? raw : raw.slice(0, queryIndex)
  const query = queryIndex === -1 ? '' : raw.slice(queryIndex + 1)
  const params = {}
  new URLSearchParams(query).forEach((value, key) => {
    if (value !== '') params[key] = value
  })
  return { params, view: decodeURIComponent(path) }
}

function canonicalQuery(params) {
  const query = new URLSearchParams()
  for (const key of Object.keys(params).sort()) {
    const value = params[key]
    if (value === null || value === undefined || value === '') continue
    query.set(key, String(value))
  }
  return query.toString()
}

export function buildHash(view, params = {}) {
  const search = canonicalQuery(params)
  return `#/${encodeURIComponent(view)}${search ? `?${search}` : ''}`
}

export function writeRoute(view, params = {}, { replace = false } = {}) {
  if (typeof window === 'undefined' || !view) return
  const hash = buildHash(view, params)
  if (window.location.hash === hash) return
  const state = { params, view }
  if (replace) window.history.replaceState(state, '', hash)
  else window.history.pushState(state, '', hash)
  window.dispatchEvent(new Event(ROUTE_EVENT))
}

export function mergeRouteParams(current, patch) {
  const merged = { ...current, ...patch }
  for (const key of Object.keys(merged)) {
    if (merged[key] === null || merged[key] === undefined || merged[key] === '') delete merged[key]
  }
  return merged
}

export function updateRouteParams(patch, current, { replace = true } = {}) {
  if (typeof window === 'undefined') return
  const route = current ?? readRoute(window.location.hash)
  writeRoute(route.view, mergeRouteParams(route.params, patch), { replace })
}

export function subscribeToRoute(listener) {
  if (typeof window === 'undefined') return () => {}
  const sync = () => listener(readRoute(window.location.hash))
  window.addEventListener('popstate', sync)
  window.addEventListener('hashchange', sync)
  window.addEventListener(ROUTE_EVENT, sync)
  return () => {
    window.removeEventListener('popstate', sync)
    window.removeEventListener('hashchange', sync)
    window.removeEventListener(ROUTE_EVENT, sync)
  }
}
