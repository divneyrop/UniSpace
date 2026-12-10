import { useState } from 'react'
import api from '../api/client.js'
import { fieldErrorsFrom, resourceErrorMessage } from './errors.js'

const emptyCampus = { name: '', code: '', location: '', timezone: '' }
const emptyBuilding = { name: '', code: '', description: '' }

function isTimezone(value) {
  if (!value) return true
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: value }).format(new Date())
    return true
  } catch {
    return false
  }
}

function StatusBadge({ status }) {
  return (
    <span className={`badge-status ${status === 'active' ? 'is-positive' : 'is-negative'}`}>
      {status === 'active' ? 'Active' : 'Inactive'}
    </span>
  )
}

// Campus records and their time zone belong to Institution Admins; buildings
// belong to Institution Admins and Campus Managers, matching the API.
export default function HierarchyPanel({ buildings, campuses, canManage, isAdmin, loading, onChanged }) {
  const [selectedCampusId, setSelectedCampusId] = useState('')
  const selectedId = selectedCampusId && campuses.some((campus) => campus.id === selectedCampusId)
    ? selectedCampusId
    : campuses[0]?.id ?? ''
  const [form, setForm] = useState(null)
  const [values, setValues] = useState({})
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState('')

  const selected = campuses.find((campus) => campus.id === selectedId) ?? null
  const campusBuildings = buildings.filter((building) => building.campus_id === selectedId)

  function startForm(kind, campus = null, building = null) {
    setForm({ kind, campus, building })
    setErrors({})
    setFormError('')
    setNotice('')
    if (kind === 'campus-create') setValues({ ...emptyCampus })
    if (kind === 'campus-edit') setValues({
      name: campus.name ?? '',
      code: campus.code ?? '',
      location: campus.location ?? '',
      timezone: campus.timezone ?? '',
    })
    if (kind === 'building-create') setValues({ ...emptyBuilding })
    if (kind === 'building-edit') setValues({
      name: building.name ?? '',
      code: building.code ?? '',
      description: building.description ?? '',
    })
  }

  function closeForm() {
    setForm(null)
    setValues({})
    setErrors({})
    setFormError('')
  }

  function update(event) {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
  }

  async function submit(event) {
    event.preventDefault()
    setFormError('')
    const next = {}
    if (!values.name?.trim()) next.name = 'Enter a name.'
    if (form.kind.startsWith('campus') && values.timezone && !isTimezone(values.timezone)) {
      next.timezone = 'Enter a valid IANA time zone, for example Africa/Nairobi.'
    }
    if (Object.keys(next).length) {
      setErrors(next)
      return
    }

    setSaving(true)
    try {
      if (form.kind === 'campus-create') {
        await api.post('campuses/', {
          name: values.name.trim(),
          code: values.code?.trim() ?? '',
          location: values.location?.trim() ?? '',
          timezone: values.timezone?.trim() || null,
        })
        setNotice('Campus created.')
      }
      if (form.kind === 'campus-edit') {
        const payload = {
          name: values.name.trim(),
          code: values.code?.trim() ?? '',
          location: values.location?.trim() ?? '',
        }
        if (isAdmin) payload.timezone = values.timezone?.trim() || null
        await api.patch(`campuses/${form.campus.id}/`, payload)
        setNotice('Campus updated.')
      }
      if (form.kind === 'building-create') {
        await api.post('buildings/', {
          campus_id: selectedId,
          name: values.name.trim(),
          code: values.code?.trim() ?? '',
          description: values.description?.trim() ?? '',
        })
        setNotice('Building created.')
      }
      if (form.kind === 'building-edit') {
        await api.patch(`buildings/${form.building.id}/`, {
          name: values.name.trim(),
          code: values.code?.trim() ?? '',
          description: values.description?.trim() ?? '',
        })
        setNotice('Building updated.')
      }
      closeForm()
      onChanged()
    } catch (error) {
      setErrors(fieldErrorsFrom(error))
      setFormError(resourceErrorMessage(error, 'Could not save this record.'))
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(endpoint, item) {
    setFormError('')
    setNotice('')
    const action = item.status === 'active' ? 'deactivate' : 'activate'
    try {
      await api.post(`${endpoint}/${item.id}/${action}/`)
      setNotice(`${endpoint === 'campuses' ? 'Campus' : 'Building'} ${action}d.`)
      onChanged()
    } catch (error) {
      setFormError(resourceErrorMessage(error, 'Could not change the status.'))
    }
  }

  return (
    <section className="hierarchy-workspace" aria-label="Campus and building hierarchy">
      <div className="hierarchy-column">
        <div className="hierarchy-heading">
          <div>
            <h2>Campus hierarchy</h2>
            <p>Campus time zones drive local booking times and peak-period reports.</p>
          </div>
          {isAdmin && (
            <button className="btn btn-primary btn-sm" onClick={() => startForm('campus-create')} type="button">
              Create campus
            </button>
          )}
        </div>

        {loading ? (
          <div aria-hidden="true" className="resource-skeleton">
            <span /><span /><span />
          </div>
        ) : campuses.length === 0 ? (
          <p className="overview-empty">
            No campuses yet. {isAdmin ? 'Create the first campus to add buildings and resources.' : 'Ask an Institution Admin to create one.'}
          </p>
        ) : (
          <ul className="hierarchy-tree">
            {campuses.map((campus) => (
              <li key={campus.id}>
                <button
                  aria-current={campus.id === selectedId ? 'true' : undefined}
                  className={`hierarchy-campus${campus.id === selectedId ? ' is-selected' : ''}`}
                  onClick={() => { setSelectedCampusId(campus.id); setForm(null); setNotice('') }}
                  type="button"
                >
                  <span>
                    <strong>{campus.name}</strong>
                    <small>
                      {campus.timezone || 'Time zone not configured'}
                      {' · '}
                      {buildings.filter((building) => building.campus_id === campus.id).length}
                      {' '}
                      {buildings.filter((building) => building.campus_id === campus.id).length === 1 ? 'building' : 'buildings'}
                    </small>
                  </span>
                  <StatusBadge status={campus.status} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="hierarchy-column">
        {notice && <p className="notice success-notice" role="status">{notice}</p>}
        {formError && <p className="notice error-notice" role="alert">{formError}</p>}

        {form && (
          <form className="hierarchy-form" onSubmit={submit} noValidate>
            <div className="hierarchy-form-heading">
              <h3>
                {form.kind === 'campus-create' && 'Create campus'}
                {form.kind === 'campus-edit' && `Edit ${form.campus.name}`}
                {form.kind === 'building-create' && `Add building to ${selected?.name ?? 'campus'}`}
                {form.kind === 'building-edit' && `Edit ${form.building.name}`}
              </h3>
              <button className="text-button" onClick={closeForm} type="button">Cancel</button>
            </div>

            <label>
              Name
              <input className="form-control" name="name" onChange={update} value={values.name ?? ''} />
              {errors.name && <small className="field-error">{errors.name}</small>}
            </label>

            <div className="hierarchy-form-row">
              <label>
                Code
                <input className="form-control" name="code" onChange={update} value={values.code ?? ''} />
                {errors.code && <small className="field-error">{errors.code}</small>}
              </label>
              {form.kind.startsWith('campus') && (
                <label>
                  Location
                  <input className="form-control" name="location" onChange={update} value={values.location ?? ''} />
                  {errors.location && <small className="field-error">{errors.location}</small>}
                </label>
              )}
            </div>

            {form.kind.startsWith('campus') && (
              <label>
                IANA time zone
                <input
                  className="form-control"
                  disabled={form.kind === 'campus-edit' && !isAdmin}
                  name="timezone"
                  onChange={update}
                  placeholder="Africa/Nairobi"
                  value={values.timezone ?? ''}
                />
                <small className="form-text">
                  Local booking times and peak-period analytics use this time zone.
                </small>
                {errors.timezone && <small className="field-error">{errors.timezone}</small>}
              </label>
            )}

            {form.kind.startsWith('building') && (
              <label>
                Description
                <textarea
                  className="form-control"
                  name="description"
                  onChange={update}
                  rows={2}
                  value={values.description ?? ''}
                />
              </label>
            )}

            <div className="hierarchy-form-actions">
              <button className="btn btn-primary btn-sm" disabled={saving} type="submit">
                {saving ? 'Saving…' : 'Save'}
              </button>
            </div>
          </form>
        )}

        {selected ? (
          <>
            <div className="hierarchy-detail-heading">
              <div>
                <h2>{selected.name}</h2>
                <p>
                  {selected.code ? `${selected.code} · ` : ''}
                  {selected.location || 'No location recorded'}
                </p>
              </div>
              {isAdmin && (
                <div className="hierarchy-detail-actions">
                  <button className="text-button" onClick={() => startForm('campus-edit', selected)} type="button">
                    Edit campus
                  </button>
                  <button className="text-button" onClick={() => changeStatus('campuses', selected)} type="button">
                    {selected.status === 'active' ? 'Deactivate' : 'Activate'}
                  </button>
                </div>
              )}
            </div>

            <div className="hierarchy-timezone">
              <span className={`badge-status ${selected.timezone ? 'is-info' : 'is-warning'}`}>
                {selected.timezone ? selected.timezone : 'Time zone not set'}
              </span>
              {!selected.timezone && isAdmin && (
                <button className="text-button" onClick={() => startForm('campus-edit', selected)} type="button">
                  Configure time zone
                </button>
              )}
              {!selected.timezone && !isAdmin && (
                <span className="hierarchy-note">
                  Ask an Institution Admin to configure this campus time zone.
                </span>
              )}
            </div>

            <div className="hierarchy-buildings">
              <div className="hierarchy-detail-heading">
                <h3>Buildings</h3>
                {canManage && (
                  <button className="text-button" onClick={() => startForm('building-create')} type="button">
                    Add building
                  </button>
                )}
              </div>
              {campusBuildings.length === 0 ? (
                <p className="overview-empty">No buildings on this campus yet.</p>
              ) : (
                <ul className="hierarchy-building-list">
                  {campusBuildings.map((building) => (
                    <li key={building.id}>
                      <span>
                        <strong>{building.name}</strong>
                        <small>
                          {building.code || 'No code'}
                          {' · '}
                          {building.description || 'No description'}
                        </small>
                      </span>
                      <span className="hierarchy-building-actions">
                        <StatusBadge status={building.status} />
                        {canManage && (
                          <>
                            <button className="text-button" onClick={() => startForm('building-edit', null, building)} type="button">
                              Edit
                            </button>
                            <button className="text-button" onClick={() => changeStatus('buildings', building)} type="button">
                              {building.status === 'active' ? 'Deactivate' : 'Activate'}
                            </button>
                          </>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        ) : (
          !loading && campuses.length > 0 && <p className="overview-empty">Select a campus to see its buildings.</p>
        )}
      </div>
    </section>
  )
}
