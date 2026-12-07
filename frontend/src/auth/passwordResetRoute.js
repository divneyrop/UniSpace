export function readPublicAuthRoute(hash) {
  const value = String(hash ?? '').replace(/^#/, '')
  const params = new URLSearchParams(value)
  const invitationToken = params.get('invite')
  if (invitationToken) return { type: 'invite', token: invitationToken }
  if (value === 'reset' || value.startsWith('reset?')) return { type: 'reset' }
  return { type: 'login' }
}

export function readPasswordResetCredentials(hash) {
  const value = String(hash ?? '').replace(/^#/, '')
  if (value !== 'reset' && !value.startsWith('reset?')) return null
  const query = value.startsWith('reset?') ? value.slice('reset?'.length) : ''
  const params = new URLSearchParams(query)
  return {
    uid: params.get('uid') ?? '',
    token: params.get('token') ?? '',
  }
}

export function clearPublicHash() {
  window.history.replaceState(
    null,
    '',
    `${window.location.pathname}${window.location.search}`,
  )
}
