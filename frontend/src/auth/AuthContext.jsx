import { useEffect, useState } from 'react'
import api, {
  clearAuthTokens,
  getAuthTokens,
  setActiveInstitutionContext,
  setAuthTokens,
  setSessionExpiredHandler,
} from '../api/client.js'
import { readStoredInstitutionId } from './sessionStore.js'
import { AuthContext } from './auth-context.js'

function getAccountError(error) {
  if (!error.response) {
    return 'Could not reach UniSpace. Check that the backend is running.'
  }
  return 'Could not load your account. Please try again.'
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [activeInstitutionId, setActiveInstitutionId] = useState(null)
  const [error, setError] = useState('')
  // A stored session means we must ask the API who the user is before we can
  // render a role-scoped workspace. Until then, do not show the login form.
  const [isRestoring, setIsRestoring] = useState(() => Boolean(getAuthTokens()?.access))

  function applyAccount(account) {
    setUser(account)
    const nextInstitutionId = account.active_institution?.id ?? null
    setActiveInstitutionId(nextInstitutionId)
    setActiveInstitutionContext(nextInstitutionId)
  }

  function forgetSession() {
    clearAuthTokens()
    setActiveInstitutionContext(null)
    setUser(null)
    setActiveInstitutionId(null)
  }

  useEffect(() => {
    setSessionExpiredHandler(() => {
      forgetSession()
      setError('Your session expired. Please sign in again.')
    })

    return () => setSessionExpiredHandler(() => {})
  }, [])

  useEffect(() => {
    if (!isRestoring) return undefined
    let current = true
    const storedInstitutionId = readStoredInstitutionId()

    async function restore() {
      try {
        const request = storedInstitutionId
          ? api.get('users/me/', { headers: { 'X-Institution-ID': storedInstitutionId } })
          : api.get('users/me/')
        const { data: account } = await request
        if (current) {
          applyAccount(account)
          setError('')
        }
      } catch (requestError) {
        if (!current) return
        // A stale institution id is not a session failure: retry with the
        // default active membership before giving up on the stored session.
        if (requestError.response?.status === 404 && storedInstitutionId) {
          try {
            const { data: account } = await api.get('users/me/')
            if (current) {
              applyAccount(account)
              setError('')
            }
            return
          } catch {
            if (current) forgetSession()
            return
          }
        }
        if (requestError.response?.status === 401 || requestError.response?.status === 403) {
          forgetSession()
          setError('')
        } else {
          setError(getAccountError(requestError))
        }
      } finally {
        if (current) setIsRestoring(false)
      }
    }

    restore()
    return () => { current = false }
  }, [isRestoring])

  async function login(credentials) {
    setError('')
    const { data: tokens } = await api.post('auth/token/', credentials)
    setAuthTokens(tokens)

    try {
      const { data: account } = await api.get('users/me/')
      applyAccount(account)
      return account
    } catch (requestError) {
      forgetSession()
      throw requestError
    }
  }

  async function selectInstitution(institutionId) {
    setError('')
    try {
      const { data: account } = await api.get('users/me/', {
        headers: { 'X-Institution-ID': institutionId },
      })
      applyAccount(account)
      return true
    } catch (requestError) {
      setError(getAccountError(requestError))
      return false
    }
  }

  async function logout() {
    const refresh = getAuthTokens()?.refresh
    setError('')
    try {
      if (refresh) {
        await api.post('auth/logout/', { refresh })
      }
    } catch {
      setError('You are signed out on this device, but the server could not confirm sign-out.')
    } finally {
      forgetSession()
    }
  }

  return (
    <AuthContext.Provider
      value={{
        activeInstitutionId,
        error,
        isRestoring,
        login,
        logout,
        selectInstitution,
        user,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
