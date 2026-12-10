# UniSpace API Reference

This reference describes the REST routes currently wired by Django. It is
manually maintained; the project does not currently serve a generated OpenAPI
schema or Swagger/Redoc UI. The Django URL configuration and serializers are
the source of truth when details change.

## Conventions

- Base path: `/api/v1/` (except public health check `/health/` and Django
  admin `/admin/`).
- Requests and responses use JSON unless a route returns `204 No Content`.
- Resource identifiers are UUIDs.
- Authenticated requests use `Authorization: Bearer <access-token>`.
- Institution-scoped requests use `X-Institution-ID: <institution-uuid>`.
- Times are offset-aware ISO 8601 strings, for example
  `2027-04-16T10:00:00+03:00`. The client converts campus-local times; the API
  does not guess a campus timezone from a naive timestamp.

### Authentication and institution context

1. `POST /auth/token/` with `email` and `password` returns the Simple JWT
   `access` and `refresh` tokens.
2. Send the access token as a Bearer token.
3. Use `GET /users/me/` to load profile, membership, role, campus assignments,
   platform-admin status, and active institution context. Send
   `X-Institution-ID` on that request to resolve one membership explicitly.
4. If the user has multiple active institution memberships, send
   `X-Institution-ID` on institution-scoped requests. With exactly one active
   membership, the backend can resolve the tenant without it.
5. Refresh with `POST /auth/token/refresh/`; sign out with
   `POST /auth/logout/` and the current refresh token. A successful logout
   returns `204` and blacklists that refresh token.

The header selects a context only after the server verifies the caller has an
active membership in an active institution. It does not grant access. Campus
Manager endpoints additionally restrict rows and writes to assigned campuses.
Notifications are user-scoped and do not require `X-Institution-ID`.
Platform institution routes require `is_platform_admin` and deliberately ignore
tenant context. The `/admin/` Django Admin link uses Django's separate session
login and its own `is_staff` permission; a UniSpace JWT alone does not sign into
Django Admin.

### Pagination and common query options

Most Django REST Framework list endpoints use page-number pagination, default
page size 20. Paginated responses have `count`, `next`, `previous`, and
`results`. A `next` value may be an absolute URL; follow it as returned.

Where enabled, list endpoints accept:

| Query | Meaning |
| --- | --- |
| `page` | Page number. |
| `search` | Text search over the endpoint’s documented searchable fields. |
| `ordering` | One of the endpoint’s allowed sort fields; prefix with `-` for descending. |

Unknown filters, invalid UUIDs, invalid status choices, and invalid intervals
are rejected. Not every endpoint supports `search` or `ordering`; see each
group below.

### Common response codes

| Code | Meaning |
| --- | --- |
| `200` | Read or successful update/action. |
| `201` | Successful creation. |
| `204` | Successful no-content action. |
| `400` | Invalid field, query, or lifecycle input. Booking/maintenance domain errors commonly use `{ "detail": { "code": "...", "detail": "..." } }`. |
| `401` | Missing, invalid, or expired access token. |
| `403` | Authenticated caller lacks the role, or the institution is not active. |
| `404` | Object is absent or outside the caller’s institution/campus scope. |
| `409` | Lifecycle state or operational conflict (for example an overlap). |
| `429` | Login/password-reset rate limit. Inspect `Retry-After`. |
| `503` | Authentication throttle cache is unavailable; configure the cache table. |

## Public and account routes

| Method and path | Purpose | Access / body |
| --- | --- | --- |
| `GET /health/` | Database readiness response. | Public; no tenant context. Not a full monitoring endpoint. |
| `POST /api/v1/auth/token/` | Obtain access and refresh JWTs. | Public; `{ "email", "password" }`; throttled. |
| `POST /api/v1/auth/token/refresh/` | Rotate/refresh access token. | Refresh-token body (`refresh`). |
| `POST /api/v1/auth/logout/` | Blacklist the caller’s refresh token. | Authenticated; `{ "refresh" }`; returns 204. |
| `GET /api/v1/users/me/` | Profile, memberships, campus assignments, selected institution, `is_platform_admin`. | Authenticated; optional institution header. |
| `POST /api/v1/auth/password-reset/` | Request reset email. | Public; `{ "email" }`; throttled and non-enumerating. |
| `POST /api/v1/auth/password-reset/confirm/` | Set a new password. | Public; `{ "uid", "token", "new_password" }`; throttled. |

## Institution, campus, member, and invitation routes

Platform routes are global operations endpoints and are not scoped by
`X-Institution-ID`:

| Method and path | Purpose | Access / constraints |
| --- | --- | --- |
| `GET /api/v1/platform/institutions/` | List institution status, contact, creation date, campus/resource/active-member counts. | Platform Admin only. Optional `status` (`pending`, `active`, `suspended`) and `search` across name/email/phone. |
| `POST /api/v1/platform/institutions/{id}/status/` | Activate, suspend, or reactivate an institution. | Platform Admin only; body `{ "status": "active|suspended", "reason": "..." }`. Suspension requires a reason; transitions are validated and audited. |

The platform console links to Django Admin at `/admin/`. That page requires a
separate Django session and staff access; sharing credentials does not create
single sign-on.

| Method and path | Purpose | Access / constraints |
| --- | --- | --- |
| `GET /api/v1/institutions/{id}/` | Read active institution settings and platform caps. | Active tenant member; ID must match active institution. |
| `PATCH /api/v1/institutions/{id}/` | Update contact details and optional booking caps. | Institution Admin. Caps may be lower than or equal to platform max (4 hours / 60 days); `null` inherits. Writes are audited. |
| `GET /api/v1/campuses/` | List campuses. | Active tenant members; Campus Managers see assigned campuses. Supports `status`, `search`, `ordering`. |
| `POST /api/v1/campuses/` | Create campus. | Institution Admin. May include IANA `timezone` at creation. |
| `GET /api/v1/campuses/{id}/` | Read campus. | Active tenant member in scope. |
| `PUT/PATCH /api/v1/campuses/{id}/` | Update campus. | Institution Admin; timezone change is locked after booking/maintenance records exist and cannot be cleared. |
| `POST /api/v1/campuses/{id}/activate/` or `/deactivate/` | Change campus status. | Institution Admin. No request fields. |
| `GET/POST /api/v1/buildings/` | List/create buildings. | Read for active tenant members; writes for Institution Admin or Campus Manager in assigned scope. Filters: `campus_id`, `status`; search and ordering supported. |
| `GET/PUT/PATCH /api/v1/buildings/{id}/` | Read/update a building. | Same tenant and campus rules. |
| `POST /api/v1/buildings/{id}/activate/` or `/deactivate/` | Change building status. | Institution Admin or assigned Campus Manager. No request fields. |
| `GET/POST /api/v1/campus-assignments/` | List/create Campus Manager campus assignments. | Institution Admin only. Create body uses `membership_id` and `campus_id`. |
| `DELETE /api/v1/campus-assignments/{id}/` | Remove assignment. | Institution Admin only. |
| `GET /api/v1/memberships/` | List institution memberships. | Institution Admin. Filters: `role`, `status`; search by name/email; ordering by joined date/email. |
| `GET /api/v1/memberships/{id}/` | Read membership detail. | Institution Admin. |
| `PATCH /api/v1/memberships/{id}/` | Change membership role. | Institution Admin; body `{ "role": "student|lecturer|campus_manager|institution_admin" }`; protected-admin transition rules apply. |
| `POST /api/v1/memberships/{id}/suspend/` or `/reactivate/` | Change membership status. | Institution Admin; empty body; self/last-admin/transition guards apply. Writes are audited. |
| `GET /api/v1/audit-events/` | Read institution membership/settings audit events. | Institution Admin. Filters: `action`, `object_type`, `object_id`; newest first. |
| `GET /api/v1/audit-events/{id}/` | Route is registered for audit detail. | **Implementation gap:** its current view has no GET handler; treat as unsupported (405) until fixed. The frontend uses the list endpoint. |
| `GET/POST /api/v1/invitations/` | List/create member invitations. | Institution Admin; Campus Manager can invite only students/lecturers for assigned campuses. Invitation body uses `email`, `role`, and optional `campus_ids`. |
| `POST /api/v1/invitations/{id}/resend/` | Retry invitation email. | Invitation manager in scope. Rotates token; old link stops working. |
| `POST /api/v1/invitations/{id}/revoke/` | Revoke invitation. | Invitation manager in scope. |
| `POST /api/v1/invitations/preview/` | Validate token and preview institution/role/campuses. | Public; `{ "token" }`. |
| `POST /api/v1/invitations/accept/` | Accept invitation and create/activate membership. | Public; token plus password/name fields as applicable. Returns 201. |

## Resource catalogue routes

| Method and path | Purpose | Access / constraints |
| --- | --- | --- |
| `GET/POST /api/v1/resource-types/` | List/create institution resource types. | Read for tenant members; writes for Institution Admin. Supports `is_active`, `search`, `ordering`. |
| `GET/PUT/PATCH /api/v1/resource-types/{id}/` | Read/update resource type. | Same rules; global types, if present, are read-only. |
| `GET/POST /api/v1/resource-features/` | List/create institution features. | Read for tenant members; writes for Institution Admin. Supports `search`, `ordering`. |
| `GET/PUT/PATCH /api/v1/resource-features/{id}/` | Read/update feature. | Same rules. |
| `GET/POST /api/v1/resources/` | Browse/create resources. | Read for tenant members; writes for Institution Admin or Campus Manager in assigned scope. Supports `campus_id`, `building_id`, `resource_type_id`, `feature_id`, `capacity_min`, `capacity_max`, `status`, `search`, and `ordering`. |
| `GET/PUT/PATCH /api/v1/resources/{id}/` | Read/update resource. | Same tenant/campus rules. Resource cannot be moved to another building by update. |
| `POST /api/v1/resources/{id}/activate/` or `/deactivate/` | Change resource status. | Institution Admin or assigned Campus Manager; empty body. |

Availability discovery can also be requested on `GET /resources/` by supplying
both `available_from` and `available_to` as offset-aware timestamps. The
interval must be positive and no longer than seven days. Results omit inactive
locations/resources and resources overlapping an approved booking or
scheduled/in-progress maintenance. This is not a reservation.

## Booking and amendment routes

| Method and path | Purpose | Access / body |
| --- | --- | --- |
| `GET /api/v1/bookings/` | List bookings. | Active membership; requesters see own bookings, Campus Managers see assigned-campus bookings, Institution Admins see institution bookings. Filters: `status`, `resource_id`, `campus_id`, `start_from`, `end_to`; search/order supported. |
| `POST /api/v1/bookings/` | Create a pending booking request. | Lecturer/Student requester. Body: `resource_id`, `start_at`, `end_at`, `purpose`. |
| `GET /api/v1/bookings/{id}/` | Booking detail, event history, amendments. | Same booking scope. |
| `PATCH /api/v1/bookings/{id}/` | Edit a pending request. | Requester and lifecycle rules apply. Optional `resource_id`, `start_at`, `end_at`, `purpose`. |
| `GET /api/v1/bookings/availability/?resource_id=…&start_at=…&end_at=…` | Check one resource interval. | Active member in resource scope; returns `{ "available": true|false }`. |
| `POST /api/v1/bookings/{id}/approve/` | Approve pending request. | Institution Admin or assigned Campus Manager; empty body. Conflict checked again. |
| `POST /api/v1/bookings/{id}/reject/` | Reject request. | Reviewer; body `{ "reason" }`. |
| `POST /api/v1/bookings/{id}/cancel/` | Cancel under lifecycle permissions. | Body `{ "reason" }`; service checks actor and state. |
| `POST /api/v1/bookings/{id}/complete/` | Complete booking. | Reviewer; empty body. |
| `GET /api/v1/bookings/{id}/events/` | Read immutable booking events. | Same booking scope. |
| `GET/POST /api/v1/bookings/{id}/amendments/` | List/request amendment. | Active booking scope; create body may include `resource_id`, `start_at`, `end_at`, `purpose` (at least one change). |
| `GET /api/v1/bookings/{id}/amendments/{amendment_id}/` | Read amendment. | Same booking scope. |
| `POST /api/v1/bookings/{id}/amendments/{amendment_id}/approve/` | Approve proposed change. | Reviewer; empty body; rechecks availability. |
| `POST /api/v1/bookings/{id}/amendments/{amendment_id}/reject/` | Reject proposed change. | Reviewer; `{ "reason" }`. |

All booking timestamps must include an offset. Conflicting approved bookings
and maintenance return a conflict response; callers should handle a changed
availability result and retry only after reviewing it.

### Example: discover and request a booking

```http
GET /api/v1/resources/?campus_id=7cc4...&available_from=2027-04-16T10%3A00%3A00%2B03%3A00&available_to=2027-04-16T11%3A00%3A00%2B03%3A00
Authorization: Bearer <access-token>
X-Institution-ID: <institution-uuid>
```

Then submit a request. Availability may change between these calls; creation
validates the interval again and may reject a conflict.

```http
POST /api/v1/bookings/
Authorization: Bearer <access-token>
X-Institution-ID: <institution-uuid>
Content-Type: application/json

{
  "resource_id": "<resource-uuid>",
  "start_at": "2027-04-16T10:00:00+03:00",
  "end_at": "2027-04-16T11:00:00+03:00",
  "purpose": "Project meeting"
}
```

### Example: check availability directly

```http
GET /api/v1/bookings/availability/?resource_id=<resource-uuid>&start_at=2027-04-16T10%3A00%3A00%2B03%3A00&end_at=2027-04-16T11%3A00%3A00%2B03%3A00
Authorization: Bearer <access-token>
X-Institution-ID: <institution-uuid>
```

Response:

```json
{ "available": true }
```

The value is informational at read time. Booking creation and approval remain
authoritative.

## Maintenance routes

| Method and path | Purpose | Access / body |
| --- | --- | --- |
| `GET /api/v1/maintenance/` | List maintenance. | Active tenant membership; Campus Manager scope is assigned campuses. Filters: `campus_id`, `resource_id`, `status`, `start_from`, `end_to`; search/order supported. |
| `POST /api/v1/maintenance/` | Schedule maintenance. | Institution Admin or assigned Campus Manager; `resource_id`, `start_at`, `end_at`, `issue`. |
| `GET /api/v1/maintenance/{id}/` | Read maintenance and events. | Active tenant member within scope. |
| `POST /api/v1/maintenance/{id}/reschedule/` | Change interval. | Admin/assigned manager; `start_at`, `end_at`, optional `reason`. |
| `POST /api/v1/maintenance/{id}/start/` | Start maintenance. | Admin/assigned manager; optional `reason`. |
| `POST /api/v1/maintenance/{id}/complete/` | Complete maintenance. | Admin/assigned manager; optional `reason`. |
| `POST /api/v1/maintenance/{id}/cancel/` | Cancel maintenance. | Admin/assigned manager; optional `reason`. |

Maintenance does not expose generic `PATCH`/`DELETE`; use its lifecycle
actions. Scheduled/in-progress maintenance blocks availability.

## Notifications and analytics

| Method and path | Purpose | Access / query |
| --- | --- | --- |
| `GET /api/v1/notifications/` | List caller’s own notifications. | Authenticated; no institution header. `is_read`, `type`, `search`, `ordering`. |
| `POST /api/v1/notifications/{id}/read/` | Mark own notification read. | Authenticated; returns notification. |
| `POST /api/v1/notifications/read-all/` | Mark all caller’s unread notifications read. | Authenticated; returns `{ "updated": number }`. |
| `GET /api/v1/notifications/unread-count/` | Count caller’s unread notifications. | Authenticated; returns `{ "unread_count": number }`. |
| `GET /api/v1/analytics/overview/` | Counts and booked hours summary. | Institution Admin or Campus Manager. |
| `GET /api/v1/analytics/resources/` | Per-resource activity. | Same; optional `ordering`, `limit`. |
| `GET /api/v1/analytics/peak-periods/` | Campus-local weekday/hour pattern. | Same; all included campuses require configured timezones. |
| `GET /api/v1/analytics/campuses/` | Per-campus activity. | Same. |

Analytics accept `start` and `end` offset-aware ISO 8601 timestamps (default:
the last 30 days, maximum 366 days) and optional `campus_id`, `building_id`,
`resource_type_id`. Campus Managers cannot widen their assigned scope. Reports
count approved booking activity; utilisation percentage is deferred because
opening hours are not modeled.

## Email delivery operations

Email sending is not a synchronous API workflow for operators. Booking email
delivery records can be retried using Django’s `send_pending_emails` command
after checking provider configuration. Invitation resend is an API action and
rotates its token. Do not expose stored delivery message bodies or provider
credentials in client logs.
