// Unauthenticated clients hit a shared throttle, and the backend sends
// Retry-After with a 429. Show the real wait instead of "try again later".
export function retryAfterSeconds(error) {
  const value = error?.response?.headers?.['retry-after']
  if (value === undefined || value === null) return null
  const seconds = Number.parseInt(value, 10)
  return Number.isFinite(seconds) && seconds > 0 ? seconds : null
}

export function rateLimitMessage(error) {
  const seconds = retryAfterSeconds(error)
  if (!seconds) return 'Too many requests. Wait a moment and try again.'
  if (seconds === 1) return 'Too many requests. Try again in 1 second.'
  return `Too many requests. Try again in ${seconds} seconds.`
}
