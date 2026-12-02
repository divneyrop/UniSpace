import { useEffect, useState } from 'react'
import api, {
  clearAuthTokens,
  getAuthTokens,
  setActiveInstitutionContext,
  setAuthTokens,
  setSessionExpiredHandler,
} from '../api/client.js'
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

  useEffect(() => {
    setSessionExpiredHandler(() => {
      clearAuthTokens()
      setActiveInstitutionContext(null)
      setUser(null)
      setActiveInstitutionId(null)
      setError('Your session expired. Please sign in again.')
    })

    return () => setSessionExpiredHandler(() => {})
  }, [])

  async function login(credentials) {
    setError('')
    const { data: tokens } = await api.post('auth/token/', credentials)
    setAuthTokens(tokens)

    try {
      const { data: account } = await api.get('users/me/')
      setUser(account)
      const activeInstitutionId = account.active_institution?.id ?? null
      setActiveInstitutionId(activeInstitutionId)
      setActiveInstitutionContext(activeInstitutionId)
      return account
    } catch (requestError) {
      clearAuthTokens()
      setActiveInstitutionContext(null)
      setUser(null)
      setActiveInstitutionId(null)
      throw requestError
    }
  }

  async function selectInstitution(institutionId) {
    setError('')
    try {
      const { data: account } = await api.get('users/me/', {
        headers: { 'X-Institution-ID': institutionId },
      })
      setUser(account)
      const activeInstitutionId = account.active_institution?.id ?? null
      setActiveInstitutionId(activeInstitutionId)
      setActiveInstitutionContext(activeInstitutionId)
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
      clearAuthTokens()
      setActiveInstitutionContext(null)
      setUser(null)
      setActiveInstitutionId(null)
    }
  }

  return (
    <AuthContext.Provider
      value={{
        activeInstitutionId,
        error,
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

