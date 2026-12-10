import { rateLimitMessage } from '../api/rateLimit.js'

// The booking API answers with {code, detail} and an HTTP status. Turn that
// into one sentence a reviewer can act on, and say when the screen must
// reload because the server state changed under the reviewer.
function flattenDetail(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item) => flattenDetail(item)).filter(Boolean).join(' ')
  }
  if (detail && typeof detail === 'object') {
    return Object.entries(detail)
      .map(([field, messages]) => {
        const text = flattenDetail(messages)
        if (!text) return ''
        if (field === 'non_field_errors' || field === 'detail') return text
        return `${field.replaceAll('_', ' ')}: ${text}`
      })
      .filter(Boolean)
      .join(' ')
  }
  return ''
}

/**
 * Returns {code, message, refresh}. `refresh` is true when the queue and the
 * selected request no longer match the server, so the caller reloads them.
 */
export function parseReviewError(error, fallback = 'The request could not be completed. Please try again.') {
  const response = error?.response
  if (!response) {
    return {
      code: 'network_error',
      message: 'Could not reach UniSpace. Check the backend, then try again.',
      refresh: false,
    }
  }

  const data = response.data
  const code = data?.code ?? null
  const status = response.status ?? 0
  const detail = flattenDetail(data?.detail)

  if (code === 'booking_conflict') {
    return {
      code,
      message:
        'Another booking or a maintenance block now overlaps this window. The request stays pending. The queue and details were refreshed, so review the current state.',
      refresh: true,
    }
  }

  if (code === 'campus_timezone_not_configured') {
    return {
      code,
      message:
        'This campus has no IANA time zone. An Institution Admin must set it in Institution settings before this request can be reviewed.',
      refresh: false,
    }
  }

  if (code === 'booking_permission_denied') {
    return {
      code,
      message: detail || 'You do not have permission to review this request.',
      refresh: false,
    }
  }

  if (code === 'invalid_booking_state') {
    return {
      code,
      message: detail || 'This request is no longer awaiting review. The queue was refreshed.',
      refresh: true,
    }
  }

  if (code === 'booking_not_found' || status === 404) {
    return {
      code: code ?? 'booking_not_found',
      message: 'This request is no longer in your review scope. The queue was refreshed.',
      refresh: true,
    }
  }

  if (status === 429) {
    return { code: 'rate_limited', message: rateLimitMessage(error), refresh: false }
  }

  if (status === 403) {
    return {
      code: code ?? 'forbidden',
      message: detail || 'You do not have permission to review this request.',
      refresh: false,
    }
  }

  if (status === 400) {
    return {
      code: code ?? 'invalid_booking',
      message: detail || 'Check the request details, then try again.',
      refresh: false,
    }
  }

  if (status >= 500) {
    return {
      code: code ?? 'server_error',
      message: 'UniSpace could not complete this request. Try again in a moment.',
      refresh: false,
    }
  }

  return {
    code: code ?? 'api_error',
    message: detail || fallback,
    refresh: false,
  }
}
