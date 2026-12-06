# UniSpace - Engineering State Handoff

> Purpose: Persistent implementation context shared between
> ChatGPT (Principal Architect), VS Code (Builder), and Claude
> (Reviewer / Technical Mentor).

<<<<<<< HEAD
Last Updated: 2026-12-05 08:20 UTC
Updated By: VS Code (Copilot SDK)
Current Branch: main
Latest Commit: cd2ac23c83ed4c3f2c7cc2ec7835ea543c9c12e0
=======
Last Updated: 2026-12-06 (documentation reconciliation)
Updated By: Docs reconciliation pass (Codebuff agent) - STATUS, ADR-001 and
TDD aligned with branch HEAD `125a219`
Current Branch: main (reconciled from `dev` via PR #6)
Latest Commit: 125a219
>>>>>>> 9a6ee9b87148543aae817263b988cfe3517ddeec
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
- Material UI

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
- React resource discovery and resource-management UI.
- React maintenance workspace (`BE-006`) with campus-timezone-aware input and
  display, filtering, detail event history, explicit lifecycle actions, conflict
  handling (`maintenance_booking_conflict`, `campus_timezone_not_configured`),
  and Vitest + React Testing Library component tests.
- React requester booking workspace (`BookingWorkspace`) with catalog loading,
  availability checks, submission, pending-request edits, reasoned
  cancellation, status filtering, pagination and campus-timezone-aware input and
  display, plus component tests.
- Reviewer-only manual booking completion service and endpoint, the
  `booking_completed` event type, and bookings migration
  `0004_alter_bookingevent_event_type`.

In Progress:
- Reviewer booking frontend (approvals queue, approved-booking amendments and
  booking event history), replacing the remaining `Booking approvals` and
  institution-settings placeholders in `App.jsx` after BE-005 and BE-006.

Not Started:
- Notifications and notification delivery.
- Analytics and utilisation reporting.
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
- accounts: custom user model and JWT login, logout and account-context APIs.
- institutions: institution hierarchy, memberships, campus assignments,
  campus/building management and invitations.
- resources: resource types, features and tenant-scoped resource management.
- bookings: booking persistence and PostgreSQL overlap constraints,
  transactional booking lifecycle services (including reviewer-only manual
  completion), tenant-scoped booking, availability and booking-event APIs,
  maintenance scheduling services/API, immutable booking and maintenance
  events, and shared availability locking.
- notifications: Django app shell only; no implemented models or APIs.
- analytics: Django app shell only; no implemented models or APIs.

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
  `BookingEvent.Type` includes creation, edits, approval, rejection,
  cancellation, completion and amendment events.

Implemented API Endpoints:
- POST /api/v1/auth/token/: JWT login.
- POST /api/v1/auth/token/refresh/: refresh JWT.
- POST /api/v1/auth/logout/: blacklist refresh JWT.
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
  explicit approval/rejection/completion/cancellation and amendment actions,
  read-only booking event history at `GET /api/v1/bookings/{id}/events/`, plus
  a shared booking-and-maintenance availability endpoint. Generic PUT and
  lifecycle-field updates are not exposed.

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
<<<<<<< HEAD
- No btree_gist extension or PostgreSQL booking exclusion constraint is present.
- makemigrations --check --dry-run reports no missing migrations.
- Production settings require a >=50-character Django secret, explicit
  host and HTTPS CSRF-origin lists, PostgreSQL, and an accepted SSL mode.
- Production settings enable HTTPS redirect, secure cookies, one-year HSTS,
  nosniff, DENY framing, and console logging.
- Production CORS still uses the base setting; configure
  CORS_ALLOWED_ORIGINS to the exact frontend origin during deployment.
=======
- Booking exclusion constraint: same resource + overlapping `tstzrange`
  `[)` only while status is `approved`.
- Institution/campus booking-limit overrides are constrained not to exceed
  platform caps.
- `btree_gist` is installed in the configured PostgreSQL database.
- `makemigrations --check --dry-run` reports no missing migrations.
>>>>>>> 9a6ee9b87148543aae817263b988cfe3517ddeec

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
- Resource filtering and pagination.
- Campus/building/resource creation and lifecycle controls.
- Maintenance filtering, campus-timezone scheduling/rescheduling, explicit
  lifecycle actions with confirmation, conflict handling, and event timeline.
- Invitation creation, resend and revoke controls.
- Booking request form with campus-timezone-aware start/end inputs, availability
  check before submission, pending-request editing, reasoned cancellation,
  status filter, pagination and a booking detail panel.
- Booking error mapping for API and validation responses, including
  `booking_conflict` and unconfigured campus timezones.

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
  booking approval/institution settings placeholders.
- Campus Manager resource, invitation, maintenance controls, and booking
  approval placeholder.
- Lecturer and Student browse-resource and requester booking workspace
  (maintenance navigation and actions hidden; reviewer-only completion and
  approvals unavailable).

---

# 5. DATABASE AND MIGRATION STATE

Database: PostgreSQL (configured); SQLite is available for local fallback

Latest Applied Migration:
- institutions 0006_campus_timezone
- bookings 0004_alter_bookingevent_event_type
- resources 0001_initial
- accounts 0002_user_email_verified_at

Pending Migrations:
- None detected at the last verified run (2026-12-05).
- `bookings.0004_alter_bookingevent_event_type` only changes model `choices`
  metadata for the `booking_completed` event type; it adds no column, index or
  constraint.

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

Known Schema Issues:
- Analytics and notifications apps have no migrations.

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

Last Recorded Test Run: 2026-12-05 (not re-run on HEAD as of 2026-12-06)

Backend:
- Suite inventory (counted from source on 2026-12-06): 141 test cases across
  accounts (17), institutions (35), resources (14), booking persistence (10),
  booking services (20), maintenance domain (17), maintenance API (8) and
  booking REST API (20).
- Last recorded execution: 2026-12-05 - 131 passed across accounts (17),
  institutions (32), resources (13), booking persistence (10), booking services
  (20), maintenance domain (16), maintenance API (8) and booking REST API (15).
  That run predates the completion endpoint, the requester booking workspace
  and migration `0004`; the 10 newer cases have not been re-run.
- Booking exclusion behavior and migration were verified on PostgreSQL.
- PostgreSQL booking-approval versus maintenance-scheduling concurrency
  verification remains in the regression suite and uses independent worker
  connections with a synchronization barrier.
- Campus-local UTC conversion, spring/fall DST transitions, API
  validation and timezone-change permissions passed.

Frontend:
- Test files on HEAD (2026-12-06): `campusTime.test.js` (4),
  `MaintenanceWorkspace.test.jsx` (7), `BookingWorkspace.test.jsx` (6) and
  `client.test.js` (2) - 19 cases defined.
- Last recorded execution: 2026-12-05 - 11 passed (`campusTime.test.js` 4,
  `MaintenanceWorkspace.test.jsx` 7). The `client` and `BookingWorkspace`
  suites added with commit `230e0e4` have not been re-run in a recorded run.
- Integration / E2E tests: Not Run (mocked API responses used in component suite).
- Build: Pass (`vite build`, 93 modules transformed) at the last recorded run;
  not re-run on HEAD.
- Lint: Pass (`eslint .`) at the last recorded run; not re-run on HEAD.

PostgreSQL Verification:
- `btree_gist`: Installed by migration and verified present.
- Exclusion constraint: Migration applied and PostgreSQL test cases passed
  for overlap rejection, adjacency, pending/cancelled rows and distinct
  resources.
- Booking approval and maintenance scheduling use the same locked Resource
  row; the concurrent race test verified they cannot both reserve overlapping
  blocking intervals.

Test Commands (last recorded run, 2026-12-05):
- `backend\.venv\Scripts\python.exe backend\manage.py check` - passed (0 issues).
- `backend\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run` - no changes detected.
- `backend\.venv\Scripts\python.exe backend\manage.py test apps.accounts.tests apps.institutions.tests apps.resources.tests apps.bookings.tests apps.bookings.test_services apps.bookings.test_maintenance apps.bookings.test_maintenance_api apps.bookings.test_booking_api --keepdb --noinput` - 131 passed on PostgreSQL.
- `git diff --check` - passed.
- `npm run test` (in `frontend/`) - 11 passed (`campusTime.test.js` 4, `MaintenanceWorkspace.test.jsx` 7).
- `npm run lint` (in `frontend/`) - passed.
- `npm run build` (in `frontend/`) - passed; 93 modules transformed.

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
- Booking completion is a reviewer-only manual action, permitted only for an
  approved booking at or after its `end_at`; no background job marks bookings
  completed.

Proposed but Not Approved:
- Exact API contract details not already present in the TDD.

---

# 8. KNOWN ISSUES AND TECHNICAL DEBT

| ID | Issue | Severity | Impact | Status |
|---|---|---|---|---|
| BUG-001 | Booking APIs are not implemented | Critical | Booking actions are not exposed over REST | Resolved in BE-005 |
| BUG-002 | Booking services must require campus timezone configuration before interpreting local times | High | Booking operations must be blocked until campus timezone is configured | Resolved in BE-003 services |
| BUG-003 | Notifications and analytics are unimplemented | Medium | Follow-on MVP features unavailable | Open |
| BUG-004 | Frontend booking approvals/amendments still render placeholders | Medium | Reviewer workflow and approved-booking changes unavailable in the UI; the requester workspace is implemented | Open |
| BUG-005 | Multi-label Django test discovery can collide on app test modules | Low | Prefer explicit app test labels | Open |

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
- No production analytics aggregation infrastructure is currently implemented.

---

# 9. OPEN ARCHITECTURAL QUESTIONS

| ID | Question | Impact | Owner | Status |
|---|---|---|---|---|
| DEC-001 | Which exact statuses block resource time? | Overlap policy and exclusion constraint | Architect | Resolved: approved only |
| DEC-002 | What status response applies to pending/suspended institutions? | API consistency and security | Architect | Resolved: 403 |
| DEC-003 | Can institution/campus booking policies loosen platform caps? | Booking validation policy | Architect | Resolved: no |

The BE-005 booking and availability API contract is implemented as specified
in the approved ticket.

---

# 10. CURRENT TASK

Ticket ID: Documentation reconciliation (post-`125a219`)
Title: Reconcile STATUS, ADR-001 and TDD with branch HEAD

Status:
Completed. The handoff documents now match the code for bookings migration
`0004`, the reviewer-only manual completion endpoint and `booking_completed`
event, the requester booking workspace, and the current frontend test files.
No application code or tests were changed during this reconciliation, and no
test suite was executed.

# 11. LAST COMPLETED TASK

Tickets:
BE-004 Maintenance API completion, UNISPACE-BE-005 Booking REST API, UNISPACE-BE-006 Maintenance Frontend, Architecture Audit, requester booking workspace (`230e0e4`), and manual booking completion with migration `0004` (`d54822b`).

Implementation Summary:
- Completed BE-004 gaps: added `MaintenanceFilter` (`campus_id`, `resource_id`, `status`, `start_from`, `end_to`), ordering/search on `/api/v1/maintenance/`, read-only creator/location metadata, `events` history on detail and action responses, and `campus_timezone_not_configured` error code.
- Verified and cleaned up BE-005: removed duplicate `validate_resource_id` on `BookingCreateSerializer` and expanded `test_booking_api.py` to 15 PostgreSQL tests covering unauthenticated/non-active-institution `403`, conflict `409` rollback on amendments, tenant/campus isolation, and availability. (`test_booking_api.py` now defines 20 cases.)
- Built BE-006 Maintenance Frontend: wired Bootstrap 5 + `@fontsource/inter` shell, added `campusTime.js`, `maintenanceErrors.js`, `MaintenanceForm.jsx`, `MaintenanceDetailPanel.jsx`, `MaintenanceWorkspace.jsx`, and Vitest + React Testing Library tests (`11 passed`).
- Audited multi-tenancy, lifecycle enforcement, PostgreSQL exclusion + shared Resource-row locking, timezone validation, and MVP infrastructure boundaries.
- Added the requester booking workspace (`frontend/src/bookings/BookingWorkspace.jsx`): active-resource catalog, availability check, submission, pending-request edit, reasoned cancellation, status filtering, pagination and campus-timezone-aware input/display, with `BookingWorkspace.test.jsx`.
- Added the reviewer-only manual booking completion service and `POST /bookings/{id}/complete/`, plus `bookings/0004_alter_bookingevent_event_type` for the `booking_completed` event type. Completion requires an `approved` booking at or after `end_at`, locks the shared Resource row, and enforces reviewer campus scope.
- Reconciled STATUS, ADR-001 and TDD with branch HEAD `125a219` (documentation only).

Tests Executed (last recorded run, 2026-12-05; predates the requester booking
workspace, the completion endpoint and migration `0004`, and was not re-run
during this reconciliation):
- Backend PostgreSQL suite: 131 passed (`accounts` 17, `institutions` 32, `resources` 13, `bookings` 69).
- Django system check & `makemigrations --check --dry-run`: passed.
- Frontend `npm run test`: 11 passed.
- Frontend `npm run lint`: passed.
- Frontend `npm run build`: passed (93 modules transformed).
- `git diff --check`: passed.

# 12. NEXT ACTION

Immediate Next Task:
Reviewer-side booking frontend: connect the `Booking approvals` navigation
entry in `App.jsx` to the existing tenant-scoped booking list plus the
`approve`, `reject`, `complete` and `events` endpoints, then implement the
approved-booking amendment workflow and render booking event history. After
that, Notifications (blocked on the D-16 email-provider decision) and
Analytics (blocked on the D-14 metric definitions).

---

# 13. HANDOFF NOTES

Important Context:
- PostgreSQL migrations and booking exclusion tests have now passed.
- SQLite migration/test runs remain useful for portable model behavior but
  do not prove the PostgreSQL exclusion constraint.

Recent Changes:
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
- Added the requester booking workspace, the manual completion action/endpoint
  and the `booking_completed` event type (migration `bookings/0004`).
- Reconciled STATUS, ADR-001 and TDD with branch HEAD `125a219` on 2026-12-06;
  this changed documentation only.

Potential Regressions:
- Keep tenant-mismatch and inactive-membership validation intact.
- Keep approved-only exclusion predicate and `[)` boundaries intact.
- Ensure future maintenance paths lock the Resource row.

Instructions to Next Agent:
- Use the persistence model and existing tenant authorization helpers.
- Do not add a shared occupancy table.
- Use PostgreSQL concurrency tests; application-level overlap checks alone
  are insufficient.
- Preserve existing resource and invitation behavior.
- Do not rebuild the requester booking workspace; it is implemented. The open
  frontend work is reviewer approvals, approved-booking amendments and the
  booking event timeline.
- Treat the 141-case backend inventory and 19-case frontend inventory as
  unexecuted until a suite has actually been run on HEAD.

---

END OF HANDOFF
