import { useState } from 'react'
import api from '../api/client.js'
import { useDialogA11y } from '../hooks/useDialogA11y.js'
import { fieldErrorsFrom, resourceErrorMessage } from './errors.js'

const emptyForm = {
  name: '',
  building_id: '',
  resource_type_id: '',
  capacity: '',
  description: '',
  status: 'active',
  feature_ids: [],
}

function toForm(resource) {
  if (!resource) return emptyForm
  return {
    name: resource.name ?? '',
    building_id: resource.building?.id ?? resource.building_id ?? '',
    resource_type_id: resource.resource_type?.id ?? resource.resource_type_id ?? '',
    capacity: resource.capacity == null ? '' : String(resource.capacity),
    description: resource.description ?? '',
    status: resource.status ?? 'active',
    feature_ids: (resource.features ?? []).map((feature) => feature.id),
  }
}

export default function ResourceForm({
  buildings,
  campuses,
  features,
  onClose,
  onSaved,
  resource,
  resourceTypes,
}) {
  const [form, setForm] = useState(() => toForm(resource))
  const dialogRef = useDialogA11y(onClose)
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const isEdit = Boolean(resource)
  const willDeactivate = isEdit
    && resource.status === 'active'
    && form.status === 'inactive'

  function update(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
  }

  function toggleFeature(featureId) {
    setForm((current) => ({
      ...current,
      feature_ids: current.feature_ids.includes(featureId)
        ? current.feature_ids.filter((id) => id !== featureId)
        : [...current.feature_ids, featureId],
    }))
  }

  function validate() {
    const next = {}
    if (!form.name.trim()) next.name = 'Enter a resource name.'
    if (!form.building_id) next.building_id = 'Choose a building.'
    if (!form.resource_type_id) next.resource_type_id = 'Choose a resource type.'
    if (form.capacity !== '' && (Number.isNaN(Number(form.capacity)) || Number(form.capacity) < 0)) {
      next.capacity = 'Enter a capacity of zero or more.'
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  async function submit(event) {
    event.preventDefault()
    setFormError('')
    if (!validate()) return

    // The API treats status as server-managed: it changes only through the
    // activate/deactivate actions, so it never travels in this payload.
    const payload = {
      name: form.name.trim(),
      building_id: form.building_id,
      resource_type_id: form.resource_type_id,
      description: form.description.trim(),
      capacity: form.capacity === '' ? null : Number(form.capacity),
      feature_ids: form.feature_ids,
    }

    setSaving(true)
    try {
      let resourceId = resource?.id
      if (isEdit) {
        await api.patch(`resources/${resource.id}/`, payload)
      } else {
        const created = await api.post('resources/', payload)
        resourceId = created?.data?.id
      }
      const statusBefore = isEdit ? resource.status : 'active'
      if (resourceId && form.status !== statusBefore) {
        await api.post(`resources/${resourceId}/${form.status === 'active' ? 'activate' : 'deactivate'}/`)
      }
      onSaved(isEdit ? 'Resource updated.' : 'Resource created.')
    } catch (error) {
      setErrors(fieldErrorsFrom(error))
      setFormError(resourceErrorMessage(error, 'Could not save this resource.'))
    } finally {
      setSaving(false)
    }
  }

  const campusName = (buildingId) =>
    campuses.find((campus) => campus.id === buildings.find((item) => item.id === buildingId)?.campus_id)?.name

  return (
    <div className="resource-modal-backdrop">
      <div
        aria-labelledby="resource-form-title"
        aria-modal="true"
        className="resource-modal"
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <div className="resource-modal-heading">
          <div>
            <h2 id="resource-form-title">{isEdit ? 'Edit resource' : 'Create resource'}</h2>
            <p>Rooms, labs and shared equipment in your authorised campuses.</p>
          </div>
          <button
            aria-label="Close resource form"
            className="resource-modal-close"
            onClick={onClose}
            type="button"
          >
            ×
          </button>
        </div>

        <form className="resource-form" onSubmit={submit} noValidate>
          <label>
            Resource name
            <input
              className="form-control"
              name="name"
              onChange={update}
              value={form.name}
            />
            {errors.name && <small className="field-error">{errors.name}</small>}
          </label>

          <div className="resource-form-row">
            <label>
              Building
              <select className="form-select" name="building_id" onChange={update} value={form.building_id}>
                <option value="">Select a building</option>
                {buildings
                  .filter((building) => building.status === 'active')
                  .map((building) => (
                    <option key={building.id} value={building.id}>
                      {building.name} — {campusName(building.id)}
                    </option>
                  ))}
              </select>
              {errors.building_id && <small className="field-error">{errors.building_id}</small>}
            </label>

            <label>
              Resource type
              <select className="form-select" name="resource_type_id" onChange={update} value={form.resource_type_id}>
                <option value="">Select a type</option>
                {resourceTypes
                  .filter((type) => type.is_active)
                  .map((type) => (
                    <option key={type.id} value={type.id}>{type.name}</option>
                  ))}
              </select>
              {errors.resource_type_id && <small className="field-error">{errors.resource_type_id}</small>}
            </label>
          </div>

          <div className="resource-form-row">
            <label>
              Capacity
              <input
                className="form-control"
                min="0"
                name="capacity"
                onChange={update}
                type="number"
                value={form.capacity}
              />
              {errors.capacity && <small className="field-error">{errors.capacity}</small>}
            </label>
            <label>
              Status
              <select className="form-select" name="status" onChange={update} value={form.status}>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </label>
          </div>

          <label>
            Description
            <textarea
              className="form-control"
              name="description"
              onChange={update}
              rows={3}
              value={form.description}
            />
          </label>

          <fieldset className="resource-feature-fieldset">
            <legend>Features</legend>
            {features.length === 0 ? (
              <p className="form-text mb-0">No features are set up for this institution yet.</p>
            ) : (
              <div className="resource-feature-options">
                {features.map((feature) => (
                  <label className="resource-feature-option" key={feature.id}>
                    <input
                      checked={form.feature_ids.includes(feature.id)}
                      onChange={() => toggleFeature(feature.id)}
                      type="checkbox"
                    />
                    {feature.name}
                  </label>
                ))}
              </div>
            )}
          </fieldset>

          {willDeactivate && (
            <p className="resource-inactive-warning" role="status">
              Inactive resources cannot accept new bookings. Existing bookings and history stay in place.
            </p>
          )}
          {formError && <p className="resource-form-error" role="alert">{formError}</p>}

          <div className="resource-modal-actions">
            <button className="btn btn-outline-secondary" disabled={saving} onClick={onClose} type="button">
              Cancel
            </button>
            <button className="btn btn-primary" disabled={saving} type="submit">
              {saving ? 'Saving…' : isEdit ? 'Save changes' : 'Create resource'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
