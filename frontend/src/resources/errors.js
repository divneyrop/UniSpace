import { rateLimitMessage } from '../api/rateLimit.js'

export function fieldErrorsFrom(error) {
  const data = error.response?.data
  if (!data || typeof data !== 'object') return {}
  const detail = data.detail
  const source = detail && typeof detail === 'object' ? detail : data
  const errors = {}
  for (const [field, value] of Object.entries(source)) {
    if (field === 'code') continue
    const message = (Array.isArray(value) ? value : [value]).find(
      (item) => typeof item === 'string',
    )
    if (message) errors[field] = message
  }
  return errors
}

export function resourceErrorMessage(error, fallback = 'Could not complete this action. Please try again.') {
  const data = error.response?.data
  if (!data) return 'Could not reach UniSpace. Check that the backend is running.'
  if (data.code === 'campus_timezone_not_configured') {
    return 'This campus needs a configured time zone before campus-local times can be used.'
  }
  if (data.code === 'availability_interval_required') {
    return 'Enter both the start and end times to check availability.'
  }
  if (data.code === 'invalid_availability_interval') {
    return 'The availability window must be positive and no longer than 7 days.'
  }
  const detail = data.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && typeof detail.detail === 'string') {
    return detail.detail
  }
  const fieldErrors = fieldErrorsFrom(error)
  const first = Object.values(fieldErrors)[0]
  if (first) return first
  if (error.response?.status === 403) return 'You do not have access to this action.'
  if (error.response?.status === 404) return 'This record no longer exists.'
  if (error.response?.status === 409) return 'This change conflicts with another record. Refresh and try again.'
  if (error.response?.status === 429) return rateLimitMessage(error)
  if (error.response?.status === 503) return 'UniSpace is busy right now. Try again shortly.'
  return fallback
}
