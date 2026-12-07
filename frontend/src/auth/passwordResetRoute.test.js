import { describe, expect, it } from 'vitest'
import { readPasswordResetCredentials, readPublicAuthRoute } from './passwordResetRoute.js'

describe('public authentication hash routing', () => {
  it('keeps invitation links on the invitation route', () => {
    expect(readPublicAuthRoute('#invite=invitation-token')).toEqual({
      type: 'invite',
      token: 'invitation-token',
    })
  })

  it('recognizes the email password-reset link format', () => {
    const hash = '#reset?uid=user-encoded-id&token=single-use-token'
    expect(readPublicAuthRoute(hash)).toEqual({ type: 'reset' })
    expect(readPasswordResetCredentials(hash)).toEqual({
      uid: 'user-encoded-id',
      token: 'single-use-token',
    })
  })

  it('does not interpret invitation or unrelated hashes as reset credentials', () => {
    expect(readPasswordResetCredentials('#invite=invitation-token')).toBeNull()
    expect(readPublicAuthRoute('#overview')).toEqual({ type: 'login' })
  })

  it('gives invitation routes precedence if a hash contains both route keys', () => {
    expect(readPublicAuthRoute('#invite=invitation-token&reset?uid=uid&token=token')).toEqual({
      type: 'invite',
      token: 'invitation-token',
    })
  })
})
