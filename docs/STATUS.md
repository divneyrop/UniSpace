# UniSpace - Engineering State Handoff

> Purpose: Persistent implementation context shared between
> ChatGPT (Principal Architect), VS Code (Builder), and Claude
> (Reviewer / Technical Mentor).

Last Updated: 2026-12-05 08:39 UTC
Updated By: VS Code (Copilot SDK)
Current Branch: dev
Latest Commit: 387bad6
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
  lifecycle/API, including immutable events and shared Resource-row locking.
- Tenant-scoped, role-scoped and campus-scoped resource discovery and management APIs.
- React login, session refresh, institution selection, role-aware navigation and invitation UI.
- React resource discovery and resource-management UI.

In Progress:
- Booking REST API contract and implementation; domain services and
  maintenance scheduling are implemented.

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

Implementation note: the current active-membership resolver rejects
pending and suspended tenant contexts with Not Found / 404 in several
tenant API paths. This should be reconciled to the invariant's required
403 response before it is considered complete.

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
  transactional booking lifecycle services, maintenance scheduling
  services/API, immutable booking and maintenance events, and shared
  availability locking; booking REST APIs remain unimplemented.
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
- Tenant-scoped maintenance list/create/detail endpoints and explicit
  reschedule, start, complete, and cancel actions. Generic PATCH/DELETE
  are not exposed.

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
- Invitation management and invitation acceptance.

Implemented Components:
- AuthProvider and Axios JWT/session context.
- Institution selector.
- Role-aware workspace navigation.
- Resource filtering and pagination.
- Campus/building/resource creation and lifecycle controls.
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
- Institution Admin navigation and management controls.
- Campus Manager resource, invitation and approval placeholders.
- Lecturer and Student browse-resource and booking placeholders.

---

# 5. DATABASE AND MIGRATION STATE

Database: PostgreSQL (configured); SQLite is available for local fallback

Latest Applied Migration:
- institutions 0006_campus_timezone
- bookings 0003_maintenanceevent_and_more
- resources 0001_initial
- accounts 0002_user_email_verified_at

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

Last Test Run: 2026-12-05

Backend:
- PostgreSQL: 114 tests passed across accounts (17), institutions (32),
  resources (13), booking persistence (10), booking services (20),
  maintenance domain (16), and maintenance API (6).
- SQLite: 67 tests passed and the five PostgreSQL-only exclusion tests were
  skipped (72 tests total).
- Booking exclusion behavior and migration were verified on PostgreSQL.
- The PostgreSQL booking-approval versus maintenance-scheduling race passed
  using independent worker connections and a synchronization barrier.
- Campus-local UTC conversion, spring/fall DST transitions, API
  validation and timezone-change permissions passed.

Frontend:
- Component tests: Not Run
- Integration tests: Not Run
- Build: Pass
- Lint: Pass

PostgreSQL Verification:
- `btree_gist`: Installed by migration and verified present.
- Exclusion constraint: Migration applied and PostgreSQL test cases passed
  for overlap rejection, adjacency, pending/cancelled rows and distinct
  resources.
- Booking approval and maintenance scheduling use the same locked Resource
  row; the concurrent race test verified they cannot both reserve overlapping
  blocking intervals.

Test Commands:
- `python manage.py test apps.accounts.tests apps.institutions.tests apps.resources.tests apps.bookings.tests` - 72 passed on PostgreSQL.
- Same command with `DATABASE_URL=sqlite:///:memory:` - 67 passed,
  5 PostgreSQL-only tests skipped (72 tests total).
- `python manage.py migrate institutions --noinput` - campus timezone
  migration applied on PostgreSQL; existing campus count stayed at 1 and
  its timezone remained null.
- `python manage.py test apps.accounts.tests --keepdb --noinput` - 17 passed.
- `python manage.py test apps.institutions.tests --keepdb --noinput` - 32 passed.
- `python manage.py test apps.resources.tests --keepdb --noinput` - 13 passed.
- `python manage.py test apps.bookings.tests --keepdb --noinput` - 10 passed.
- `python manage.py test apps.bookings.test_services --keepdb --noinput` - 20 passed.
- `python manage.py test apps.bookings.test_maintenance --keepdb --noinput` - 16 passed, including the booking-versus-maintenance concurrency test.
- `python manage.py test apps.bookings.test_maintenance_api --keepdb --noinput` - 6 passed.
- `python manage.py migrate bookings --noinput` - maintenance migration applied.
- `python manage.py showmigrations bookings` - migrations 0001, 0002, and 0003 applied.
- `python manage.py makemigrations --check --dry-run` - no changes detected.
- `python manage.py check` - no issues.
- `git diff --check` - passed.
- `npm run build` - passed; 83 modules transformed.
- `npm run lint` - passed.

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
| BUG-001 | Booking APIs are not implemented | Critical | Booking actions are not exposed over REST | Open |
| BUG-002 | Booking services must require campus timezone configuration before interpreting local times | High | Booking operations must be blocked until campus timezone is configured | Resolved in BE-003 services |
| BUG-003 | Notifications and analytics are unimplemented | Medium | Follow-on MVP features unavailable | Open |
| BUG-004 | Frontend booking navigation leads to placeholders | Medium | User workflow incomplete | Open |
| BUG-005 | Multi-label Django test discovery can collide on app test modules | Low | Prefer explicit app test labels | Open |

Technical Debt:
- Add a repeatable PostgreSQL verification service/configuration for CI.
- Separate test discovery configuration or test package structure if app
  test modules are to be run without explicit labels.

Security Concerns:
- Future booking endpoints must reuse tenant membership and campus-scoping
  helpers. Booking and maintenance services share Resource-row locking.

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

Exact booking API contracts remain a follow-up design task; they do not
block the persistence ticket.

---

# 10. CURRENT TASK

Ticket ID: UNISPACE-BE-004
Title: Maintenance scheduling and shared availability integrity

Status:
Complete. Focused maintenance, API, PostgreSQL concurrency, broader
regressions, system checks, migration checks, and development-database
migration have been verified.

Objective:
Implement tenant-scoped maintenance scheduling and lifecycle operations
that coordinate with booking approval through the shared availability and
Resource-row locking contract.

Scope:
- Create/reschedule maintenance and explicitly start, complete, or cancel.
- Enforce the four approved statuses and permitted state transitions.
- Enforce Institution Admin and assigned Campus Manager authorization,
  including no platform-superuser tenant bypass.
- Validate campus-local offset-aware times and normalize accepted values
  to UTC.
- Check approved bookings and blocking maintenance while holding the same
  Resource row lock as booking approval.
- Record immutable `MaintenanceEvent` history and expose explicit API
  actions without generic update/delete.

Out of Scope:
- Maintenance frontend, notifications, analytics, recurring maintenance,
  and separate maintenance approval workflows.

Acceptance Criteria:
- Only `scheduled`, `in_progress`, `completed`, and `cancelled` statuses
  are supported, with only approved transitions.
- Tenant authorization, timezone contract, conflict handling and immutable
  history are enforced.
- Booking approval and maintenance scheduling lock the same Resource row.
- PostgreSQL concurrency proves the competing operations cannot both
  create overlapping blocking intervals.
- API exposes explicit lifecycle actions without unrestricted updates.

Affected Areas:
- `backend/apps/bookings/`
- `backend/config/urls.py`
- `docs/MVP TDD.md`
- `docs/ADR-001-UniSpace-Architecture-and-Implementation-Baseline.md`
- `docs/STATUS.md`

Dependencies:
- Repository snapshot and current toolchain.

Assigned Agent:
VS Code (Copilot SDK)

---

# 11. LAST COMPLETED TASK

Ticket:
UNISPACE-BE-004 - Maintenance scheduling and shared availability integrity

Implementation Summary:
Implemented tenant-scoped maintenance scheduling and lifecycle services
for creation, rescheduling, starting, completion and cancellation. The
four approved statuses and permitted transitions are enforced, campus-local
offset-aware timestamps are validated and normalized to UTC, and immutable
maintenance events record lifecycle changes.

Maintenance writes and booking approvals lock the same Resource row,
recheck approved bookings and blocking maintenance, and reject conflicts
without changing approved bookings. Explicit maintenance list/create/detail
and lifecycle-action API routes are available without generic update/delete.

Files Created:
- `backend/apps/bookings/maintenance_services.py`
- `backend/apps/bookings/serializers.py`
- `backend/apps/bookings/urls.py`
- `backend/apps/bookings/migrations/0003_maintenanceevent_and_more.py`
- `backend/apps/bookings/test_maintenance.py`
- `backend/apps/bookings/test_maintenance_api.py`

Files Modified:
- `backend/apps/bookings/availability.py`
- `backend/apps/bookings/exceptions.py`
- `backend/apps/bookings/models.py`
- `backend/apps/bookings/services.py`
- `backend/apps/bookings/test_services.py`
- `backend/apps/bookings/views.py`
- `backend/apps/institutions/timezones.py`
- `backend/config/urls.py`
- `docs/MVP TDD.md`
- `docs/ADR-001-UniSpace-Architecture-and-Implementation-Baseline.md`
- `docs/STATUS.md`

Tests Executed:
- PostgreSQL regression modules: 114 tests passed across accounts (17),
  institutions (32), resources (13), booking persistence (10), booking
  services (20), maintenance domain (16), and maintenance API (6).
- The maintenance-domain module includes the real booking-approval versus
  maintenance-scheduling race, using separate worker connections and a
  synchronization barrier.
- Django system check passed.
- `makemigrations --check --dry-run`: no changes detected.
- `bookings.0003_maintenanceevent_and_more` applied successfully to the
  configured PostgreSQL database; all three booking migrations are applied.
- `git diff --check` passed.

Review Status:
Implemented and verified; ready for review.

Outstanding Issues:
- Booking REST APIs, notifications, and frontend maintenance UI remain
  follow-up work.
- Existing campuses require deliberate timezone assignment by an
  Institution Admin before local-time booking workflows can be enabled.

---

# 12. NEXT ACTION

Immediate Next Task:
After review, agree on the booking API contract and implement booking REST
endpoints on top of the existing domain services.

Reason:
Booking lifecycle services and maintenance lifecycle/API are implemented;
booking REST endpoints remain the next backend integration step.

Prerequisites:
- Preserve tenant membership checks and domain-service validation at the API
  boundary; do not duplicate booking workflow logic in views.
- Reuse existing availability and Resource-row locking services.

Definition of Done:
- Booking endpoints expose the approved lifecycle without allowing clients
  to set protected reviewer or lifecycle fields.
- Tenant and campus authorization is enforced consistently.
- API tests cover permissions, validation, stable errors and lifecycle
  transitions.
- PostgreSQL regression tests and system checks pass.
- STATUS records actual verification results.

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
- Updated TDD, ADR and STATUS to match confirmed policies.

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

---

END OF HANDOFF
