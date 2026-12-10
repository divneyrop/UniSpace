import { useCallback, useEffect, useMemo, useState } from 'react'
import api from '../api/client.js'
import './platform-console.css'

const statuses = ['all', 'pending', 'active', 'suspended']

function formatDate(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value))
}

function getAdminUrl() {
  const configured = import.meta.env.VITE_DJANGO_ADMIN_URL
  if (configured) return configured
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'
  return apiBase.replace(/\/api\/v1\/?$/, '/admin/')
}

export default function PlatformConsole({ user }) {
  const [institutions, setInstitutions] = useState([])
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [confirming, setConfirming] = useState(null)
  const [reason, setReason] = useState('')
  const [busyId, setBusyId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [isLoading, setIsLoading] = useState(true)

  const loadInstitutions = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const params = {}
      if (status !== 'all') params.status = status
      if (query) params.search = query
      const { data } = await api.get('platform/institutions/', {
        params,
        skipInstitutionContext: true,
      })
      setInstitutions(data)
    } catch (requestError) {
      setError(requestError.response?.status === 403
        ? 'Your account is not allowed to manage platform institutions.'
        : 'Institutions could not be loaded. Check your connection and try again.')
    } finally {
      setIsLoading(false)
    }
  }, [query, status])

  useEffect(() => { loadInstitutions() }, [loadInstitutions])

  const totals = useMemo(() => institutions.reduce((result, institution) => {
    result[institution.status] = (result[institution.status] ?? 0) + 1
    return result
  }, {}), [institutions])

  function beginStatusChange(institution, nextStatus) {
    setNotice('')
    setReason('')
    setConfirming({ institution, nextStatus })
  }

  async function applyStatusChange() {
    if (!confirming) return
    const { institution, nextStatus } = confirming
    setBusyId(institution.id)
    setError('')
    try {
      await api.post(`platform/institutions/${institution.id}/status/`, {
        status: nextStatus,
        reason: reason.trim(),
      }, { skipInstitutionContext: true })
      setNotice(`${institution.name} is now ${nextStatus}.`)
      setConfirming(null)
      await loadInstitutions()
    } catch (requestError) {
      const rawDetail = requestError.response?.data?.reason
        ?? requestError.response?.data?.status
      const detail = Array.isArray(rawDetail) ? rawDetail[0] : rawDetail
      setError(detail || 'The institution status could not be changed.')
    } finally {
      setBusyId('')
    }
  }

  function submitSearch(event) {
    event.preventDefault()
    setQuery(search.trim())
  }

  const adminUrl = getAdminUrl()

  return (
    <div className="platform-console">
      <header className="platform-page-heading">
        <div>
          <p className="eyebrow">UniSpace operations</p>
          <h1>Platform console</h1>
          <p className="content-intro">
            Review institution setup and manage lifecycle access.
          </p>
        </div>
        <a className="btn btn-outline-secondary platform-admin-link" href={adminUrl} rel="noreferrer" target="_blank">
          Open Django Admin <span aria-hidden="true">↗</span>
        </a>
      </header>

      <div className="platform-trust-note">
        <span aria-hidden="true">i</span>
        <p>
          Signed in as <strong>{user.email}</strong>. Django Admin opens a separate
          sign-in session and still checks its own staff permissions.
        </p>
      </div>

      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {notice && <div className="alert alert-success" role="status">{notice}</div>}

      <section aria-label="Institution overview" className="platform-summary">
        {['pending', 'active', 'suspended'].map((item) => (
          <div className="platform-summary-card" key={item}>
            <span className={`platform-status-dot is-${item}`} />
            <span className="platform-summary-label">{item}</span>
            <strong>{totals[item] ?? 0}</strong>
          </div>
        ))}
        <div className="platform-summary-caption">in current results</div>
      </section>

      <section className="platform-directory" aria-labelledby="platform-directory-title">
        <div className="platform-directory-heading">
          <div>
            <p className="eyebrow">Institution register</p>
            <h2 id="platform-directory-title">Institutions</h2>
          </div>
          <form className="platform-search" onSubmit={submitSearch}>
            <label className="visually-hidden" htmlFor="platform-search">Search institutions</label>
            <input
              className="form-control"
              id="platform-search"
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Name, email, or phone"
              type="search"
              value={search}
            />
            <button className="btn btn-secondary" type="submit">Search</button>
          </form>
        </div>

        <div aria-label="Filter institutions by status" className="platform-filters" role="group">
          {statuses.map((item) => (
            <button
              aria-pressed={status === item}
              className={`platform-filter${status === item ? ' is-active' : ''}`}
              key={item}
              onClick={() => setStatus(item)}
              type="button"
            >
              {item === 'all' ? 'All statuses' : item}
            </button>
          ))}
        </div>

        {confirming && (
          <div className="platform-confirm" role="group" aria-label="Confirm institution status change">
            <div>
              <strong>{confirming.nextStatus === 'suspended' ? 'Suspend' : 'Activate'} {confirming.institution.name}?</strong>
              <p>This changes whether members can use this institution in UniSpace.</p>
            </div>
            {confirming.nextStatus === 'suspended' && (
              <label className="platform-reason-field">
                Reason for suspension
                <textarea
                  className="form-control"
                  maxLength={500}
                  onChange={(event) => setReason(event.target.value)}
                  rows={2}
                  value={reason}
                />
              </label>
            )}
            <div className="platform-confirm-actions">
              <button className="btn btn-outline-secondary" onClick={() => setConfirming(null)} type="button">Cancel</button>
              <button
                className="btn btn-primary"
                disabled={busyId === confirming.institution.id || (confirming.nextStatus === 'suspended' && !reason.trim())}
                onClick={applyStatusChange}
                type="button"
              >
                {busyId ? 'Saving…' : `Confirm ${confirming.nextStatus}`}
              </button>
            </div>
          </div>
        )}

        {isLoading ? (
          <p className="loading-message" role="status">Loading institutions…</p>
        ) : institutions.length ? (
          <div className="platform-institution-list">
            {institutions.map((institution) => (
              <article className="platform-institution-row" key={institution.id}>
                <div className="platform-institution-main">
                  <div className="platform-institution-name-line">
                    <h3>{institution.name}</h3>
                    <span className={`platform-status-stamp is-${institution.status}`}>{institution.status}</span>
                  </div>
                  <p className="platform-institution-contact">
                    {[institution.email, institution.phone].filter(Boolean).join(' · ') || 'No contact details'}
                  </p>
                  <p className="platform-institution-id">Added {formatDate(institution.created_at)} · {institution.id}</p>
                </div>
                <div className="platform-institution-metrics">
                  <span><strong>{institution.campus_count}</strong> campuses</span>
                  <span><strong>{institution.resource_count}</strong> resources</span>
                  <span><strong>{institution.active_member_count}</strong> active members</span>
                </div>
                <div className="platform-institution-actions">
                  {institution.status === 'pending' && (
                    <button className="btn btn-primary btn-sm" onClick={() => beginStatusChange(institution, 'active')} type="button">Activate</button>
                  )}
                  {institution.status === 'active' && (
                    <button className="btn btn-outline-danger btn-sm" onClick={() => beginStatusChange(institution, 'suspended')} type="button">Suspend</button>
                  )}
                  {institution.status === 'suspended' && (
                    <button className="btn btn-outline-secondary btn-sm" onClick={() => beginStatusChange(institution, 'active')} type="button">Reactivate</button>
                  )}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="platform-empty-state">
            <h3>No institutions match this view</h3>
            <p>Try another status or search term. New institutions are provisioned through the operator onboarding workflow.</p>
          </div>
        )}
      </section>
    </div>
  )
}
