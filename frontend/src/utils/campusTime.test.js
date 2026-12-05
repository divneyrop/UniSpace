import { describe, expect, it } from 'vitest'
import {
  campusDateBoundaryToIso,
  campusLocalInputToIso,
  formatCampusDateTime,
  formatCampusDateTimeInput,
  hasConfiguredTimezone,
} from './campusTime.js'

describe('campusTime utilities', () => {
  it('detects configured campus timezones without silent defaults', () => {
    expect(hasConfiguredTimezone({ timezone: 'Africa/Nairobi' })).toBe(true)
    expect(hasConfiguredTimezone({ timezone: '' })).toBe(false)
    expect(hasConfiguredTimezone({ timezone: null })).toBe(false)
    expect(hasConfiguredTimezone(null)).toBe(false)
  })

  it('converts local datetime inputs to offset-aware ISO strings in campus timezone', () => {
    expect(campusLocalInputToIso('2027-02-10T09:00', 'Africa/Nairobi')).toBe(
      '2027-02-10T09:00:00+03:00',
    )
    expect(campusLocalInputToIso('2027-01-15T09:00', 'America/New_York')).toBe(
      '2027-01-15T09:00:00-05:00',
    )
    expect(campusLocalInputToIso('2027-07-15T09:00', 'America/New_York')).toBe(
      '2027-07-15T09:00:00-04:00',
    )
  })

  it('rejects unconfigured timezones and non-existent DST local times', () => {
    expect(() => campusLocalInputToIso('2027-02-10T09:00', '')).toThrow(
      /configured timezone/i,
    )
    expect(() =>
      campusLocalInputToIso('2027-03-14T02:30', 'America/New_York'),
    ).toThrow(/DST/i)
  })

  it('formats UTC timestamps in campus timezone and warns when unconfigured', () => {
    const formatted = formatCampusDateTime(
      '2027-02-10T06:00:00Z',
      'Africa/Nairobi',
    )
    expect(formatted).toContain('09:00')
    expect(formatted).toContain('GMT+3')

    expect(formatCampusDateTime('2027-02-10T06:00:00Z', '')).toContain(
      'Timezone unconfigured',
    )
    expect(
      formatCampusDateTimeInput('2027-02-10T06:00:00Z', 'Africa/Nairobi'),
    ).toBe('2027-02-10T09:00')
    expect(
      campusDateBoundaryToIso('2027-02-10', false, 'Africa/Nairobi'),
    ).toBe('2027-02-10T00:00:00+03:00')
  })
})
