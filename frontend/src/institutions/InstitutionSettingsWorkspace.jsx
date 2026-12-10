import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { rateLimitMessage } from '../api/rateLimit.js'
import { canManageInstitutionCatalog } from '../auth/roles.js'
import CampusTimezoneSettings from './CampusTimezoneSettings.jsx'

function getErrorMessage(error, saving = false) {
  const data = error.response?.data
  if (!error.response) return 'Could not reach UniSpace. Check your connection and try again.'
  if (error.response.status === 403) {
    return saving
      ? 'You do not have permission to update institution settings.'
      : 'This institution is not available in your current membership context.'
  }
  if (error.response.status === 404) {
    return 'This institution is not available in your active institution context.'
  }
  if (error.response.status === 429) {
    return rateLimitMessage(error)
  }
  if (typeof data?.detail === 'string') return data.detail
  if (data && typeof data === 'object') {
    const messages = Object.entries(data)
      .flatMap(([field, value]) => (Array.isArray(value) ? value : [value])
        .filter((item) => typeof item === 'string')
        .map((item) => field === 'detail' ? item : `${field}: ${item}`))
    if (messages.length) return messages.join(' ')
  }
  return 'Could not save institution settings. Please try again.'
}

function toDraft(institution) {
  return {
    name: institution.name ?? '',
    email: institution.email ?? '',
    phone: institution.phone ?? '',
    max_booking_duration_minutes: institution.max_booking_duration_minutes ?? '',
    max_advance_booking_days: institution.max_advance_booking_days ?? '',
  }
}

function validateCaps(draft, institution) {
  const errors = {}
  const fields = [
    ['max_booking_duration_minutes', institution.platform_max_booking_duration_minutes],
    ['max_advance_booking_days', institution.platform_max_advance_booking_days],
  ]
  for (const [field, maximum] of fields) {
    const value = draft[field]
    if (value === '') continue
    const number = Number(value)
    if (!Number.isInteger(number) || number < 1 || number > maximum) {
      errors[field] = `Enter a whole number from 1 to ${maximum}, or leave blank to inherit the platform maximum.`
    }
  }
  return errors
}

function toPayload(draft) {
  return {
    name: draft.name.trim(),
    email: draft.email.trim(),
    phone: draft.phone.trim(),
    max_booking_duration_minutes: draft.max_booking_duration_minutes === ''
      ? null
      : Number(draft.max_booking_duration_minutes),
    max_advance_booking_days: draft.max_advance_booking_days === ''
      ? null
      : Number(draft.max_advance_booking_days),
  }
}

export default function InstitutionSettingsWorkspace({ institutionId, role }) {
  const canEdit = canManageInstitutionCatalog(role)
  const [institution, setInstitution] = useState(null)
  const [draft, setDraft] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [saveError, setSaveError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    api.get(`institutions/${institutionId}/`).then(({ data }) => {
      if (!current) return
      setInstitution(data)
      setDraft(toDraft(data))
      setLoadError('')
      setLoading(false)
    }).catch((error) => {
      if (!current) return
      setLoadError(getErrorMessage(error))
      setLoading(false)
    })
    return () => { current = false }
  }, [institutionId, revision])

  function retryLoading() {
    setLoadError('')
    setLoading(true)
    setRevision((value) => value + 1)
  }

  function updateDraft(event) {
    const { name, value } = event.target
    setDraft((current) => ({ ...current, [name]: value }))
    setFieldErrors((current) => ({ ...current, [name]: undefined }))
    setSaveError('')
    setNotice('')
  }

  async function saveSettings(event) {
    event.preventDefault()
    if (!canEdit || saving || !draft || !institution) return
    const errors = validateCaps(draft, institution)
    setFieldErrors(errors)
    setSaveError('')
    setNotice('')
    if (Object.keys(errors).length) return

    setSaving(true)
    try {
      const { data } = await api.patch(
        `institutions/${institutionId}/`,
        toPayload(draft),
      )
      setInstitution(data)
      setDraft(toDraft(data))
      setFieldErrors({})
      setNotice('Institution settings saved.')
    } catch (error) {
      const responseErrors = error.response?.data
      if (responseErrors && typeof responseErrors === 'object') {
        const nextFieldErrors = Object.fromEntries(
          Object.entries(responseErrors).map(([field, value]) => [
            field,
            (Array.isArray(value) ? value : [value])
              .filter((item) => typeof item === 'string')
              .join(' '),
          ]).filter(([field, message]) => field !== 'detail' && message),
        )
        setFieldErrors(nextFieldErrors)
      }
      setSaveError(getErrorMessage(error, true))
    } finally {
      setSaving(false)
    }
  }

  if (!institutionId) {
    return <p className="notice" role="alert">Select an active institution to view its settings.</p>
  }
  if (loading) {
    return <p className="notice" role="status">Loading institution settings…</p>
  }
  if (loadError) {
    return (
      <section className="institution-settings" aria-labelledby="institution-settings-title">
        <p className="eyebrow">Institution</p>
        <h1 id="institution-settings-title">Institution settings</h1>
        <div className="notice error-notice" role="alert">{loadError}</div>
        <button className="btn btn-outline-secondary mt-3" onClick={retryLoading} type="button">
          Try again
        </button>
      </section>
    )
  }

  return (
    <section className="institution-settings" aria-labelledby="institution-settings-title">
      <p className="eyebrow">Institution</p>
      <h1 id="institution-settings-title">Institution settings</h1>
      <p className="content-intro">
        Manage the institution contact details and booking limits for this workspace.
      </p>

      <div className="institution-settings-record card">
        <div className="institution-settings-record-heading">
          <div>
            <span className="summary-label">Active institution</span>
            <h2>{institution.name}</h2>
          </div>
          <span className="institution-status badge">{institution.status}</span>
        </div>

        <form className="institution-settings-form" onSubmit={saveSettings} noValidate>
          <div className="institution-settings-grid">
            <div className="institution-settings-field">
              <label className="form-label" htmlFor="institution-name">Institution name</label>
              <input className="form-control" disabled={!canEdit || saving} id="institution-name" maxLength="255" name="name" onChange={updateDraft} required value={draft.name} />
              {fieldErrors.name && <small className="text-danger" role="alert">{fieldErrors.name}</small>}
            </div>
            <div className="institution-settings-field">
              <label className="form-label" htmlFor="institution-email">Contact email</label>
              <input className="form-control" disabled={!canEdit || saving} id="institution-email" maxLength="254" name="email" onChange={updateDraft} type="email" value={draft.email} />
              {fieldErrors.email && <small className="text-danger" role="alert">{fieldErrors.email}</small>}
            </div>
            <div className="institution-settings-field">
              <label className="form-label" htmlFor="institution-phone">Contact phone</label>
              <input className="form-control" disabled={!canEdit || saving} id="institution-phone" maxLength="32" name="phone" onChange={updateDraft} value={draft.phone} />
              {fieldErrors.phone && <small className="text-danger" role="alert">{fieldErrors.phone}</small>}
            </div>
            <div className="institution-settings-field">
              <label className="form-label" htmlFor="institution-duration-cap">Maximum booking duration (minutes)</label>
              <input aria-describedby="duration-cap-help" className="form-control" disabled={!canEdit || saving} id="institution-duration-cap" max={institution.platform_max_booking_duration_minutes} min="1" name="max_booking_duration_minutes" onChange={updateDraft} step="1" type="number" value={draft.max_booking_duration_minutes} />
              <small id="duration-cap-help">Leave blank to inherit the platform maximum of {institution.platform_max_booking_duration_minutes} minutes.</small>
              {fieldErrors.max_booking_duration_minutes && <small className="text-danger" role="alert">{fieldErrors.max_booking_duration_minutes}</small>}
            </div>
            <div className="institution-settings-field">
              <label className="form-label" htmlFor="institution-advance-cap">Maximum booking advance (days)</label>
              <input aria-describedby="advance-cap-help" className="form-control" disabled={!canEdit || saving} id="institution-advance-cap" max={institution.platform_max_advance_booking_days} min="1" name="max_advance_booking_days" onChange={updateDraft} step="1" type="number" value={draft.max_advance_booking_days} />
              <small id="advance-cap-help">Leave blank to inherit the platform maximum of {institution.platform_max_advance_booking_days} days.</small>
              {fieldErrors.max_advance_booking_days && <small className="text-danger" role="alert">{fieldErrors.max_advance_booking_days}</small>}
            </div>
          </div>

          {saveError && <div className="alert alert-danger mt-3 mb-0" role="alert">{saveError}</div>}
          {notice && <div className="alert alert-success mt-3 mb-0" role="status">{notice}</div>}
          {canEdit ? (
            <div className="institution-settings-actions">
              <button className="btn btn-primary" disabled={saving} type="submit">
                {saving ? 'Saving…' : 'Save settings'}
              </button>
            </div>
          ) : (
            <p className="notice mb-0">Only an Institution Admin can change these settings.</p>
          )}
        </form>
      </div>
      {canEdit && <CampusTimezoneSettings />}
    </section>
  )
}
