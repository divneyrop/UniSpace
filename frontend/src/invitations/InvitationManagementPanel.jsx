import { useEffect, useRef, useState } from 'react'
import api from '../api/client.js'
import { canManageCampusResources, roleLabel } from '../auth/roles.js'
import AccessNotice from '../shell/AccessNotice.jsx'

// A Campus Manager may invite Lecturers and Students, and only to campuses
// they are assigned to. The backend enforces the same rule.
const invitationRoles = {
  institution_admin: ['institution_admin', 'campus_manager', 'lecturer', 'student'],
  campus_manager: ['lecturer', 'student'],
}

const roleOptions = Object.fromEntries(
  Object.entries(invitationRoles).map(([role, values]) => [
    role,
    values.map((value) => [value, roleLabel(value)]),
  ]),
)

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') {
    return detail
  }
  if (error.response?.data) {
    return JSON.stringify(error.response.data)
  }
  return 'Could not reach UniSpace. Check that the backend is running.'
}

function getResults(data) {
  return data.results ?? data
}

function deliveryMessage(status, action) {
  if (status === 'failed') {
    return action === 'resend'
      ? 'Invitation email delivery failed. Check mail configuration before resending.'
      : 'Invitation created, but email delivery failed. Check mail configuration and resend.'
  }
  if (status === 'pending') return 'Invitation created; email delivery is pending.'
  if (status === 'sent') {
    return action === 'resend'
      ? 'Invitation email sent again.'
      : 'Invitation sent. The account will activate after acceptance.'
  }
  return 'Invitation created, but delivery status is unavailable.'
}

function deliveryStatusLabel(status) {
  if (status === 'sent') return 'Email sent'
  if (status === 'pending') return 'Email pending'
  if (status === 'failed') return 'Email failed — resend to issue a fresh link'
  return 'Email status unavailable'
}

function CampusSelector({ campuses, id, label, onChange, required, value }) {
  const [open, setOpen] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const buttonRef = useRef(null)
  const listRef = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setOpen(false)
        buttonRef.current?.focus()
      }
    }
    document.addEventListener('keydown', closeOnEscape)
    listRef.current?.focus()
    return () => document.removeEventListener('keydown', closeOnEscape)
  }, [open])

  function toggleCampus(campusId) {
    const next = value.includes(campusId)
      ? value.filter((item) => item !== campusId)
      : [...value, campusId]
    onChange(next)
    setAnnouncement(`${next.length} campus${next.length === 1 ? '' : 'es'} selected`)
  }

  return (
    <div className="campus-selector" aria-labelledby={`${id}-label`}>
      <span className="campus-selector-label" id={`${id}-label`}>{label}</span>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        className="campus-selector-button"
        onClick={() => setOpen((current) => !current)}
        ref={buttonRef}
        type="button"
      >
        {value.length} selected
      </button>
      <span aria-live="polite" className="campus-selector-live" role="status">
        {announcement}
      </span>
      {open && (
        <ul
          aria-label={label}
          aria-multiselectable="true"
          className="campus-selector-list"
          ref={listRef}
          role="listbox"
          tabIndex={-1}
        >
          {campuses.map((campus) => (
            <li
              aria-selected={value.includes(campus.id)}
              className="campus-selector-option"
              key={campus.id}
              role="option"
            >
              <label>
                <input
                  checked={value.includes(campus.id)}
                  onChange={() => toggleCampus(campus.id)}
                  type="checkbox"
                />
                <span>{campus.name}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {required && value.length === 0 && (
        <small className="text-danger" role="alert">Select at least one campus.</small>
      )}
    </div>
  )
}

export default function InvitationManagementPanel({ institutionId, role }) {
  const [campuses, setCampuses] = useState([])
  const [invitations, setInvitations] = useState([])
  const [inviteRole, setInviteRole] = useState('student')
  const [campusIds, setCampusIds] = useState([])
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [busyInvitationId, setBusyInvitationId] = useState(null)

  async function loadData() {
    const [campusResponse, invitationResponse] = await Promise.all([
      api.get('campuses/'),
      api.get('invitations/'),
    ])
    setCampuses(getResults(campusResponse.data))
    setInvitations(getResults(invitationResponse.data))
  }

  useEffect(() => {
    let cancelled = false
    Promise.all([api.get('campuses/'), api.get('invitations/')])
      .then(([campusResponse, invitationResponse]) => {
        if (!cancelled) {
          setCampuses(getResults(campusResponse.data))
          setInvitations(getResults(invitationResponse.data))
          setIsLoading(false)
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(getErrorMessage(requestError))
          setIsLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [institutionId, role])

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setIsSubmitting(true)
    const form = event.currentTarget
    const formData = new FormData(form)

    try {
      const { data } = await api.post('invitations/', {
        email: formData.get('email'),
        role: inviteRole,
        campus_ids: campusIds,
      })
      form.reset()
      setCampusIds([])
      setSuccess(deliveryMessage(data.email_delivery_status, 'create'))
      await loadData()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  async function runAction(invitation, action) {
    setError('')
    setSuccess('')
    setBusyInvitationId(invitation.id)
    try {
      const { data } = await api.post(`invitations/${invitation.id}/${action}/`)
      setSuccess(
        action === 'resend'
          ? deliveryMessage(data.email_delivery_status, action)
          : 'Invitation revoked.',
      )
      await loadData()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusyInvitationId(null)
    }
  }

  const requiresCampus = role === 'campus_manager' || inviteRole === 'campus_manager'

  if (!canManageCampusResources(role)) {
    return (
      <AccessNotice
        eyebrow="Tenant onboarding"
        message="Only Institution Admins and Campus Managers can invite people to this institution."
        title="Invitation access restricted"
      />
    )
  }

  return (
          <div className="invitation-management invitation-workspace">
      <p className="eyebrow">Tenant onboarding</p>
      <h1>Invitations</h1>
      <p className="content-intro">
        Invite people into this institution. Membership becomes active only
        after the invitee accepts.
      </p>

      {error && <p className="notice error-notice" role="alert">{error}</p>}
      {success && <p className="notice success-notice" role="status">{success}</p>}

      <section className="management-section invitation-create">
        <h2>Send an invitation</h2>
        <form className="management-form" onSubmit={handleSubmit}>
          <label>
            Institutional email
            <input autoComplete="email" name="email" required type="email" />
          </label>
          <label>
            Role
            <select
              onChange={(event) => {
                setInviteRole(event.target.value)
                setCampusIds([])
              }}
              value={inviteRole}
            >
              {(roleOptions[role] ?? []).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            <small className="invitation-role-help">
              {role === 'campus_manager'
                ? 'Campus Managers can invite Students and Lecturers only, and must assign at least one campus.'
                : 'Campus Manager invitations require campus assignment.'}
            </small>
          </label>
          {campuses.length > 0 && (
            <CampusSelector
              campuses={campuses}
              id="invitation-campus"
              label={role === 'campus_manager' ? 'Assigned campuses' : 'Campus association (optional)'}
              onChange={setCampusIds}
              required={requiresCampus}
              value={campusIds}
            />
          )}
          {requiresCampus && campuses.length === 0 && (
            <p className="management-empty">
              Create and assign a campus before inviting a Campus Manager.
            </p>
          )}
          <button
            className="secondary-button"
            disabled={isSubmitting || (requiresCampus && campusIds.length === 0)}
            type="submit"
          >
            {isSubmitting ? 'Sending…' : 'Send invitation'}
          </button>
        </form>
      </section>

      <section className="management-section invitation-list-section">
        <h2>Sent invitations</h2>
        {isLoading ? (
          <p className="loading-message">Loading invitations…</p>
        ) : invitations.length === 0 ? (
          <p className="management-empty">No invitations yet.</p>
        ) : (
          <ul className="invitation-list">
            {invitations.map((invitation) => (
              <li key={invitation.id}>
                <div>
                  <strong>{invitation.email}</strong>
                  <span className="invitation-role">
                    {roleLabel(invitation.role)}
                  </span>
                  <small>
                    <span className={`invitation-status-badge is-${invitation.status}`}>{invitation.status}</span>
                    {' · '}
                    <span
                      className={
                        invitation.email_delivery_status === 'failed'
                          ? 'invitation-delivery-failed'
                          : 'invitation-delivery-status'
                      }
                    >
                      {deliveryStatusLabel(invitation.email_delivery_status)}
                    </span>
                    {invitation.campuses.length
                      ? ` · ${invitation.campuses.map((campus) => campus.name).join(', ')}`
                      : ''}
                    {' · Expires '}
                    {new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(invitation.expires_at))}
                  </small>
                </div>
                {invitation.status === 'pending' && (
                  <div className="invitation-actions">
                    <button
                      className="text-button"
                      disabled={busyInvitationId === invitation.id}
                      onClick={() => runAction(invitation, 'resend')}
                      type="button"
                    >
                      Resend
                    </button>
                    <button
                      className="text-button"
                      disabled={busyInvitationId === invitation.id}
                      onClick={() => runAction(invitation, 'revoke')}
                      type="button"
                    >
                      Revoke
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
