function getDateTimeParts(date, timeZone) {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  })
  const parts = {}
  for (const part of formatter.formatToParts(date)) {
    if (part.type !== 'literal') {
      parts[part.type] = Number(part.value)
    }
  }
  return parts
}

function getTimeZoneOffsetMinutes(utcMs, timeZone) {
  const parts = getDateTimeParts(new Date(utcMs), timeZone)
  const asUtcMs = Date.UTC(
    parts.year,
    parts.month - 1,
    parts.day,
    parts.hour,
    parts.minute,
    parts.second,
  )
  return Math.round((asUtcMs - utcMs) / 60000)
}

function formatOffset(offsetMinutes) {
  const sign = offsetMinutes >= 0 ? '+' : '-'
  const absMinutes = Math.abs(offsetMinutes)
  const hours = String(Math.floor(absMinutes / 60)).padStart(2, '0')
  const minutes = String(absMinutes % 60).padStart(2, '0')
  return `${sign}${hours}:${minutes}`
}

function pad2(value) {
  return String(value).padStart(2, '0')
}

export function hasConfiguredTimezone(campus) {
  return Boolean(campus && typeof campus.timezone === 'string' && campus.timezone.trim())
}

export function formatCampusDateTime(isoString, timeZone) {
  if (!isoString) {
    return ''
  }
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) {
    return String(isoString)
  }
  if (!timeZone) {
    return `Timezone unconfigured (UTC ${date.toISOString().slice(0, 16).replace('T', ' ')})`
  }
  return new Intl.DateTimeFormat('en-GB', {
    timeZone,
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZoneName: 'shortOffset',
  }).format(date)
}

/**
 * A campus time zone with its short name, for example
 * "Africa/Nairobi (GMT+3)". Unconfigured campuses say so instead of falling
 * back to the browser zone.
 */
export function formatCampusZoneLabel(timeZone, at = new Date()) {
  if (!timeZone) return 'Campus time zone not set'
  const date = at instanceof Date ? at : new Date(at)
  try {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone,
      timeZoneName: 'short',
    }).formatToParts(Number.isNaN(date.getTime()) ? new Date() : date)
    const zoneName = parts.find((part) => part.type === 'timeZoneName')?.value
    return zoneName ? `${timeZone} (${zoneName})` : timeZone
  } catch {
    return timeZone
  }
}

export function formatCampusDateTimeInput(isoString, timeZone) {
  if (!isoString || !timeZone) {
    return ''
  }
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const parts = getDateTimeParts(date, timeZone)
  return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)}T${pad2(parts.hour)}:${pad2(parts.minute)}`
}

export function campusLocalInputToIso(localDateTimeValue, timeZone) {
  if (!timeZone) {
    throw new Error('This campus does not have a configured timezone.')
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(
    String(localDateTimeValue ?? '').trim(),
  )
  if (!match) {
    throw new Error('Enter a valid date and time.')
  }

  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const hour = Number(match[4])
  const minute = Number(match[5])
  const second = Number(match[6] ?? '0')

  const targetUtcMs = Date.UTC(year, month - 1, day, hour, minute, second)
  const firstOffset = getTimeZoneOffsetMinutes(targetUtcMs, timeZone)
  const candidateUtcMs = targetUtcMs - firstOffset * 60000
  const finalOffset = getTimeZoneOffsetMinutes(candidateUtcMs, timeZone)
  const finalUtcMs = targetUtcMs - finalOffset * 60000

  const roundTrip = getDateTimeParts(new Date(finalUtcMs), timeZone)
  if (
    roundTrip.year !== year ||
    roundTrip.month !== month ||
    roundTrip.day !== day ||
    roundTrip.hour !== hour ||
    roundTrip.minute !== minute ||
    roundTrip.second !== second
  ) {
    throw new Error(
      `The selected local time does not exist in ${timeZone} (DST transition).`,
    )
  }

  return `${year}-${pad2(month)}-${pad2(day)}T${pad2(hour)}:${pad2(minute)}:${pad2(second)}${formatOffset(finalOffset)}`
}

export function campusDateBoundaryToIso(dateValue, endOfDay, timeZone) {
  if (!dateValue) {
    return ''
  }
  const timePart = endOfDay ? '23:59:59' : '00:00:00'
  if (timeZone) {
    return campusLocalInputToIso(`${dateValue}T${timePart}`, timeZone)
  }
  return `${dateValue}T${timePart}Z`
}
