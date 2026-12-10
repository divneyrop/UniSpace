import { rateLimitMessage } from '../api/rateLimit.js'

export function getErrorText(error) {
  const data = error.response?.data
  if (!data) return 'Could not reach UniSpace. Check that the backend is running.'
  if (data.code === 'campus_timezone_not_configured') {
    return 'Campus activity needs a configured campus time zone.'
  }
  if (typeof data.detail === 'string') return data.detail
  const details = data.detail && typeof data.detail === 'object' ? data.detail : data
  const messages = Object.entries(details)
    .filter(([key]) => key !== 'code')
    .flatMap(([field, value]) => (Array.isArray(value) ? value : [value])
      .filter((item) => typeof item === 'string')
      .map((item) => (field === 'detail' ? item : `${field}: ${item}`)))
  if (messages.length) return messages.join(' ')
  if (error.response?.status === 403) return 'You do not have access to this section.'
  if (error.response?.status === 429) return rateLimitMessage(error)
  return 'Could not load this section. Please try again.'
}

export function getRows(data) {
  return data?.results ?? data ?? []
}

export function countRows(response) {
  const data = response.data
  return data.count ?? getRows(data).length
}
