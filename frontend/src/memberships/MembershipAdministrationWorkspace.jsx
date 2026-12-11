import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { rateLimitMessage } from '../api/rateLimit.js'
import { canManageInstitutionCatalog, roleLabels } from '../auth/roles.js'
import AccessNotice from '../shell/AccessNotice.jsx'

const roles = Object.entries(roleLabels)

function errorMessage(error) {
  const data = error.response?.data
  const code = data?.code
  if (code === 'last_institution_admin') {
    return 'The last active Institution Admin cannot be demoted or suspended.'
  }
  if (code === 'self_administration_not_allowed') {
    return 'You cannot change your own role or suspend your own membership.'
  }
  if (code === 'invitation_required') {
    return 'This invited membership must accept its invitation before its status can change.'
  }
  if (typeof data?.detail === 'string') return data.detail
  if (data && typeof data === 'object') {
    const messages = Object.entries(data)
      .filter(([key]) => key !== 'code')
      .flatMap(([field, value]) => (Array.isArray(value) ? value : [value])
        .filter((item) => typeof item === 'string')
        .map((item) => field === 'detail' ? item : `${field}: ${item}`))
    if (messages.length) return messages.join(' ')
  }
  if (error.response?.status === 403) {
    return 'You do not have permission to manage memberships in this institution.'
  }
  if (error.response?.status === 404) {
    return 'This membership is no longer available in the active institution.'
  }
  if (error.response?.status === 429) {
    return rateLimitMessage(error)
  }
  if (!error.response) return 'Could not reach UniSpace. Check your connection and try again.'
  return 'Could not complete the membership request. Please try again.'
}

function getRows(data) {
  return data.results ?? data
}

function displayName(membership) {
  return [membership.first_name, membership.last_name].filter(Boolean).join(' ')
    || membership.user_email
}

function formatDate(value) {
  if (!value) return 'Not yet joined'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

function auditDescription(event) {
  if (event.action === 'membership.role_changed') {
    return `Role changed from ${roleLabels[event.metadata.from_role] ?? event.metadata.from_role} to ${roleLabels[event.metadata.to_role] ?? event.metadata.to_role}.`
  }
  if (event.action === 'membership.suspended') return 'Membership suspended.'
  if (event.action === 'membership.reactivated') return 'Membership reactivated.'
  return event.action.replaceAll('.', ' ')
}

export default function MembershipAdministrationWorkspace({
  institutionId,
  role,
  currentUserEmail,
}) {
  const canManage = canManageInstitutionCatalog(role)
  const [memberships, setMemberships] = useState([])
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', role: '', status: '' })
  const [searchDraft, setSearchDraft] = useState('')
  const [roleDraft, setRoleDraft] = useState('')
  const [statusDraft, setStatusDraft] = useState('')
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [listRevision, setListRevision] = useState(0)
  const [selectedId, setSelectedId] = useState('')
  const [selectedMembership, setSelectedMembership] = useState(null)
  const [selectedRole, setSelectedRole] = useState('')
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [auditEvents, setAuditEvents] = useState([])
  const [auditError, setAuditError] = useState('')
  const [campuses, setCampuses] = useState([])
  const [selectedCampusIds, setSelectedCampusIds] = useState([])
  const [detailRevision, setDetailRevision] = useState(0)
  const [actionBusy, setActionBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!institutionId || !canManage) return undefined
    let current = true
    const params = { page }
    if (filters.search) params.search = filters.search
    if (filters.role) params.role = filters.role
    if (filters.status) params.status = filters.status
    api.get('memberships/', { params }).then(({ data }) => {
      if (!current) return
      setMemberships(getRows(data))
      setCount(data.count ?? getRows(data).length)
      setListError('')
      setListLoading(false)
    }).catch((error) => {
      if (!current) return
      setListError(errorMessage(error))
      setListLoading(false)
    })
    return () => { current = false }
  }, [canManage, filters, institutionId, listRevision, page])

  useEffect(() => {
    if (!selectedId || !institutionId || !canManage) return undefined
    let current = true
    Promise.allSettled([
      api.get(`memberships/${selectedId}/`),
      api.get('audit-events/', {
        params: {
          object_type: 'institution_membership',
          object_id: selectedId,
        },
      }),
    ]).then(([detailResult, auditResult]) => {
      if (!current) return
      if (detailResult.status === 'fulfilled') {
        setSelectedMembership(detailResult.value.data)
        setSelectedRole(detailResult.value.data.role)
        setSelectedCampusIds((detailResult.value.data.campus_assignments ?? []).map((campus) => campus.id))
        setDetailError('')
      } else {
        setDetailError(errorMessage(detailResult.reason))
      }
      if (auditResult.status === 'fulfilled') {
        setAuditEvents(getRows(auditResult.value.data))
        setAuditError('')
      } else {
        setAuditError(errorMessage(auditResult.reason))
      }
      setDetailLoading(false)
    })
    return () => { current = false }
  }, [canManage, detailRevision, institutionId, selectedId])

  useEffect(() => {
    if (!institutionId || !canManage) return undefined
    let current = true
    api.get('campuses/').then(({ data }) => {
      if (current) setCampuses(data.results ?? data)
    }).catch(() => {
      if (current) setCampuses([])
    })
    return () => { current = false }
  }, [canManage, institutionId])

  function retryList() {
    setListError('')
    setListLoading(true)
    setListRevision((value) => value + 1)
  }

  function applyFilters(event) {
    event.preventDefault()
    setSelectedId('')
    setSelectedMembership(null)
    setSearchDraft(searchDraft.trim())
    setPage(1)
    setListLoading(true)
    setListError('')
    setFilters({ search: searchDraft.trim(), role: roleDraft, status: statusDraft })
  }

  function clearFilters() {
    setSearchDraft('')
    setRoleDraft('')
    setStatusDraft('')
    setFilters({ search: '', role: '', status: '' })
    setPage(1)
    setSelectedId('')
    setSelectedMembership(null)
    setListLoading(true)
    setListError('')
    setListRevision((value) => value + 1)
  }

  function selectMembership(membership) {
    if (selectedId === membership.id) {
      setDetailLoading(true)
      setDetailError('')
      setDetailRevision((value) => value + 1)
      return
    }
    setSelectedId(membership.id)
    setSelectedMembership(null)
    setSelectedRole(membership.role)
    setDetailLoading(true)
    setDetailError('')
    setAuditEvents([])
    setAuditError('')
    setActionError('')
    setNotice('')
  }

  async function performAction(action, target) {
    setActionBusy(true)
    setActionError('')
    setNotice('')
    try {
      const response = action === 'role'
        ? await api.patch(`memberships/${selectedId}/`, { role: target })
        : await api.post(`memberships/${selectedId}/${action}/`)
      setSelectedMembership(response.data)
      setSelectedRole(response.data.role)
      setNotice(action === 'role'
        ? 'Membership role updated.'
        : action === 'suspend' ? 'Membership suspended.' : 'Membership reactivated.')
      setListLoading(true)
      setListRevision((value) => value + 1)
      setDetailLoading(true)
      setDetailRevision((value) => value + 1)
    } catch (error) {
      setActionError(errorMessage(error))
    } finally {
      setActionBusy(false)
    }
  }

  function changeRole(event) {
    event.preventDefault()
    if (!selectedMembership || selectedRole === selectedMembership.role || actionBusy) return
    const assignmentImpact = selectedMembership.role === 'campus_manager'
      && selectedRole !== 'campus_manager'
      ? ' Their campus assignments will be removed.'
      : ''
    const confirmed = window.confirm(
      `Change ${selectedMembership.user_email}'s role from ${roleLabels[selectedMembership.role]} to ${roleLabels[selectedRole]}?${assignmentImpact}`,
    )
    if (confirmed) performAction('role', selectedRole)
  }

  function changeStatus(action) {
    if (!selectedMembership || actionBusy) return
    const message = action === 'suspend'
      ? `Suspend ${selectedMembership.user_email}? They will lose access to this institution immediately.`
      : `Reactivate ${selectedMembership.user_email} and restore their access to this institution?`
    if (window.confirm(message)) performAction(action)
  }

  async function saveCampusAssignments(event) {
    event.preventDefault()
    if (!selectedMembership || selectedMembership.role !== 'campus_manager' || actionBusy) return
    const existing = selectedMembership.campus_assignments ?? []
    const existingIds = existing.map((campus) => campus.id)
    const addIds = selectedCampusIds.filter((id) => !existingIds.includes(id))
    const remove = existing.filter((campus) => !selectedCampusIds.includes(campus.id))
    setActionBusy(true)
    setActionError('')
    setNotice('')
    try {
      for (const campusId of addIds) {
        await api.post('campus-assignments/', { membership_id: selectedId, campus_id: campusId })
      }
      for (const campus of remove) {
        if (!campus.assignment_id) throw new Error('Assignment identity unavailable. Refresh the membership and retry.')
        await api.delete(`campus-assignments/${campus.assignment_id}/`)
      }
      setNotice('Campus assignments updated.')
      setDetailLoading(true)
      setDetailRevision((value) => value + 1)
    } catch (error) {
      setActionError(errorMessage(error))
    } finally {
      setActionBusy(false)
    }
  }

  if (!institutionId) {
    return <p className="notice" role="alert">Select an active institution to manage its memberships.</p>
  }
  if (!canManage) {
    return (
      <AccessNotice
        eyebrow="Institution administration"
        message="Institution Admin access is required to manage memberships."
        title="Membership access restricted"
      />
    )
  }

  const pageCount = Math.max(1, Math.ceil(count / 20))
  const selectedIsSelf = selectedMembership?.user_email === currentUserEmail

  return (
    <section className="membership-workspace" aria-labelledby="membership-title">
      <p className="eyebrow">Institution administration</p>
      <h1 id="membership-title">Memberships</h1>
      <p className="content-intro">
        Review institutional access, update member roles, and suspend or restore access.
      </p>

      <div className="membership-layout">
      <section className="membership-panel card" aria-labelledby="membership-directory-title">
        <div className="membership-panel-heading">
          <div>
            <span className="summary-label">Institution directory</span>
            <h2 id="membership-directory-title">{count} {count === 1 ? 'member' : 'members'}</h2>
          </div>
        </div>
        <form className="membership-filters" onSubmit={applyFilters}>
          <label className="membership-search-field" htmlFor="membership-search">
            Search members
            <input
              className="form-control"
              id="membership-search"
              onChange={(event) => setSearchDraft(event.target.value)}
              placeholder="Name or email"
              type="search"
              value={searchDraft}
            />
          </label>
          <label htmlFor="membership-role-filter">
            Role
            <select className="form-select" id="membership-role-filter" onChange={(event) => setRoleDraft(event.target.value)} value={roleDraft}>
              <option value="">All roles</option>
              {roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label htmlFor="membership-status-filter">
            Status
            <select className="form-select" id="membership-status-filter" onChange={(event) => setStatusDraft(event.target.value)} value={statusDraft}>
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="suspended">Suspended</option>
              <option value="invited">Invited</option>
            </select>
          </label>
          <button className="btn btn-outline-secondary align-self-end" type="submit">Apply filters</button>
          <button className="btn btn-outline-secondary align-self-end" onClick={clearFilters} type="button">Clear filters</button>
        </form>

        {listError && <div className="alert alert-danger" role="alert">{listError}<button className="btn btn-sm btn-outline-danger ms-3" onClick={retryList} type="button">Try again</button></div>}
        {listLoading ? (
          <p className="notice" role="status">Loading memberships…</p>
        ) : memberships.length ? (
          <div className="table-responsive membership-table-wrap">
            <table className="table align-middle membership-table">
              <thead><tr><th scope="col">Member</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">Joined</th><th scope="col"><span className="visually-hidden">Details</span></th></tr></thead>
              <tbody>
                {memberships.map((membership) => (
                  <tr className={selectedId === membership.id ? 'is-selected' : ''} key={membership.id}>
                    <td><strong>{displayName(membership)}</strong><small>{membership.user_email}</small></td>
                    <td>{roleLabels[membership.role] ?? membership.role}</td>
                    <td><span className={`membership-status is-${membership.status}`}>{membership.status}</span></td>
                    <td>{formatDate(membership.joined_at)}</td>
                    <td><button aria-pressed={selectedId === membership.id} aria-label={`View ${displayName(membership)}`} className="btn btn-sm btn-outline-secondary" onClick={() => selectMembership(membership)} type="button">View</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="membership-empty">
            <p className="notice mb-0">No memberships match these filters.</p>
            <button className="btn btn-outline-secondary btn-sm" onClick={clearFilters} type="button">Clear filters</button>
          </div>
        )}

        {!listLoading && count > 20 && (
          <nav className="membership-pagination" aria-label="Membership pages">
            <button className="btn btn-sm btn-outline-secondary" disabled={page <= 1} onClick={() => { setPage((value) => value - 1); setListLoading(true); setSelectedId('') }} type="button">Previous</button>
            <span>Page {page} of {pageCount}</span>
            <button className="btn btn-sm btn-outline-secondary" disabled={page >= pageCount} onClick={() => { setPage((value) => value + 1); setListLoading(true); setSelectedId('') }} type="button">Next</button>
          </nav>
        )}
      </section>

      {!selectedId && (
        <section className="membership-panel membership-detail card membership-detail-empty" aria-labelledby="membership-detail-empty-title">
          <span className="summary-label">Membership record</span>
          <h2 id="membership-detail-empty-title">Select a member</h2>
          <p className="notice mb-0">Choose a member from the directory to inspect details and activity.</p>
        </section>
      )}
      {selectedId && (
        <section className="membership-panel membership-detail card" aria-labelledby="membership-detail-title">
          {detailLoading ? (
            <p className="notice" role="status">Loading member details…</p>
          ) : detailError ? (
            <div className="alert alert-danger" role="alert">{detailError}<button className="btn btn-sm btn-outline-danger ms-3" onClick={() => { setDetailError(''); setDetailLoading(true); setDetailRevision((value) => value + 1) }} type="button">Try again</button></div>
          ) : selectedMembership ? (
            <>
              <div className="membership-detail-heading">
                <div>
                  <span className="summary-label">Membership record</span>
                  <h2 id="membership-detail-title">{displayName(selectedMembership)}</h2>
                  <p>{selectedMembership.user_email}</p>
                </div>
                <span className={`membership-status is-${selectedMembership.status}`}>{selectedMembership.status}</span>
              </div>

              {actionError && <div className="alert alert-danger" role="alert">{actionError}</div>}
              {notice && <div className="alert alert-success" role="status">{notice}</div>}

              <div className="membership-detail-grid">
                <div><span className="summary-label">Joined</span><strong>{formatDate(selectedMembership.joined_at)}</strong></div>
                <div><span className="summary-label">Campus assignments</span>
                  {selectedMembership.campus_assignments.length ? (
                    <ul className="membership-campus-list">
                      {selectedMembership.campus_assignments.map((campus) => <li key={campus.id}>{campus.name}<small>{campus.status}</small></li>)}
                    </ul>
                  ) : <strong>No campus assignments</strong>}
                </div>
              </div>

              {selectedMembership.role === 'campus_manager' && (
                <form className="membership-campus-assignment-form" onSubmit={saveCampusAssignments}>
                  <div>
                    <span className="summary-label">Campus Manager scope</span>
                    <p>Select the campuses this manager can access. Unchecked campuses will be revoked.</p>
                  </div>
                  <div className="membership-campus-assignment-list">
                    {campuses.map((campus) => (
                      <label key={campus.id}>
                        <input
                          checked={selectedCampusIds.includes(campus.id)}
                          disabled={actionBusy || (campus.status !== 'active' && !selectedCampusIds.includes(campus.id))}
                          onChange={(event) => setSelectedCampusIds((current) => event.target.checked
                            ? [...current, campus.id]
                            : current.filter((id) => id !== campus.id))}
                          type="checkbox"
                        />
                        <span>{campus.name}</span>
                        {campus.status !== 'active' && <small>{campus.status}</small>}
                      </label>
                    ))}
                  </div>
                  <button className="btn btn-primary btn-sm" disabled={actionBusy || selectedMembership.status !== 'active'} type="submit">
                    {actionBusy ? 'Saving…' : 'Save campus access'}
                  </button>
                  {selectedMembership.status !== 'active' && <small>Reactivate this membership before changing campus access.</small>}
                </form>
              )}

              <div className="membership-actions">
                <form className="membership-role-form" onSubmit={changeRole}>
                  <label htmlFor="membership-role-edit">Role</label>
                  <select className="form-select" disabled={actionBusy} id="membership-role-edit" onChange={(event) => setSelectedRole(event.target.value)} value={selectedRole}>
                    {roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                  <button className="btn btn-primary" disabled={actionBusy || selectedRole === selectedMembership.role} type="submit">Save role</button>
                  <small className="membership-role-help">
                    {selectedRole === 'campus_manager'
                      ? 'Campus assignments control this member\'s campus scope.'
                      : selectedMembership.role === 'campus_manager' && selectedRole !== 'campus_manager'
                        ? 'Changing away from Campus Manager removes their campus assignments in the same transaction.'
                        : ''}
                  </small>
                </form>
                {selectedMembership.status === 'active' ? (
                  <button className="btn btn-outline-danger" disabled={actionBusy || selectedIsSelf} onClick={() => changeStatus('suspend')} type="button">Suspend access</button>
                ) : selectedMembership.status === 'suspended' ? (
                  <button className="btn btn-outline-secondary" disabled={actionBusy || selectedIsSelf} onClick={() => changeStatus('reactivate')} type="button">Reactivate access</button>
                ) : (
                  <p className="membership-invited-note">This member must accept their invitation before their access status can change.</p>
                )}
                {selectedIsSelf && <p className="membership-invited-note">This is your own membership. The server will block self-administration.</p>}
              </div>

              <section className="membership-audit" aria-labelledby="membership-audit-title">
                <div className="membership-audit-heading">
                  <div><span className="summary-label">Immutable history</span><h3 id="membership-audit-title">Membership activity</h3></div>
                </div>
                {auditError ? <p className="alert alert-warning" role="alert">{auditError}</p> : auditEvents.length ? (
                  <ol className="membership-audit-list">
                    {auditEvents.map((event) => (
                      <li key={event.id}>
                        <strong>{auditDescription(event)}</strong>
                        <span>{event.actor_email || 'System'} · {formatDate(event.created_at)}</span>
                      </li>
                    ))}
                  </ol>
                ) : <p className="notice mb-0">No audit events are recorded for this membership.</p>}
              </section>
            </>
          ) : null}
        </section>
      )}
      </div>
    </section>
  )
}
