# UNISPACE-BE-013 - Availability-aware resource discovery

Ticket ID: UNISPACE-BE-013
Title: Availability filter for resource discovery
Gap Reference: GAP-009 (`STATUS.md` section 8.1)

Status:
Implemented locally; backend regression and bounded-query checks pass. Staging
verification remains part of release readiness.

Objective:
Let students, lecturers and managers filter the resource directory by a
requested interval so they can find a free room without calling the availability
endpoint once per resource.

Scope:
- Extend `GET /api/v1/resources/` with `available_from` and `available_to`
  (aware ISO-8601). Both must be supplied together; either alone returns `400`
  `availability_interval_required`.
- Validate `start < end` and a maximum interval of 7 days; invalid shape
  returns `400` `invalid_availability_interval`.
- Filter to resources with no overlap against:
  - approved bookings using half-open `[start_at, end_at)` semantics;
  - maintenance records in `scheduled` or `in_progress`.
- Pending, rejected and cancelled bookings and completed/cancelled maintenance
  never exclude a resource.
- Apply the availability predicate after the existing institution/campus scope
  and filters and before pagination, using a single annotated queryset rather
  than per-resource queries.
- Keep the existing filters (`campus_id`, `building_id`, `resource_type_id`,
  `capacity_min`, `capacity_max`, `feature_id`, `status`) and combine them with
  availability in any order.
- Availability search compares absolute instants, so mixed campus timezones are
  valid in one query; booking creation still revalidates the campus timezone and
  conflict rules transactionally.
- Return the existing resource representation unchanged; no availability flag
  is added to each row because the interval is already part of the request.
- Document in the response metadata or docs that availability is a snapshot and
  that final booking creation re-checks conflicts.

Out of Scope:
- Slot suggestions, recurring availability, opening-hour calendars and
  "next free slot" search.
- Changes to `/bookings/availability/` or booking creation.
- Frontend filter controls (separate frontend ticket).
- Caching availability results.

Acceptance Criteria:
- Supplying both parameters returns only resources free for the whole interval;
  a resource with an approved booking or blocking maintenance overlapping any
  part of it is excluded.
- Adjacent intervals (`booking.end_at == available_from` or
  `available_to == booking.start_at`) do not exclude a resource.
- Pending bookings and completed/cancelled maintenance do not affect results.
- Supplying one parameter, a naive timestamp, a zero/negative interval or more
  than 7 days returns `400` with the stable codes.
- Tenant and campus scoping still applies; a Campus Manager cannot discover
  resources outside assigned campuses.
- The endpoint executes a bounded number of queries independent of the result
  count (covered by a query-count regression test).

Test Cases:
- TC-01 A resource with an approved booking overlapping the interval is
  excluded; one with an adjacent booking is included.
- TC-02 A `scheduled` or `in_progress` maintenance record excludes a resource;
  `completed` and `cancelled` maintenance do not.
- TC-03 A pending booking does not exclude a resource.
- TC-04 Only one of `available_from`/`available_to` returns `400`
  `availability_interval_required` with the parameter named.
- TC-05 Naive timestamps, `start == end`, `start > end` and an 8-day interval
  return `400` `invalid_availability_interval`.
- TC-06 Availability combined with `campus_id`, `feature_id` and `capacity_min`
  returns the intersection, ordered and paginated as before.
- TC-07 Campus Manager results stay inside assigned campuses when availability
  is used; another institution's campus id returns `404` or empty as the
  existing contract dictates.
- TC-08 Lecturer and Student can use the filter and receive `200`; anonymous
  users receive `401`.
- TC-09 A resource with two approved bookings on either side of the interval
  remains included.
- TC-10 Query count for a page of 20 resources stays constant and is recorded.

Affected Areas:
- `backend/apps/resources/views.py` (`ResourceFilter`)
- `backend/apps/resources/tests.py`
- `frontend/src/resources/ResourceBrowser.jsx`
- `frontend/src/resources/ResourceAvailabilityFilter.test.jsx`
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- Existing booking and maintenance interval rules; no dependency on other open
  tickets.

Assigned Agent:
VS Code (Copilot SDK)
