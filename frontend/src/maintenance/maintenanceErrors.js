function flattenDetail(detail) {
  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail)) {
    return detail.map((item) => flattenDetail(item)).filter(Boolean).join(' ')
  }
  if (detail && typeof detail === 'object') {
    return Object.entries(detail)
      .map(([field, messages]) => {
        const text = flattenDetail(messages)
        if (!text) return ''
        if (field === 'non_field_errors' || field === 'detail') {
          return text
        }
        return `${field.replaceAll('_', ' ')}: ${text}`
      })
      .filter(Boolean)
      .join(' ')
  }
  return ''
}

export function parseMaintenanceError(error) {
  const responseData = error?.response?.data
  if (!responseData) {
    return {
      code: 'network_error',
      message: 'Could not reach UniSpace. Check that the backend is running.',
    }
  }

  const code = responseData.code ?? null
  const detail = responseData.detail

  if (code === 'maintenance_booking_conflict') {
    return {
      code,
      message:
        'Cannot save maintenance: an approved booking already reserves this resource during the selected interval. Approved bookings are never cancelled automatically—resolve the booking first, then retry.',
    }
  }

  if (
    code === 'invalid_maintenance_transition' ||
    code === 'invalid_maintenance_state'
  ) {
    return {
      code,
      message:
        flattenDetail(detail) ||
        'This maintenance record can no longer perform that action. Refresh the record and try again.',
    }
  }

  if (
    code === 'campus_timezone_not_configured' ||
    (code === 'invalid_maintenance' && detail && typeof detail === 'object' && detail.timezone)
  ) {
    return {
      code: 'campus_timezone_not_configured',
      message:
        'This campus does not have a configured timezone. An Institution Admin must configure the campus timezone before scheduling or updating maintenance.',
    }
  }

  if (code === 'maintenance_conflict') {
    return {
      code,
      message:
        'This interval overlaps another scheduled or in-progress maintenance record on the same resource.',
    }
  }

  const flattened = flattenDetail(detail ?? responseData)
  return {
    code: code ?? 'api_error',
    message: flattened || 'The maintenance request could not be completed.',
  }
}
