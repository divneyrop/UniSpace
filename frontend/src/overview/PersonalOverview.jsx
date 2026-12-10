import { useEffect, useState } from 'react'
import api from '../api/client.js'
import { formatCampusDateTime, formatCampusZoneLabel } from '../utils/campusTime.js'
import { Skeleton, WidgetError } from './overviewParts.jsx'
import { getErrorText, getRows } from './overviewUtils.js'

const statusLabels = {
  pending: 'Pending review',
  approved: 'Approved',
  rejected: 'Declined',
  cancelled: 'Cancelled',
  completed: 'Completed',
}

function statusClass(status) {
  if (status === 'approved') return 'is-positive'
  if (status === 'pending') return 'is-warning'
  if (status === 'rejected' || status === 'cancelled') return 'is-negative'
  return 'is-info'
}

function bookingTime(booking) {
  return `${formatCampusDateTime(booking.start_at, booking.campus_timezone)} → ${formatCampusDateTime(booking.end_at, booking.campus_timezone)}`
}

function BookingList({ bookings, emptyText }) {
  if (bookings.length === 0) return <p className="overview-empty">{emptyText}</p>
  return (
    <ul className="overview-approval-list">
      {bookings.map((booking) => (
        <li className="overview-approval" key={booking.id}>
          <div className="overview-approval-heading">
            <strong>{booking.resource_name}</strong>
            <span className={`badge-status ${statusClass(booking.status)}`}>
              {statusLabels[booking.status] ?? booking.status}
            </span>
          </div>
          <p className="overview-approval-meta">
            {booking.building_name} · {booking.campus_name}
          </p>
          <p className="overview-approval-time">{bookingTime(booking)}</p>
          <p className="overview-approval-purpose">{booking.purpose}</p>
        </li>
      ))}
    </ul>
  )
}

/**
 * Lecturers and students get a personal view: what they booked, what is next
 * and a way back into resource discovery. The API already limits bookings to
 * the signed-in requester, so no extra filtering happens here.
 */
export default function PersonalOverview({ firstName, institutionId, onNavigate, role }) {
  const [list, setList] = useState({ error: '', loading: true, rows: [] })
  const [revision, setRevision] = useState(0)
  const [now] = useState(() => Date.now())

  useEffect(() => {
    if (!institutionId) return undefined
    let current = true
    async function load() {
      let response = await api.get('bookings/', { params: { ordering: 'start_at' } })
      const rows = []
      let pages = 0
      while (response && pages < 3) {
        const data = response.data
        rows.push(...getRows(data))
        response = data.next ? await api.get(data.next) : null
        pages += 1
      }
      if (current) setList({ error: '', loading: false, rows })
    }
    load().catch((error) => {
      if (current) setList({ error: getErrorText(error), loading: false, rows: [] })
    })
    return () => { current = false }
  }, [institutionId, revision])

  const active = list.rows.filter((booking) => (
    booking.status === 'approved' || booking.status === 'pending'
  ))
  const upcoming = active
    .filter((booking) => new Date(booking.end_at).getTime() > now)
    .sort((a, b) => new Date(a.start_at) - new Date(b.start_at))
  const nextBooking = upcoming[0] ?? null
  const nextUp = upcoming.slice(1, 5)
  const recent = list.rows
    .filter((booking) => !upcoming.includes(booking))
    .sort((a, b) => new Date(b.start_at) - new Date(a.start_at))
    .slice(0, 5)

  return (
    <section className="overview" aria-labelledby="overview-title">
      <header className="overview-hero">
        <div className="overview-hero-copy">
          <p className="overview-kicker">{role === 'lecturer' ? 'Teaching workspace' : 'Student workspace'}</p>
          <h1 id="overview-title">Welcome, {firstName}</h1>
          <p className="overview-subtitle">
            Your bookings, your next room and a fast way to find a space.
          </p>
        </div>
        <button className="overview-cta" onClick={() => onNavigate('resources')} type="button">
          Find a room <span aria-hidden="true">→</span>
        </button>
      </header>

      <div className="overview-quick-actions" role="group" aria-label="Quick actions">
        <button className="overview-quick-action" onClick={() => onNavigate('resources')} type="button">
          Browse spaces
        </button>
        <button className="overview-quick-action" onClick={() => onNavigate('bookings')} type="button">
          My bookings
        </button>
        <button className="overview-quick-action" onClick={() => onNavigate('notifications')} type="button">
          Notifications
        </button>
      </div>

      {list.error ? (
        <div className="overview-card">
          <WidgetError
            message={list.error}
            onRetry={() => {
              setList({ error: '', loading: true, rows: [] })
              setRevision((value) => value + 1)
            }}
          />
        </div>
      ) : list.loading ? (
        <div className="overview-card"><Skeleton lines={4} /></div>
      ) : (
        <div className="overview-columns">
          <section className="overview-card" aria-labelledby="overview-next-title">
            <div className="overview-card-heading">
              <div>
                <h2 id="overview-next-title">Next booking</h2>
                <p>Times use the campus time zone.</p>
              </div>
            </div>
            {nextBooking ? (
              <div className="overview-next">
                <div className="overview-next-heading">
                  <strong>{nextBooking.resource_name}</strong>
                  <span className={`badge-status ${statusClass(nextBooking.status)}`}>
                    {statusLabels[nextBooking.status] ?? nextBooking.status}
                  </span>
                </div>
                <p className="overview-next-place">
                  {nextBooking.building_name} · {nextBooking.campus_name}
                </p>
                <p className="overview-next-time">{bookingTime(nextBooking)}</p>
                <p className="overview-next-place">
                  Campus time · {formatCampusZoneLabel(nextBooking.campus_timezone, nextBooking.start_at)}
                </p>
                <p className="overview-next-purpose">{nextBooking.purpose}</p>
                <button
                  className="btn btn-outline-secondary btn-sm"
                  onClick={() => onNavigate('bookings')}
                  type="button"
                >
                  Open my bookings
                </button>
              </div>
            ) : (
              <p className="overview-empty">
                No upcoming booking. Find a room and send a request.
              </p>
            )}
          </section>

          <div className="overview-side">
            <section className="overview-card" aria-labelledby="overview-upcoming-title">
              <div className="overview-card-heading">
                <div>
                  <h2 id="overview-upcoming-title">Coming up</h2>
                  <p>Your next confirmed or pending requests.</p>
                </div>
              </div>
              <BookingList
                bookings={nextUp}
                emptyText={nextBooking ? 'No other upcoming bookings.' : 'No upcoming bookings.'}
              />
            </section>

            <section className="overview-card" aria-labelledby="overview-recent-title">
              <div className="overview-card-heading">
                <div>
                  <h2 id="overview-recent-title">Recent activity</h2>
                  <p>Past and finished requests.</p>
                </div>
              </div>
              <BookingList
                bookings={recent}
                emptyText="Your booking history will appear here."
              />
            </section>
          </div>
        </div>
      )}
    </section>
  )
}
