import axios from 'axios'
import {
  clearStoredSession,
  readStoredInstitutionId,
  readStoredTokens,
  writeStoredInstitutionId,
  writeStoredTokens,
} from '../auth/sessionStore.js'

const baseURL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'

const api = axios.create({
  baseURL: `${baseURL.replace(/\/+$/, '')}/`,
  headers: { Accept: 'application/json' },
})

const refreshApi = axios.create({ baseURL: api.defaults.baseURL })

let authTokens = readStoredTokens()
let refreshRequest = null
let activeInstitutionId = readStoredInstitutionId()
let onSessionExpired = () => {}

export function getAuthTokens() {
  return authTokens
}

export function setAuthTokens(tokens) {
  authTokens = tokens
  writeStoredTokens(tokens)
}

export function clearAuthTokens() {
  authTokens = null
  clearStoredSession()
}

export function setActiveInstitutionContext(institutionId) {
  activeInstitutionId = institutionId
  writeStoredInstitutionId(institutionId)
}

export function setSessionExpiredHandler(handler) {
  onSessionExpired = handler
}

api.interceptors.request.use((config) => {
  if (authTokens?.access) {
    config.headers.Authorization = `Bearer ${authTokens.access}`
  }
  if (
    activeInstitutionId &&
    !config.skipInstitutionContext &&
    !config.headers.get('X-Institution-ID')
  ) {
    config.headers['X-Institution-ID'] = activeInstitutionId
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config
    const isAuthRequest = /(?:^|\/)auth\/(?:token|logout)\//.test(
      request?.url ?? '',
    )

    if (
      error.response?.status !== 401 ||
      !request ||
      request._retry ||
      isAuthRequest ||
      !authTokens?.refresh
    ) {
      return Promise.reject(error)
    }

    request._retry = true

    try {
      if (!refreshRequest) {
        refreshRequest = refreshApi
          .post('auth/token/refresh/', { refresh: authTokens.refresh })
          .then(({ data }) => {
            authTokens = {
              access: data.access,
              refresh: data.refresh ?? authTokens.refresh,
            }
            writeStoredTokens(authTokens)
            return authTokens.access
          })
          .finally(() => {
            refreshRequest = null
          })
      }

      const accessToken = await refreshRequest
      request.headers.Authorization = `Bearer ${accessToken}`
      return api(request)
    } catch (refreshError) {
      clearAuthTokens()
      onSessionExpired()
      return Promise.reject(refreshError)
    }
  },
)

export default api
