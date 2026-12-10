import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { rateLimitMessage } from '../api/rateLimit.js'

const timezoneExamples = [
  'Africa/Accra',
  'Africa/Addis_Ababa',
  'Africa/Cairo',
  'Africa/Dar_es_Salaam',
  'Africa/Johannesburg',
  'Africa/Kampala',
  'Africa/Lagos',
  'Africa/Nairobi',
  'Africa/Windhoek',
  'Asia/Dubai',
  'Asia/Kolkata',
  'Asia/Kuala_Lumpur',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Australia/Sydney',
  'Europe/London',
  'Europe/Paris',
  'America/Chicago',
  'America/Los_Angeles',
  'America/New_York',
  'UTC',
]

function responseMessage(error) {
  const data = error.response?.data
  const message = data?.timezone ?? data?.detail
  if (Array.isArray(message)) return message.join(' ')
  if (typeof message === 'string') return message
  if (error.response.status === 429) return rateLimitMessage(error)
  if (!error.response) return 'Could not reach UniSpace. Check your connection and try again.'
  return 'Could not save this campus timezone. Check the value and try again.'
}

async function loadCampuses() {
  const campuses = []
  let response = await api.get('campuses/')
  while (response) {
    const data = response.data
    campuses.push(...(data.results ?? data))
    response = data.next ? await api.get(data.next) : null
  }
  return campuses
}

export default function CampusTimezoneSettings() {
  const [campuses, setCampuses] = useState([])
  const [drafts, setDrafts] = useState({})
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [savingId, setSavingId] = useState(null)
  const [errors, setErrors] = useState({})
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let current = true
    setLoading(true)
    loadCampuses()
      .then((items) => {
        if (!current) return
        setCampuses(items)
        setDrafts(Object.fromEntries(items.map((campus) => [campus.id, campus.timezone ?? ''])))
        setLoadError('')
      })
      .catch((error) => {
        if (current) setLoadError(responseMessage(error))
      })
      .finally(() => {
        if (current) setLoading(false)
      })
    return () => { current = false }
  }, [revision])

  function updateTimezone(campusId, value) {
    setDrafts((current) => ({ ...current, [campusId]: value }))
    setErrors((current) => ({ ...current, [campusId]: '' }))
    setNotice('')
  }

  async function saveTimezone(event, campus) {
    event.preventDefault()
    const timezone = (drafts[campus.id] ?? '').trim()
    if (!timezone) {
      setErrors((current) => ({ ...current, [campus.id]: 'Enter this campus’s IANA timezone.' }))
      return
    }
    setSavingId(campus.id)
    setErrors((current) => ({ ...current, [campus.id]: '' }))
    setNotice('')
    try {
      const { data } = await api.patch(`campuses/${campus.id}/`, { timezone })
      setCampuses((current) => current.map((item) => item.id === campus.id ? data : item))
      setDrafts((current) => ({ ...current, [campus.id]: data.timezone ?? '' }))
      setNotice(`Timezone saved for ${campus.name}.`)
    } catch (error) {
      setErrors((current) => ({ ...current, [campus.id]: responseMessage(error) }))
    } finally {
      setSavingId(null)
    }
  }

  return (
    <section className="campus-timezone-settings" aria-labelledby="campus-timezone-title">
      <div className="campus-timezone-heading">
        <div>
          <p className="wayfinding-kicker">Booking setup</p>
          <h2 id="campus-timezone-title">Campus timezones</h2>
          <p>Set the local time for each campus before people book rooms or schedule maintenance.</p>
        </div>
        <span className="campus-timezone-count">
          {campuses.filter((campus) => campus.status === 'active' && campus.timezone).length}
          {' of '}
          {campuses.filter((campus) => campus.status === 'active').length} active campuses ready
        </span>
      </div>

      {loadError && (
        <div className="notice error-notice" role="alert">
          {loadError}
          <button className="text-button" onClick={() => setRevision((value) => value + 1)} type="button">
            Try again
          </button>
        </div>
      )}
      {loading && <p className="loading-message" role="status">Loading campuses…</p>}
      {!loading && !loadError && campuses.length === 0 && (
        <p className="notice">Add a campus in Campus resources, then set its timezone here.</p>
      )}
      {notice && <p className="notice success-notice" role="status">{notice}</p>}
      {!loading && !loadError && campuses.some((campus) => campus.status === 'active' && !campus.timezone) && (
        <div className="notice error-notice" role="status">
          {campuses.filter((campus) => campus.status === 'active' && !campus.timezone).length} of{' '}
          {campuses.filter((campus) => campus.status === 'active').length} active campuses have no IANA time zone.
          Set each campus time zone before bookings or maintenance are scheduled.
        </div>
      )}

      {!loading && !loadError && campuses.length > 0 && (
        <div className="campus-timezone-list">
          {campuses.map((campus) => (
            <form
              className={`campus-timezone-row${campus.timezone ? ' is-configured' : ' needs-setup'}`}
              key={campus.id}
              onSubmit={(event) => saveTimezone(event, campus)}
            >
              <div className="campus-timezone-identity">
                <span className="campus-timezone-marker" aria-hidden="true" />
                <div>
                  <h3>{campus.name}</h3>
                  <p>{campus.location || campus.code || 'Campus location not set'}</p>
                </div>
              </div>
              <label className="campus-timezone-field">
                <span>Timezone</span>
                <input
                  aria-describedby={`campus-timezone-help-${campus.id}`}
                  aria-invalid={Boolean(errors[campus.id])}
                  autoComplete="off"
                  disabled={savingId === campus.id}
                  list="unispace-timezone-examples"
                  onChange={(event) => updateTimezone(campus.id, event.target.value)}
                  placeholder="Africa/Nairobi"
                  required
                  value={drafts[campus.id] ?? ''}
                />
                {errors[campus.id] && (
                  <small className="text-danger" role="alert">{errors[campus.id]}</small>
                )}
                <small id={`campus-timezone-help-${campus.id}`}>
                  Use an IANA name, such as Africa/Nairobi. Changing it is locked after a booking or maintenance record exists.
                </small>
              </label>
              <div className="campus-timezone-action">
                <span className={`campus-timezone-state${campus.timezone ? ' is-ready' : ' is-missing'}`}>
                  {campus.timezone ? campus.timezone : 'Setup needed'}
                </span>
                <button className="btn btn-outline-primary" disabled={savingId === campus.id} type="submit">
                  {savingId === campus.id ? 'Saving…' : campus.timezone ? 'Save timezone' : 'Set timezone'}
                </button>
              </div>
            </form>
          ))}
        </div>
      )}

      <datalist id="unispace-timezone-examples">
        {timezoneExamples.map((timezone) => <option key={timezone} value={timezone} />)}
      </datalist>
    </section>
  )
}
