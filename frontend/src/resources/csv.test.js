import { describe, expect, it } from 'vitest'
import { buildResourceCsv, csvCell } from './csv.js'

describe('resource CSV export', () => {
  it('quotes commas, quotes and newlines', () => {
    expect(csvCell('Hall A, Main')).toBe('"Hall A, Main"')
    expect(csvCell('Room "B"')).toBe('"Room ""B"""')
    expect(csvCell('line one\nline two')).toBe('"line one\nline two"')
  })

  it('neutralises spreadsheet formulas', () => {
    expect(csvCell('=HYPERLINK("x")')).toBe('"\'=HYPERLINK(""x"")"')
    expect(csvCell('+1')).toBe('"\'+1"')
  })

  it('writes a header and one row per resource', () => {
    const csv = buildResourceCsv([
      {
        building: { campus: { name: 'Main Campus' }, name: 'Engineering Block' },
        capacity: 120,
        features: [{ name: 'Projector' }, { name: 'Whiteboard' }],
        name: 'Hall A',
        resource_type: { name: 'Lecture hall' },
        status: 'active',
      },
    ])
    const lines = csv.split('\r\n')

    expect(lines).toHaveLength(2)
    expect(lines[0]).toBe('"Name","Type","Campus","Building","Capacity","Status","Features"')
    expect(lines[1]).toBe(
      '"Hall A","Lecture hall","Main Campus","Engineering Block","120","active","Projector; Whiteboard"',
    )
  })
})
