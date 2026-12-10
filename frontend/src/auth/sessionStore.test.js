import { afterEach, describe, expect, it } from 'vitest'
import {
  clearStoredSession,
  readStoredInstitutionId,
  readStoredTokens,
  writeStoredInstitutionId,
  writeStoredTokens,
} from './sessionStore.js'

const tokens = { access: 'access-token', refresh: 'refresh-token' }

afterEach(() => {
  window.sessionStorage.clear()
})

describe('session storage', () => {
  it('keeps a token pair across a reload', () => {
    writeStoredTokens(tokens)
    expect(readStoredTokens()).toEqual(tokens)
  })

  it('rejects malformed stored tokens', () => {
    window.sessionStorage.setItem('unispace.session.tokens', '{"access":"only"}')
    expect(readStoredTokens()).toBeNull()
    window.sessionStorage.setItem('unispace.session.tokens', 'not json')
    expect(readStoredTokens()).toBeNull()
  })

  it('remembers the active institution and clears the whole session', () => {
    writeStoredInstitutionId('institution-1')
    expect(readStoredInstitutionId()).toBe('institution-1')

    writeStoredTokens(tokens)
    clearStoredSession()
    expect(readStoredTokens()).toBeNull()
    expect(readStoredInstitutionId()).toBeNull()
  })
})
