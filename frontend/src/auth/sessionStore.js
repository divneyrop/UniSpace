// Session storage keeps the signed-in session across a page reload, but it is
// cleared when the tab closes. This is a deliberate trade-off: it survives a
// refresh (so a deep link stays usable), while the tokens do not stay on the
// device for days the way localStorage would. The backend still enforces
// every permission; the stored session only carries identity.
const TOKEN_KEY = 'unispace.session.tokens'
const INSTITUTION_KEY = 'unispace.session.institution'

function safeStorage() {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

function isTokenPair(value) {
  return Boolean(value && typeof value.access === 'string' && typeof value.refresh === 'string')
}

export function readStoredTokens() {
  const storage = safeStorage()
  if (!storage) return null
  try {
    const raw = storage.getItem(TOKEN_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return isTokenPair(parsed) ? parsed : null
  } catch {
    return null
  }
}

export function writeStoredTokens(tokens) {
  const storage = safeStorage()
  if (!storage) return
  if (!isTokenPair(tokens)) return
  try {
    storage.setItem(TOKEN_KEY, JSON.stringify(tokens))
  } catch {
    // Storage can be full or blocked. The in-memory session still works.
  }
}

export function readStoredInstitutionId() {
  const storage = safeStorage()
  if (!storage) return null
  try {
    return storage.getItem(INSTITUTION_KEY) || null
  } catch {
    return null
  }
}

export function writeStoredInstitutionId(institutionId) {
  const storage = safeStorage()
  if (!storage) return
  try {
    if (institutionId) storage.setItem(INSTITUTION_KEY, String(institutionId))
    else storage.removeItem(INSTITUTION_KEY)
  } catch {
    // Ignore storage errors.
  }
}

export function clearStoredSession() {
  const storage = safeStorage()
  if (!storage) return
  try {
    storage.removeItem(TOKEN_KEY)
    storage.removeItem(INSTITUTION_KEY)
  } catch {
    // Ignore storage errors.
  }
}
