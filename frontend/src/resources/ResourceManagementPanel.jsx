import { useState } from 'react'
import api from '../api/client.js'

function getErrorMessage(error) {
  const responseData = error.response?.data
  if (typeof responseData?.detail === 'string') {
    return responseData.detail
  }
  if (responseData) {
    return JSON.stringify(responseData)
  }
  return 'Could not reach UniSpace. Check that the backend is running.'
}

function StatusList({ items, label, onStatusChange }) {
  if (!items.length) {
    return <p className="management-empty">No {label.toLowerCase()} yet.</p>
  }

  return (
    <ul className="management-list">
      {items.map((item) => (
        <li key={item.id}>
          <span>
            <strong>{item.name}</strong>
            <small>{item.status}</small>
          </span>
          <button
            className="text-button"
            onClick={() => onStatusChange(item)}
            type="button"
          >
            {item.status === 'active' ? 'Deactivate' : 'Activate'}
          </button>
        </li>
      ))}
    </ul>
  )
}

export default function ResourceManagementPanel({
  buildings,
  campuses,
  features,
  memberships,
  onChanged,
  resourceTypes,
  role,
  assignments,
}) {
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const isAdmin = role === 'institution_admin'

  async function submitForm(event, endpoint, successMessage, buildPayload) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const payload = buildPayload ? buildPayload(data) : Object.fromEntries(data.entries())

    setError('')
    setSuccess('')
    try {
      await api.post(endpoint, payload)
      form.reset()
      setSuccess(successMessage)
      onChanged()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function updateStatus(endpoint, item, successMessage) {
    const action = item.status === 'active' ? 'deactivate' : 'activate'
    setError('')
    setSuccess('')
    try {
      await api.post(`${endpoint}/${item.id}/${action}/`)
      setSuccess(successMessage)
      onChanged()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function removeAssignment(assignment) {
    setError('')
    setSuccess('')
    try {
      await api.delete(`campus-assignments/${assignment.id}/`)
      setSuccess('Campus assignment removed.')
      onChanged()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  return (
    <details className="management-panel">
      <summary>Manage campus resources</summary>
      {error && <p className="notice error-notice" role="alert">{error}</p>}
      {success && <p className="notice success-notice" role="status">{success}</p>}

      <div className="management-grid">
        {isAdmin && (
          <section className="management-section">
            <h3>Add a campus</h3>
            <form
              className="management-form"
              onSubmit={(event) =>
                submitForm(event, 'campuses/', 'Campus created.')
              }
            >
              <label>
                Campus name
                <input name="name" required />
              </label>
              <label>
                Code
                <input name="code" />
              </label>
              <label>
                Location
                <input name="location" />
              </label>
              <button className="secondary-button" type="submit">Add campus</button>
            </form>
          </section>
        )}

        <section className="management-section">
          <h3>Add a building</h3>
          <form
            className="management-form"
            onSubmit={(event) =>
              submitForm(event, 'buildings/', 'Building created.')
            }
          >
            <label>
              Campus
              <select name="campus_id" required>
                <option value="">Select a campus</option>
                {campuses.map((campus) => (
                  <option key={campus.id} value={campus.id}>{campus.name}</option>
                ))}
              </select>
            </label>
            <label>
              Building name
              <input name="name" required />
            </label>
            <label>
              Code
              <input name="code" />
            </label>
            <label>
              Description
              <textarea name="description" rows="2" />
            </label>
            <button
              className="secondary-button"
              disabled={!campuses.length}
              type="submit"
            >
              Add building
            </button>
          </form>
        </section>

        <section className="management-section">
          <h3>Add a resource</h3>
          <form
            className="management-form"
            onSubmit={(event) =>
              submitForm(
                event,
                'resources/',
                'Resource created.',
                (data) => ({
                  name: data.get('name'),
                  description: data.get('description'),
                  building_id: data.get('building_id'),
                  resource_type_id: data.get('resource_type_id'),
                  capacity: data.get('capacity') ? Number(data.get('capacity')) : null,
                  feature_ids: data.getAll('feature_ids'),
                }),
              )
            }
          >
            <label>
              Building
              <select name="building_id" required>
                <option value="">Select a building</option>
                {buildings
                  .filter((building) => building.status === 'active')
                  .map((building) => (
                    <option key={building.id} value={building.id}>
                      {building.name} — {
                        campuses.find((campus) => campus.id === building.campus_id)?.name
                      }
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Resource type
              <select name="resource_type_id" required>
                <option value="">Select a type</option>
                {resourceTypes
                  .filter((type) => type.is_active)
                  .map((type) => (
                    <option key={type.id} value={type.id}>{type.name}</option>
                  ))}
              </select>
            </label>
            <label>
              Resource name
              <input name="name" required />
            </label>
            <label>
              Capacity
              <input min="0" name="capacity" type="number" />
            </label>
            <label>
              Description
              <textarea name="description" rows="2" />
            </label>
            <label>
              Features
              <select multiple name="feature_ids" size="3">
                {features.map((feature) => (
                  <option key={feature.id} value={feature.id}>{feature.name}</option>
                ))}
              </select>
            </label>
            <button
              className="secondary-button"
              disabled={!buildings.length || !resourceTypes.length}
              type="submit"
            >
              Add resource
            </button>
          </form>
        </section>

        {isAdmin && (
          <>
            <section className="management-section">
              <h3>Add an institution resource type</h3>
              <form
                className="management-form"
                onSubmit={(event) =>
                  submitForm(event, 'resource-types/', 'Resource type created.')
                }
              >
                <label>
                  Type name
                  <input name="name" required />
                </label>
                <label>
                  Description
                  <textarea name="description" rows="2" />
                </label>
                <button className="secondary-button" type="submit">Add type</button>
              </form>
            </section>

            <section className="management-section">
              <h3>Add a resource feature</h3>
              <form
                className="management-form"
                onSubmit={(event) =>
                  submitForm(event, 'resource-features/', 'Feature created.')
                }
              >
                <label>
                  Feature name
                  <input name="name" required />
                </label>
                <label>
                  Description
                  <textarea name="description" rows="2" />
                </label>
                <button className="secondary-button" type="submit">Add feature</button>
              </form>
            </section>
          </>
        )}
      </div>

      <div className="management-grid">
        <section className="management-section">
          <h3>Campuses</h3>
          <StatusList
            items={campuses}
            label="Campuses"
            onStatusChange={(item) =>
              updateStatus('campuses', item, 'Campus status updated.')
            }
          />
        </section>
        <section className="management-section">
          <h3>Buildings</h3>
          <StatusList
            items={buildings}
            label="Buildings"
            onStatusChange={(item) =>
              updateStatus('buildings', item, 'Building status updated.')
            }
          />
        </section>
      </div>

      {isAdmin && (
        <section className="management-section assignment-section">
          <h3>Campus Manager assignments</h3>
          <form
            className="assignment-form"
            onSubmit={(event) =>
              submitForm(
                event,
                'campus-assignments/',
                'Campus assignment added.',
              )
            }
          >
            <label>
              Campus Manager
              <select name="membership_id" required>
                <option value="">Select a manager</option>
                {memberships.map((membership) => (
                  <option key={membership.id} value={membership.id}>
                    {membership.first_name} {membership.last_name} ({membership.user_email})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Campus
              <select name="campus_id" required>
                <option value="">Select a campus</option>
                {campuses.map((campus) => (
                  <option key={campus.id} value={campus.id}>{campus.name}</option>
                ))}
              </select>
            </label>
            <button
              className="secondary-button"
              disabled={!memberships.length || !campuses.length}
              type="submit"
            >
              Assign campus
            </button>
          </form>
          <ul className="management-list">
            {assignments.map((assignment) => (
              <li key={assignment.id}>
                <span>
                  <strong>{assignment.user_email}</strong>
                  <small>{assignment.campus_name}</small>
                </span>
                <button
                  className="text-button"
                  onClick={() => removeAssignment(assignment)}
                  type="button"
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </details>
  )
}
