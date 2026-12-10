import { useState } from 'react'
import api from '../api/client.js'
import { fieldErrorsFrom, resourceErrorMessage } from './errors.js'

function CatalogSection({
  description,
  endpoint,
  items,
  kind,
  onChanged,
  supportsActive,
  title,
}) {
  const [name, setName] = useState('')
  const [itemDescription, setItemDescription] = useState('')
  const [errors, setErrors] = useState({})
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    if (!name.trim()) {
      setErrors({ name: `Enter a ${kind} name.` })
      return
    }
    setErrors({})
    setSaving(true)
    try {
      await api.post(endpoint, { name: name.trim(), description: itemDescription.trim() })
      setName('')
      setItemDescription('')
      setMessage(`${kind.charAt(0).toUpperCase()}${kind.slice(1)} added.`)
      onChanged()
    } catch (requestError) {
      setErrors(fieldErrorsFrom(requestError))
      setError(resourceErrorMessage(requestError, `Could not add this ${kind}.`))
    } finally {
      setSaving(false)
    }
  }

  async function toggleActive(item) {
    setError('')
    setMessage('')
    try {
      await api.patch(`${endpoint}${item.id}/`, { is_active: !item.is_active })
      setMessage(`${item.name} ${item.is_active ? 'deactivated' : 'activated'}.`)
      onChanged()
    } catch (requestError) {
      setError(resourceErrorMessage(requestError, 'Could not change this record.'))
    }
  }

  return (
    <section className="catalog-section" aria-label={title}>
      <div className="catalog-heading">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
      </div>

      {message && <p className="notice success-notice" role="status">{message}</p>}
      {error && <p className="notice error-notice" role="alert">{error}</p>}

      {items.length === 0 ? (
        <p className="overview-empty">No {kind}s yet. Add the first one below.</p>
      ) : (
        <ul className="catalog-list">
          {items.map((item) => (
            <li key={item.id}>
              <span>
                <strong>{item.name}</strong>
                <small>{item.description || 'No description'}</small>
              </span>
              <span className="catalog-item-actions">
                {supportsActive && (
                  <span className={`badge-status ${item.is_active ? 'is-positive' : 'is-negative'}`}>
                    {item.is_active ? 'Active' : 'Inactive'}
                  </span>
                )}
                {supportsActive && (
                  <button className="text-button" onClick={() => toggleActive(item)} type="button">
                    {item.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}

      <form className="catalog-form" onSubmit={submit} noValidate>
        <label>
          {kind.charAt(0).toUpperCase()}{kind.slice(1)} name
          <input className="form-control" onChange={(event) => setName(event.target.value)} value={name} />
          {errors.name && <small className="field-error">{errors.name}</small>}
        </label>
        <label>
          Description
          <textarea
            className="form-control"
            onChange={(event) => setItemDescription(event.target.value)}
            rows={2}
            value={itemDescription}
          />
        </label>
        <button className="btn btn-outline-secondary btn-sm" disabled={saving} type="submit">
          {saving ? 'Adding…' : `Add ${kind}`}
        </button>
      </form>
    </section>
  )
}

export default function CatalogPanel({ features, loading, onChanged, resourceTypes }) {
  if (loading) {
    return (
      <div aria-hidden="true" className="resource-skeleton">
        <span /><span /><span />
      </div>
    )
  }

  return (
    <div className="catalog-workspace">
      <CatalogSection
        description="Types group resources, for example lecture halls, labs and study rooms."
        endpoint="resource-types/"
        items={resourceTypes}
        kind="type"
        onChanged={onChanged}
        supportsActive
        title="Resource types"
      />
      <CatalogSection
        description="Features describe equipment and access, for example projector, AC or accessibility."
        endpoint="resource-features/"
        items={features}
        kind="feature"
        onChanged={onChanged}
        supportsActive={false}
        title="Resource features"
      />
    </div>
  )
}
