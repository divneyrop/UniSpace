# UNISPACE-BE-011 - Analytics and reporting

Ticket ID: UNISPACE-BE-011
Title: Booking activity and utilisation reporting
Gap Reference: GAP-005 (`STATUS.md` section 8.1)

Status:
Implemented and covered by backend regression tests. D-14 resolved for v1: report booked hours and counts
only, deferring the utilisation percentage until campus opening-hour calendars
exist.

Objective:
Report approved booking activity and resource demand from operational booking
records, scoped to the viewer's active institution and campus authority, with no
separate analytics store and no utilisation percentage in v1.

Scope:
- Add read-only endpoints under `/api/v1/analytics/`:
  - `GET overview/` - active resources, approved bookings, booked hours,
    pending demand and the reporting window.
  - `GET resources/` - one row per active resource with approved booking count
    and booked hours; supports `ordering=booked_hours|-booked_hours` and
    `limit` for most/least-used.
  - `GET peak-periods/` - weekday x hour buckets in campus-local time.
  - `GET campuses/` - booking counts and booked hours per campus.
- Common query parameters: `start`, `end` (aware ISO-8601, default the last 30
  days ending now, maximum window 366 days), `campus_id`, `resource_type_id`,
  `building_id`.
- Permissions: Institution Admins report institution-wide; Campus Managers are
  limited to assigned campuses and may not widen scope with `campus_id`;
  Lecturers and Students receive `403`. Platform-admin status grants no tenant
  bypass.
- Metric definitions for v1:
  - Approved booking count: approved bookings whose interval intersects the
    window.
  - Booked hours: sum of approved durations clipped to the window, rounded to
    two decimals.
  - Most/least used: ordered approved booked hours with booking counts; active
    resources with zero use appear with zero values.
  - Peak period: weekday and hour bucket with the highest booked hours in
    campus-local time; ties resolve to the earliest bucket.
  - Pending demand: pending bookings intersecting the window, reported
    separately and never mixed into booked hours.
  - Rejected and cancelled bookings are excluded everywhere.
- Do not return a utilisation percentage, available hours or denominator in v1;
  the response documents `"utilisation": "deferred"` only in the overview
  metadata so clients can render "not yet available" without guessing.
- Implement in `apps/analytics/selectors.py` using ORM aggregation and
  consistent clipping (database or Python, not both). No new models, no
  analytics warehouse, no caching until measured.
- Peak-period bucketing must use each booking's campus timezone: aggregate per
  campus with a timezone-aware `Trunc` then merge buckets. An unconfigured
  campus timezone returns the existing `campus_timezone_not_configured` error
  with the same status used by the maintenance endpoints.
- Add indexes only where query plans show a need; record the measured queries and
  index decision in the completion notes.

Out of Scope:
- Utilisation percentage and available-hours denominator until opening-hour,
  closure and holiday calendars exist.
- Frontend dashboards (separate frontend ticket).
- Scheduled report exports, CSV/PDF and predictive analytics.

Acceptance Criteria:
- The four endpoints exist, require authentication and return only data from the
  caller's active institution; cross-institution ids return `404`.
- Campus Managers see only assigned campuses; a `campus_id` outside their scope
  returns `404`; Lecturers and Students receive `403`.
- Booked hours equal the summed approved durations clipped to the window, with
  boundary bookings counted once; rejected, cancelled, pending and maintenance
  intervals never contribute.
- Pending demand is reported separately from approved activity.
- Zero-use resources appear with zeros and rank in least-used ordering.
- Peak periods reflect campus-local weekday/hour buckets and never the server
  or browser timezone; unconfigured campus timezones use the shared error code.
- No utilisation percentage, available hours or denominator is exposed.
- Responses include the reporting window and are reproducible for a fixed
  fixture; empty windows return zeros and empty arrays.

Test Cases:
- TC-01 Approved bookings inside, partly inside, adjacent and outside the
  window produce the expected clipped booked hours and counts.
- TC-02 Rejected, cancelled and pending bookings are excluded from booked hours
  and counts; pending appears only as demand.
- TC-03 A resource with zero approved bookings reports zeros, appears in the
  least-used ordering and not in the most-used ordering.
- TC-04 `ordering=booked_hours` and `-booked_hours` rank resources by clipped
  hours with a deterministic tiebreak (resource name).
- TC-05 Campus Manager sees only assigned campuses; passing another campus id
  returns `404`; Institution Admin sees all campuses.
- TC-06 Lecturer and Student receive `403`; a platform admin without a tenant
  membership receives `403`.
- TC-07 Cross-institution `campus_id`, `building_id` or `resource_type_id`
  returns `404`.
- TC-08 Peak-period buckets use campus timezone across DST and differ from UTC
  bucketing for a non-UTC campus; ties resolve to the earliest bucket.
- TC-09 An unconfigured campus timezone returns `campus_timezone_not_configured`
  and no partial report.
- TC-10 `start` after `end`, naive timestamps and windows over 366 days return
  `400`.
- TC-11 Overview and resource responses contain no utilisation percentage,
  available hours or denominator fields; overview marks utilisation deferred.
- TC-12 Empty window returns zeros/empty arrays with the window echoed.
- TC-13 Query count stays bounded per endpoint (documented number) and the
  measured index decision is recorded.

Affected Areas:
- `backend/apps/analytics/selectors.py` (new)
- `backend/apps/analytics/serializers.py` (new)
- `backend/apps/analytics/views.py`
- `backend/apps/analytics/urls.py` (new)
- `backend/apps/analytics/test_analytics_api.py` (new)
- `backend/apps/analytics/test_metric_definitions.py` (new)
- `backend/config/urls.py`
- `docs/MVP TDD.md` (D-14 note)
- `docs/STATUS.md`

Dependencies:
- Existing booking and campus-timezone data; no dependency on BE-009/010.
- D-14 is deferred, not answered: reopening the utilisation percentage requires
  campus opening-hour calendars.

Assigned Agent:
VS Code (Copilot SDK)
