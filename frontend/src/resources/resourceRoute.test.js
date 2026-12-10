import { describe, expect, it } from 'vitest'
import { buildResourceRoute, readResourceRoute } from './resourceRoute.js'

describe('resource route params', () => {
  it('reads valid filters, sort and the open resource', () => {
    const state = readResourceRoute({
      available_from: '2026-02-02T09:00:00+03:00',
      available_to: '2026-02-02T11:00:00+03:00',
      campus_id: 'campus-1',
      ordering: '-capacity',
      page: '2',
      resource: 'resource-1',
      search: 'Lab',
      tab: 'resources',
    })

    expect(state.dropped).toBe(false)
    expect(state.filters).toMatchObject({
      available_from: '2026-02-02T09:00:00+03:00',
      campus_id: 'campus-1',
      search: 'Lab',
    })
    expect(state.page).toBe(2)
    expect(state.ordering).toBe('-capacity')
    expect(state.resourceId).toBe('resource-1')
  })

  it('ignores unknown tabs, bad status and out-of-range pages', () => {
    const state = readResourceRoute({ page: '-3', status: 'deleted', tab: 'secrets' })

    expect(state.tab).toBe('resources')
    expect(state.filters.status).toBe('')
    expect(state.page).toBe(1)
    expect(state.dropped).toBe(true)
  })

  it('drops one-sided and malformed availability windows', () => {
    const oneSided = readResourceRoute({ available_from: '2026-02-02T09:00:00+03:00' })
    expect(oneSided.filters.available_from).toBe('')
    expect(oneSided.dropped).toBe(true)

    const malformed = readResourceRoute({
      available_from: 'not-a-date',
      available_to: 'also-not-a-date',
    })
    expect(malformed.filters.available_from).toBe('')
    expect(malformed.dropped).toBe(true)
  })

  it('builds a short link and leaves defaults out', () => {
    expect(buildResourceRoute({
      filters: { ...readResourceRoute({}).filters, campus_id: 'campus-1' },
      ordering: '',
      page: 1,
      resourceId: '',
      tab: 'resources',
    })).toEqual({ campus_id: 'campus-1' })
  })
})
