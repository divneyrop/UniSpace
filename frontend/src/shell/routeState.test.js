import { afterEach, describe, expect, it } from 'vitest'
import { buildHash, mergeRouteParams, readRoute, updateRouteParams, writeRoute } from './routeState.js'

afterEach(() => {
  window.history.replaceState(null, '', window.location.pathname)
})

describe('route state', () => {
  it('reads the view and params from a deep link', () => {
    expect(readRoute('#/resources?campus_id=campus-1&tab=hierarchy')).toEqual({
      params: { campus_id: 'campus-1', tab: 'hierarchy' },
      view: 'resources',
    })
  })

  it('ignores public auth hashes and empty hashes', () => {
    expect(readRoute('#reset?uid=1&token=abc')).toEqual({ params: {}, view: '' })
    expect(readRoute('')).toEqual({ params: {}, view: '' })
  })

  it('builds a stable hash without empty params', () => {
    expect(buildHash('resources', { campus_id: 'campus-1', page: '', search: '' }))
      .toBe('#/resources?campus_id=campus-1')
  })

  it('writes the route and updates only the given params', () => {
    writeRoute('resources', { campus_id: 'campus-1' })
    expect(window.location.hash).toBe('#/resources?campus_id=campus-1')

    updateRouteParams({ page: '2' })
    expect(readRoute(window.location.hash)).toEqual({
      params: { campus_id: 'campus-1', page: '2' },
      view: 'resources',
    })
  })

  it('drops cleared params when merging', () => {
    expect(mergeRouteParams({ campus_id: 'campus-1', page: '2' }, { page: '' }))
      .toEqual({ campus_id: 'campus-1' })
  })
})
