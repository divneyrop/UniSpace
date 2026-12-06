# UniSpace - Engineering State Handoff

> Purpose: Persistent implementation context shared between
> ChatGPT (Principal Architect), VS Code (Builder), and Claude
> (Reviewer / Technical Mentor).

Last Updated: 2026-12-06 17:25 UTC
Updated By: Buffy (BE-012 password reset and authentication throttling)
Current Branch: dev
Latest Commit: 24341d0 (BE-012 password reset and authentication throttling)
Overall Project Status: In Progress

---

# 1. PROJECT IDENTITY

Product: UniSpace
Product Type: Multi-tenant Campus Resource & Booking SaaS

Backend:
- Django
- Django REST Framework
- Simple JWT
- PostgreSQL

Frontend:
- React
- Vite
- Axios
- Bootstrap 5 + custom CSS design system (Archivo / Newsreader)

Deployment:
- Render
- Vercel
- Neon PostgreSQL

Primary Objective:
Digitise institutional resource discovery, management,
availability, booking, approval and utilisation reporting.

Initial Deployment: One university.
Long-term Direction: Multiple institutions.

---

# 2. CURRENT DEVELOPMENT POSITION

Current Phase: MVP Phase 2-3 - Institution, Resource and Invitation Foundations

Phase Objective:
Deliver tenant-scoped institution, campus, building and resource workflows,
then complete booking, notification and analytics workflows end-to-end.

Phase Status: In Progress

Completed:
- Custom JWT user model and email-normalized authentication.
- Access and refresh JWT authentication with refresh-token rotation and logout blacklist.
- Institution membership, role, platform-admin and active-institution resolution.
- Institution, campus, building, membership-campus and invitation models and migrations.
- Institution lifecycle filtering for active tenant context.
- Campus and campus-assignment management.
- Building management.
- Institution invitation preview, create, resend, revoke and acceptance workflows.
- Resource types, resource features and resources.
- Booking persistence model, tenant booking-limit caps and PostgreSQL
  approved-booking exclusion constraint.
- Booking model validation for interval shape, time bounds, status of
  requester membership and institution, resource status, and tenant
  consistency.
- Transactional booking lifecycle services and maintenance scheduling
  lifecycle/API (including query filters, creator/location metadata, detail
  event history, `campus_timezone_not_configured` error code, immutable
  events, and shared Resource-row locking).
- Tenant-scoped booking and availability REST APIs, including explicit
  booking review and amendment actions.
- Tenant-scoped, role-scoped and campus-scoped resource discovery and management APIs.
- React login, session refresh, institution selection, role-aware Bootstrap 5
  navigation shell, and invitation UI.
- React resource discovery, resource management, invitation management and
  invitation acceptance UI.
- React maintenance workspace (`BE-006`) with campus-timezone-aware input and
  display, filtering, detail event history, explicit lifecycle actions, conflict
  handling (`maintenance_booking_conflict`, `campus_timezone_not_configured`),
  and Vitest + React Testing Library component tests.
- React requester booking workspace for Lecturers and Students (list, detail,
  availability lookup, create, edit pending, cancel with reason) against
  `/api/v1/bookings/`.
- Bootstrap 5 + custom CSS "allocation register" design system replacing the
  earlier `@fontsource/inter` styling: shared tokens, Archivo/Newsreader type,
  restyled login day sheet, workspace shell, ledger grids, status stamps and
  responsive layouts. Invitations and the expanded resource-management panel
  were re-checked at 390px with no horizontal overflow.

In Progress:
- Booking approval queue and institution settings screens remain placeholders in
  `App.jsx`; the backend gaps recorded in section 8.1 must land first.

Not Started:
- Generic audit events and membership administration (BE-008, section 8.1).
- QR, M-Pesa, AI, real-time updates and exam scheduling.

Blocked:
- None for the handoff itself.

IMPORTANT:
Only mark functionality complete when implementation and
relevant tests have been verified.

---

# 3. ARCHITECTURAL INVARIANTS

These must not be changed without explicit approval.

## Multi-tenancy

Architecture: Shared-schema row-level multi-tenancy.

Hierarchy:

Institution
  └── Campus
       └── Building
            └── Resource

Tenant Context:
- X-Institution-ID request header.
- InstitutionMembership.
- Institution-aware authorization.
- Campus-level authorization where applicable.

Requirements:
- All tenant endpoints must enforce tenant isolation.
- No unscoped cross-tenant queryset access.
- Never trust client-provided institution IDs without
  authorization checks.
- Platform administration is distinct from tenant administration.

## Institution Lifecycle

Statuses:
- pending
- active
- suspended

Tenant endpoints must reject pending and suspended institutions
with HTTP 403.

Verified: `resolve_active_membership` in `apps/institutions/permissions.py`
rejects pending and suspended institutions selected via `X-Institution-ID` with
HTTP 403 while keeping unknown or out-of-membership active institutions as 404.

## Booking Integrity

Required database mechanisms:
- PostgreSQL tstzrange.
- btree_gist extension.
- GiST exclusion constraints.
- transaction.atomic().

Python-level availability checks are supplementary only.

## MVP Infrastructure Restrictions

Do not introduce without approval:
- Celery.
- Redis.
- WebSockets.
- Microservices.
- Additional infrastructure.

Priority: Complete core Phase 2-3 workflows end-to-end.

---

# 4. IMPLEMENTATION REALITY

This section describes what actually exists in the repository.

## Backend

Django Apps:
- accounts: custom user model, JWT login, logout and account-context APIs,
  non-enumerating password reset, and scoped login/reset throttling backed by
  the shared database cache.
- institutions: institution hierarchy, memberships, campus assignments,
  campus/building management and invitations.
- resources: resource types, features and tenant-scoped resource management.
- bookings: booking persistence and PostgreSQL overlap constraints,
  transactional booking lifecycle services and tenant-scoped booking and
  availability APIs, maintenance scheduling services/API, immutable
  booking and maintenance events, and shared availability locking.
- notifications: `Notification` and `EmailDelivery` models, a booking-event
  notification service scheduled with `transaction.on_commit`, an own-only
  notification API (list, read, read-all, unread-count), post-commit email
  delivery through the configured backend, and the `send_pending_emails`
  retry command.
- analytics: model-free read-only reporting app; selectors aggregate approved
  booking records behind four tenant- and campus-scoped endpoints, with no
  analytics store, caching or utilisation percentage (D-14 deferred).

Implemented Models:
- User: custom UUID-based authentication user with platform-admin flag.
- Institution: tenant lifecycle and institutional metadata.
- InstitutionMembership: institution role and active/invited/suspended membership.
- Campus: institution-owned campus with lifecycle and an optional,
  deliberately configured IANA timezone.
- Building: campus-owned building with lifecycle.
- MembershipCampus: campus assignment for campus managers.
- InstitutionInvitation / InstitutionInvitationEvent: invitation lifecycle and audit events.
- ResourceType / ResourceFeature / ResourceFeatureLink / Resource:
  resource catalog and institution-scoped inventory.
- Booking / BookingAmendment / BookingEvent / MaintenanceRecord /
  MaintenanceEvent: booking lifecycle persistence and immutable histories.
- Notification / EmailDelivery: per-user booking notifications derived from
  `BookingEvent` and recorded email delivery state with retry support.

Implemented API Endpoints:
- POST /api/v1/auth/token/: JWT login.
- POST /api/v1/auth/token/refresh/: refresh JWT.
- POST /api/v1/auth/logout/: blacklist refresh JWT.
- POST /api/v1/auth/password-reset/ and /auth/password-reset/confirm/:
  generic non-enumerating reset request and single-use token confirmation.
  Login and both reset endpoints are scoped-throttled (`auth_login`
  10/min, `auth_password_reset` 5/hour, `auth_password_reset_confirm`
  10/hour by default, environment-configurable) and return 429 with
  Retry-After; a missing cache table returns 503
  `throttle_cache_unavailable`.
- GET /api/v1/users/me/: account, memberships and active institutional context.
- CRUD and activate/deactivate endpoints for /api/v1/campuses/.
- Campus responses include the nullable `timezone`; only Institution
  Admins may set or change it on existing campuses.
- CRUD and activate/deactivate endpoints for /api/v1/buildings/.
- CRUD and delete endpoints for /api/v1/campus-assignments/.
- GET /api/v1/memberships/: active institutional membership summaries.
- Create/list/resend/revoke/preview/accept endpoints for /api/v1/invitations/.
- CRUD and activate/deactivate endpoints for /api/v1/resources/.
- CRUD endpoints for /api/v1/resource-types/ and /api/v1/resource-features/.
- Tenant-scoped maintenance list/create/detail endpoints with `campus_id`,
  `resource_id`, `status`, `start_from`/`end_to` filtering, ordering, search,
  read-only `events` history on detail/action responses, and explicit
  reschedule, start, complete, and cancel actions. Generic PATCH/DELETE
  are not exposed.
- Tenant- and campus-scoped booking list/create/detail/edit endpoints,
  explicit approval/rejection/cancellation and amendment actions, plus a
  shared booking-and-maintenance availability endpoint. Generic PUT and
  lifecycle-field updates are not exposed.
- GET /api/v1/notifications/ with `is_read`/`type` filters, search and newest-first
  ordering; POST /api/v1/notifications/{id}/read/ and /notifications/read-all/;
  GET /api/v1/notifications/unread-count/. These are user-owned and need no
  X-Institution-ID.
- GET /api/v1/analytics/overview/, /analytics/resources/, /analytics/peak-periods/
  and /analytics/campuses/. Institution Admins report institution-wide; Campus
  Managers are limited to assigned campuses and cannot widen scope with
  `campus_id`; Lecturers and Students receive 403. Shared `start`/`end` window
  (default last 30 days, maximum 366 days) plus `campus_id`, `building_id` and
  `resource_type_id` filters; resources support `ordering` and `limit`.

Authentication:
- Simple JWT access and refresh tokens.
- Email login.
- Refresh rotation and refresh-token blacklist.
- Frontend clears and refreshes sessions centrally.

Tenant Resolution:
- X-Institution-ID is resolved against the authenticated user's active membership.
- One active membership is auto-selected when the user belongs to exactly one active institution.
- Multiple memberships require an explicit institution header.
- Pending/suspended institutions return 403 when selected; unknown or
  out-of-membership active institutions remain 404.

Authorization:
- Institution Admin, Campus Manager, Lecturer and Student role constants.
- Campus Manager resource and invitation scope is limited to assigned campuses.
- Institution Admin manages catalog and campus assignments.
- Platform admin is represented by a user flag but no tenant endpoint bypass is implemented.

Booking Conflict Enforcement:
- Booking model and initial migration are implemented.
- Only approved bookings block, with `[start_at, end_at)` intervals.
- PostgreSQL `btree_gist` and partial GiST exclusion constraint are applied
  to the configured development database.
- Model validation enforces positive future intervals, the platform's
  4-hour/60-day caps, stricter institution/campus overrides, active
  membership/institution/resource and same-institution consistency.
- Booking and maintenance services lock the same Resource rows and check
  approved bookings plus blocking maintenance records. Maintenance writes
  return `maintenance_booking_conflict` without changing bookings.

Database Extensions and Constraints:
- Institutions, resources and invitations use UUIDs, unique constraints and indexes.
- Booking exclusion constraint: same resource + overlapping `tstzrange`
  `[)` only while status is `approved`.
- Institution/campus booking-limit overrides are constrained not to exceed
  platform caps.
- `btree_gist` is installed in the configured PostgreSQL database.
- `makemigrations --check --dry-run` reports no missing migrations.

## Frontend

Implemented Pages:
- Login.
- Authenticated overview.
- Resource browser and management.
- Maintenance workspace (`MaintenanceWorkspace`, `MaintenanceForm`,
  `MaintenanceDetailPanel`).
- Requester booking workspace (`BookingWorkspace`) for Lecturers and Students.
- Invitation management and invitation acceptance.

Implemented Components:
- AuthProvider and Axios JWT/session context.
- Institution selector.
- Role-aware Bootstrap 5 workspace navigation.
- Allocation-register design system: `index.css` tokens, Archivo/Newsreader
  variable fonts and the Bootstrap 5 variable bridge; `App.css` login, chrome,
  ledger and status-stamp surfaces.
- Resource filtering and pagination.
- Campus/building/resource creation and lifecycle controls.
- Maintenance filtering, campus-timezone scheduling/rescheduling, explicit
  lifecycle actions with confirmation, conflict handling, and event timeline.
- Invitation creation, resend and revoke controls.

Authentication State:
- Access and refresh tokens are held in frontend memory.
- Axios attaches bearer and X-Institution-ID headers.
- Axios refreshes access tokens on 401 and signs out after refresh failure.

API Integration:
- Central Axios client.
- Institution context is sent for tenant operations.
- API and validation errors are surfaced in existing panels.

Role-Based UI:
- Institution Admin navigation, catalog/invitation/maintenance controls, and
  booking approval/settings placeholders.
- Campus Manager resource, invitation, maintenance controls, and booking
  approval placeholder.
- Lecturer and Student resource discovery and "My bookings" workspace
  (maintenance navigation and actions hidden).
- Bootstrap 5 shell with the custom design system split between `index.css`
  (tokens, type, variable bridge) and `App.css` (surfaces and responsive).

---

# 5. DATABASE AND MIGRATION STATE

Database: PostgreSQL (configured); SQLite is available for local fallback

Latest Applied Migration:
- institutions 0006_campus_timezone
- bookings 0003_maintenanceevent_and_more
- resources 0001_initial
- accounts 0002_user_email_verified_at
- notifications 0001_initial, 0002_emaildelivery

Pending Migrations:
- None detected by makemigrations --check --dry-run

Important Constraints:
- Booking interval must be positive and no longer than four hours.
- Approved booking exclusion: same resource and overlapping half-open
  timestamp range.
- Campus timezone is a validated IANA identifier; existing campuses may
  remain unset until an Institution Admin deliberately configures them.
- Institution and campus booking limits can only be stricter than the
  platform maxima (240 minutes and 60 days).
- InstitutionMembership unique (user, institution).
- MembershipCampus unique (membership, campus).
- Campus unique nonblank code within institution.
- Building unique nonblank code within campus.
- Pending invitation unique case-insensitive email within institution.
- ResourceFeature unique case-insensitive name within institution.
- ResourceType unique case-insensitive name for global and institutional types.
- ResourceFeatureLink unique (resource, feature).

Extensions:
- `btree_gist` installed by `bookings.0001_initial`.

Cache Table:
- `unispace_throttle_cache` backs `DatabaseCache` for authentication
  throttling. It is created by `python manage.py createcachetable`, not by a
  migration, and must be created in every environment before serving traffic.

Known Schema Issues:
- The analytics app is intentionally model-free, so it has no migrations.

Data Migration Risks:
- The new PostgreSQL extension and exclusion constraint were applied and
  verified against PostgreSQL.
- There were no existing bookings; the initial booking migration is
  schema-only.
- `institutions.0006_campus_timezone` adds a nullable field without a
  default or data backfill. Applied to PostgreSQL with one existing campus;
  that row remained present and unconfigured (`timezone IS NULL`).

---

# 6. TESTING STATE

Last Test Run: 2026-12-06

Backend:
- PostgreSQL: 193 tests passed on 2026-12-06 across thirteen explicit
  app/module labels, including 12 in-app notification tests, 7 email delivery
  tests, 21 analytics tests (`apps.analytics.test_metric_definitions`,
  `apps.analytics.test_analytics_api`) and 13 password reset/throttling tests
  (`apps.accounts.test_password_reset`). `manage.py check` is clean.
- Authentication throttling is verified against the database cache table: the
  test runner runs `createcachetable` after creating the test database, so the
  configured production backend is exercised rather than an in-memory
  substitute.
- Booking exclusion behavior and migration were verified on PostgreSQL.
- PostgreSQL booking-approval versus maintenance-scheduling concurrency
  verification remains in the regression suite and uses independent worker
  connections with a synchronization barrier.
- Campus-local UTC conversion, spring/fall DST transitions, API
  validation and timezone-change permissions passed.

Frontend:
- Unit and Component Tests (Vitest + React Testing Library): 19 passed
  (`client.test.js` 2, `campusTime.test.js` 4, `BookingWorkspace.test.jsx` 6,
  `MaintenanceWorkspace.test.jsx` 7).
- Integration / E2E tests: Not Run (mocked API responses used in component suite).
- Build: Pass (`vite build`, 92 modules transformed).
- Lint: Pass (`eslint .`).

PostgreSQL Verification:
- `btree_gist`: Installed by migration and verified present.
- Exclusion constraint: Migration applied and PostgreSQL test cases passed
  for overlap rejection, adjacency, pending/cancelled rows and distinct
  resources.
- Booking approval and maintenance scheduling use the same locked Resource
  row; the concurrent race test verified they cannot both reserve overlapping
  blocking intervals.

Test Commands:
- `backend\.venv\Scripts\python.exe backend\manage.py check` - passed (0 issues).
- `backend\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run` - no changes detected.
- `backend\.venv\Scripts\python.exe backend\manage.py test apps.accounts.tests apps.institutions.tests apps.resources.tests apps.bookings.tests apps.bookings.test_services apps.bookings.test_maintenance apps.bookings.test_maintenance_api apps.bookings.test_booking_api --keepdb --noinput` - 131 passed on PostgreSQL.
- `git diff --check` - passed.
- `npx vitest run` (in `frontend/`) - 19 passed (`client.test.js` 2, `campusTime.test.js` 4, `BookingWorkspace.test.jsx` 6, `MaintenanceWorkspace.test.jsx` 7).
- `npm run lint` (in `frontend/`) - passed.
- `npm run build` (in `frontend/`) - passed; 92 modules transformed.

Known Failures:
- The initial unlabelled Django test command discovered zero tests.
- Multi-label test discovery can collide on `tests` modules; app-level
  explicit labels were used for the verified runs.

IMPORTANT:
Never report a test as passing unless it was actually executed.

---

# 7. APPROVED ARCHITECTURAL DECISIONS

| ID | Decision | Status | Reference |
|---|---|---|---|
| ADR-001 | Shared-schema tenancy | Approved | Protocol / TDD |
| ADR-002 | InstitutionMembership | Approved | Protocol / TDD |
| ADR-003 | PostgreSQL booking integrity | Approved | Protocol / TDD |

Additional Decisions:
- Institution header: X-Institution-ID.
- Tenant hierarchy: Institution -> Campus -> Building -> Resource.
- Institution statuses: pending, active, suspended.
- Membership statuses: invited, active, suspended.
- Pending and suspended selected institutions return 403; unknown or
  out-of-membership active institutions return 404.
- Pending booking requests do not reserve resource availability.
- Approved bookings reserve availability.
- Platform maxima: 4-hour duration and 60-day advance window; institution
  and campus settings may only tighten them.
- PostgreSQL `tstzrange` exclusion protects approved bookings only;
  interval semantics are `[start_at, end_at)`.
- Booking and maintenance workflows will lock the same Resource row;
  shared occupancy table is not approved.
- Approved booking amendments preserve the original approved booking slot
  until amendment approval.
- Each campus uses an explicitly configured IANA timezone; no universal
  timezone default is permitted. Only Institution Admins may change it.

Proposed but Not Approved:
- Exact API contract details not already present in the TDD.

---

# 8. KNOWN ISSUES AND TECHNICAL DEBT

| ID | Issue | Severity | Impact | Status |
|---|---|---|---|---|
| BUG-001 | Booking APIs are not implemented | Critical | Booking actions are not exposed over REST | Resolved in BE-005 |
| BUG-002 | Booking services must require campus timezone configuration before interpreting local times | High | Booking operations must be blocked until campus timezone is configured | Resolved in BE-003 services |
| BUG-003 | Notifications and analytics are unimplemented | Medium | Follow-on MVP features unavailable | Resolved in BE-009, BE-010 and BE-011 |
| BUG-004 | Booking approvals and institution settings still render placeholders | Medium | Approval and settings workflows incomplete | Partially resolved: requester booking workspace implemented |
| BUG-005 | Multi-label Django test discovery can collide on app test modules | Low | Prefer explicit app test labels | Open |

### 8.1 V1 MVP backend gap register (audited 2026-12-06)

Audited against `MVP TDD.md`, the ADR and this handoff. Every row is absent
from repository code unless stated otherwise. Ordered by frontend dependency.

Drafted implementation tickets (all under `docs/tickets/`):
`BE-007-institution-settings-api.md` (GAP-001),
`BE-008-membership-administration-and-audit-events.md` (GAP-002, GAP-008),
`BE-009-in-app-notifications.md` (GAP-003),
`BE-010-email-delivery-pipeline.md` (GAP-004),
`BE-011-analytics-and-reporting.md` (GAP-005),
`BE-012-password-reset-and-auth-throttling.md` (GAP-006, GAP-007),
`BE-013-availability-aware-discovery.md` (GAP-009) and
`BE-014-deployment-hardening.md` (GAP-010, GAP-011).

| ID | Missing capability | Reference | Severity | Frontend dependency |
|---|---|---|---|---|
| GAP-001 | No institution settings API. `Institution` has no serializer, `GET/PATCH /api/v1/institutions/` and `/institutions/{id}/` do not exist; name, email, phone and booking caps are editable only in Django Admin. | TDD 5.4, 12.2 | High | Institution settings screen; admin visibility of booking caps |
| GAP-002 | Membership administration is list-only. `/api/v1/memberships/` is a `ListAPIView`; no detail, role change, suspend/reactivate or removal endpoint, and no membership audit. | TDD 6.3, 15.4 | High | User management beyond invitations; campus manager assignment depends on existing list |
| GAP-003 | Notifications are absent. `apps/notifications` has no model, migration, serializer or route, and booking/maintenance services create no notification records. | TDD 10, 12.2 | High | Notification centre and booking-status feedback |
| GAP-004 | Email delivery is unconfigured. Settings read only `EMAIL_BACKEND` and `DEFAULT_FROM_EMAIL`; `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` from TDD 17.2 are not wired, provider decision D-16 is open, and invitation mail uses the console backend with no delivery status or retry. | TDD 10.3, 17.2 | High (deployment) | Notification and invitation delivery |
| GAP-005 | Analytics are absent. `apps/analytics` is a stub with no aggregation queries, endpoints or tenant/campus scoping tests. D-14 is deferred: v1 reports booked hours and counts only, with no utilisation percentage until opening-hour calendars exist. | TDD 11, 12.2, D-14 | Medium | Activity and utilisation-report dashboards |
| GAP-006 | Password reset is absent. No `/api/v1/auth/password-reset/` or confirmation endpoints; TDD 6.4 and D-17 require a time-limited email reset before production, expressly deferred from the login slice. | TDD 6.4, D-17 | High (release) | Sign-in recovery; no current screen |
| GAP-007 | Login throttling is absent. `REST_FRAMEWORK` defines no throttle classes, although TDD 15.1 requires rate limiting for login and password reset. | TDD 15.1 | Medium | None (security) |
| GAP-008 | No generic audit trail. `BookingEvent`, `MaintenanceEvent` and `InstitutionInvitationEvent` exist, but membership, resource, campus and institution changes raise no `AuditEvent`. | TDD 7.2, 15.1 | Medium | Admin activity history; pairs with GAP-002 |
| GAP-009 | Resource discovery has no availability interval filter. `ResourceFilter` covers campus, building, type, capacity and feature, so discovery relies on the separate `/bookings/availability/` call. | TDD 8.2 | Low | Browse-resources availability filter |
| GAP-010 | No health/readiness endpoint for Render health checks. | TDD 17.3 | Low | None (deployment) |
| GAP-011 | Production settings are incomplete. `CSRF_TRUSTED_ORIGINS` documented in TDD 17.2 is never read, secure-cookie/HTTPS settings are unverified, and required production environment variables are not validated at startup. | TDD 15.1, 17.2 | Medium (deployment) | None (deployment) |

GAP-003 and GAP-004 are now implemented by BE-009 and BE-010: booking events
raise notifications after commit, and each notification produces an
`EmailDelivery` row that is sent through the configured backend and retried by
`python manage.py send_pending_emails --limit=<n>`. GAP-005 is implemented by
BE-011: the four read-only analytics endpoints report approved counts, clipped
booked hours, most/least-used resources, campus-local peak periods and campus
activity, with pending demand reported separately and the utilisation
percentage left deferred under D-14. GAP-006 and GAP-007 are implemented by
BE-012: non-enumerating password reset with single-use tokens, plus scoped
login/reset throttling shared through the database cache. The remaining GAP
rows are still open.

Technical Debt:
- Add a repeatable PostgreSQL verification service/configuration for CI.
- Separate test discovery configuration or test package structure if app
  test modules are to be run without explicit labels.

Security Concerns:
- Booking endpoints use active tenant membership and campus-scoped querysets;
  lifecycle actions delegate to services that enforce reviewer/requester
  permissions and shared Resource-row locking.

Performance Concerns:
- PostgreSQL exclusion constraint creates GiST backing index; measure
  additional query indexes when booking list/availability APIs exist.
- Analytics aggregation runs per request with no caching; revisit only after
  measuring the approved-booking volume on production data.

---

# 9. OPEN ARCHITECTURAL QUESTIONS

| ID | Question | Impact | Owner | Status |
|---|---|---|---|---|
| DEC-001 | Which exact statuses block resource time? | Overlap policy and exclusion constraint | Architect | Resolved: approved only |
| DEC-002 | What status response applies to pending/suspended institutions? | API consistency and security | Architect | Resolved: 403 |
| DEC-003 | Can institution/campus booking policies loosen platform caps? | Booking validation policy | Architect | Resolved: no |
| DEC-004 | Which utilisation denominator and peak-period definition apply (TDD D-14)? | Analytics metric definitions and tests | Architect | Deferred: v1 reports booked hours and counts only; utilisation awaits opening-hour calendars |
| DEC-005 | Which email provider and delivery strategy applies for v1 (TDD D-16)? | Notification delivery, GAP-004 | Architect | Resolved: provider-agnostic SMTP; synchronous send after commit with recorded delivery and command-driven retry |

The BE-005 booking and availability API contract is implemented as specified
in the approved ticket.

---

# 10. CURRENT TASK

Ticket ID: UNISPACE-FE-001 & V1 MVP Backend Gap Audit
Title: Frontend Allocation-Register Identity, Responsive Review & Backend Gap Register

Status:
Frontend identity (commits `11a0143`, `d6d1851`) implemented and pushed to
`dev`. BE-009 (GAP-003), BE-010 (GAP-004), BE-011 (GAP-005) and BE-012
(GAP-006, GAP-007) are implemented and tested on PostgreSQL. The remaining
backend slices are institution settings (GAP-001) plus membership
administration (GAP-002, GAP-008), then deployment hardening (GAP-010,
GAP-011) and the discovery filter (GAP-009).

# 11. LAST COMPLETED TASK

Tickets:
UNISPACE-FE-001 Frontend Allocation-Register Identity & Responsive Review, and the V1 MVP Backend Gap Audit.

Implementation Summary:
- Replaced the interim `@fontsource/inter` styling with a custom CSS design system on Bootstrap 5: token and type layer in `index.css`, surface styling in `App.css`, and Archivo/Newsreader variable fonts.
- Rebuilt the login screen as a split day-sheet timetable and sign-in sheet; removed the `card`/`card-body` padding override and negative label margin in favour of `.login-field` spacing.
- Restyled workspace chrome, ledger grids, status stamps and the resource, invitation, maintenance and booking surfaces; fixed invitation-row flex, stretched management cards and the odd-count resource grid cell.
- Verified invitations and the expanded resource-management panel at 390px (no horizontal overflow), fixed the mobile login inset and topbar action alignment, and corrected invitation/management capitalisation.
- Added the requester booking workspace and its Vitest suite; audited the backend against the TDD and ADR and recorded the v1 MVP gap register in section 8.1.

Tests Executed:
- Frontend `npx vitest run`: 19 passed (`client.test.js` 2, `campusTime.test.js` 4, `BookingWorkspace.test.jsx` 6, `MaintenanceWorkspace.test.jsx` 7).
- Frontend `npm run lint`: passed.
- Frontend `npm run build`: passed (92 modules transformed).
- `git diff --check`: passed.
- Backend suite not re-run in this slice; last verified PostgreSQL run remains 131 passed (2026-12-05).

# 12. NEXT ACTION

Immediate Next Task:
Implement the section 8.1 gaps in dependency order:
1. GAP-001 (`docs/tickets/BE-007-institution-settings-api.md`): institution settings read/update API and serializer validation against the platform caps, then wire the Institution settings screen.
2. GAP-002/GAP-008 (`docs/tickets/BE-008-membership-administration-and-audit-events.md`): membership administration (detail, role change under invitation authority rules, suspend/reactivate) with immutable audit events.
3. Booking approval queue screen against the existing `/api/v1/bookings/?status=pending/` list and approve/reject actions; no new endpoints required.
4. GAP-003/GAP-004 (`docs/tickets/BE-009-in-app-notifications.md`, `BE-010-email-delivery-pipeline.md`): DONE - notification persistence, in-app API and post-commit email delivery for booking lifecycle events, with the `send_pending_emails` retry command.
5. GAP-005 (`docs/tickets/BE-011-analytics-and-reporting.md`): DONE - booked-hours/counts, most/least-used, peak-period and campus reports behind `/api/v1/analytics/`; utilisation percentage deferred with D-14.
6. GAP-009 (`docs/tickets/BE-013-availability-aware-discovery.md`): availability filter on resource discovery.
7. GAP-006/GAP-007 (`BE-012-password-reset-and-auth-throttling.md`): DONE - non-enumerating password reset with single-use tokens and scoped login/reset throttling over the database cache; run `createcachetable` per environment.
8. Release hardening: GAP-010/GAP-011 (`BE-014-deployment-hardening.md`).

---

# 13. HANDOFF NOTES

Important Context:
- PostgreSQL migrations and booking exclusion tests have now passed.
- SQLite migration/test runs remain useful for portable model behavior but
  do not prove the PostgreSQL exclusion constraint.

Recent Changes:
- Implemented BE-012 (password reset and authentication throttling):
  non-enumerating reset request/confirm endpoints, single-use time-limited
  tokens with `invalid_password_reset` errors, scoped `auth_login`,
  `auth_password_reset` and `auth_password_reset_confirm` throttles read from
  environment-configurable settings, `DatabaseCache` on
  `unispace_throttle_cache`, and a clear 503 `throttle_cache_unavailable`
  configuration error. Added 13 tests
  (`apps.accounts.test_password_reset`); backend suite: 193 passed.
- Implemented BE-011 (analytics and reporting): four read-only `/api/v1/analytics/`
  endpoints with window/filter validation, campus-local peak buckets, clipped
  booked hours, ordering/limit support and no utilisation percentage. Added 21
  tests (`apps.analytics.test_metric_definitions`,
  `apps.analytics.test_analytics_api`); the overview request runs four queries
  and needed no new index.
- Implemented BE-009 (in-app notifications derived from booking events) and
  BE-010 (post-commit email delivery, `EmailDelivery` state and the
  `send_pending_emails` retry command). Backend suite: 159 passed on
  PostgreSQL.
- Delivered the allocation-register frontend identity (commits `11a0143`, `d6d1851`): custom CSS tokens and surfaces on Bootstrap 5, Archivo/Newsreader type, rebuilt login day sheet, restyled ledger and status surfaces, responsive fixes.
- Added the requester booking workspace (`BookingWorkspace`) and its Vitest suite (`6 passed`).
- Recorded the V1 MVP backend gap register in section 8.1 and refreshed the frontend stack, test counts and next action.
- Added Booking model and approved-only PostgreSQL overlap constraint.
- Added optional institution/campus booking caps, constrained to platform
  maxima.
- Added transactional booking lifecycle services, immutable booking
  events, and shared availability/resource-locking support.
- Added maintenance lifecycle services, explicit tenant-scoped API actions,
  immutable maintenance events, and PostgreSQL booking-versus-maintenance
  concurrency verification.
- Added tenant-scoped booking and availability REST APIs, explicit amendment
  actions, and HTTP-level tenant, authorization and lifecycle tests.
- Updated TDD, ADR and STATUS to match confirmed policies.

Potential Regressions:
- Keep the `index.css` token layer and `App.css` surfaces aligned; do not reintroduce per-screen hard-coded colours or negative-margin form hacks.
- Keep `.login-field` spacing instead of restoring the removed `card-body` padding overrides.
- Keep tenant-mismatch and inactive-membership validation intact.
- Keep approved-only exclusion predicate and `[)` boundaries intact.
- Ensure future maintenance paths lock the Resource row.

Instructions to Next Agent:
- Read section 8.1 before adding endpoints; implement each gap with backend tests and keep this register current.
- Use the persistence model and existing tenant authorization helpers.
- Do not add a shared occupancy table.
- Use PostgreSQL concurrency tests; application-level overlap checks alone
  are insufficient.
- Preserve existing resource and invitation behavior.

---

END OF HANDOFF
