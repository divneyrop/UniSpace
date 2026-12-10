import { describe, expect, it } from 'vitest'
import { rateLimitMessage, retryAfterSeconds } from './rateLimit.js'

function tooMany(header) {
  return { response: { headers: { 'retry-after': header }, status: 429 } }
}

describe('rate limit messages', () => {
  it('reads Retry-After seconds', () => {
    expect(retryAfterSeconds(tooMany('30'))).toBe(30)
    expect(retryAfterSeconds({ response: { headers: {}, status: 429 } })).toBeNull()
    expect(retryAfterSeconds({})).toBeNull()
  })

  it('tells the user how long to wait', () => {
    expect(rateLimitMessage(tooMany('30'))).toBe('Too many requests. Try again in 30 seconds.')
    expect(rateLimitMessage(tooMany('1'))).toBe('Too many requests. Try again in 1 second.')
    expect(rateLimitMessage(tooMany(undefined))).toBe('Too many requests. Wait a moment and try again.')
  })
})
