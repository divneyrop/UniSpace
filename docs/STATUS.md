# UniSpace - Engineering State Handoff

> Purpose: Persistent implementation context shared between
> ChatGPT (Principal Architect), VS Code (Builder), and Claude
> (Reviewer / Technical Mentor).

Last Updated: 2026-12-10
Updated By: Platform Console implementation
Current Branch at Audit: main
Implementation Baseline at Audit: 680bb94 (custom UniSpace favicon and image assets)
Overall Project Status: Core local one-off MVP implemented; staging and production release verification remain open

Platform administration update (2026-12-10): Added the JWT-protected Platform
Console institution directory and lifecycle actions, with audit events for
activation/suspension/reactivation. Platform Admin status is included in
`GET /users/me/`; no public signup path grants it. Django Admin remains at
`/admin/` with a separate session and `is_staff` gate. The structural
`provision_institution` command remains additive, creates institutions as
`pending`, and keeps campus/building codes optional. The frontend production
build and Django system check passed. No tests were run for the console change.
The earlier provisioning full-suite result is recorded under Current Task.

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
- Intended targets: Render, Vercel, Neon PostgreSQL.
- No production deployment is asserted; see `RELEASE_READINESS.md`.

Primary Objective:
Digitise institutional resource discovery, management,
availability, booking, approval and utilisation reporting.

Initial Deployment: One university.
Long-term Direction: Multiple institutions.

---

# 2. CURRENT DEVELOPMENT POSITION

Current Delivery Phase: MVP security baseline (SEC-001), followed by one-off discovery and release verification

Phase Objective:
The one-institution local v1 journey is implemented and verified. Remaining
work covers SEC-001 CI coverage and staging/release checks. Recurring bookings
are deferred; see `ROADMAP.md`.

Phase Status: Core one-off backend and frontend workflows, local institution
onboarding, and availability-aware discovery are implemented. SEC-001 has a
dedicated baseline and PostgreSQL CI workflow in progress. Full endpoint/method
matrix coverage and staging, production configuration, and end-to-end release
verification remain open.

Completed:
- Custom JWT user model and email-normalized authentication.
- Access and refresh JWT authentication with refresh-token rotation and logout blacklist.
- Institution membership, role, platform-admin and active-institution resolution.
- Institution, campus, building, membership-campus and invitation models and migrations.
- Operator institution provisioning command and structural onboarding JSON
  contract; no schema migration is required. New institutions remain pending
  until separately activated by an authorized operator.
- Platform Console for global institution status/contact/count review and
  audited lifecycle transitions, protected by `is_platform_admin`.
- Institution lifecycle filtering for active tenant context.
- Campus and campus-assignment management.
- Building management.
- Institution invitation preview, create, resend, revoke and acceptance workflows.
- Durable invitation email delivery status and safe resend: each attempt records
  status without storing invitation tokens or message bodies; resend rotates the
  token.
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
- Public, uncached `GET /health/` database readiness endpoint.
- Environment-driven CORS/CSRF configuration and strict production settings
  validation for secrets, hosts, PostgreSQL, HTTPS origins, email and secure
  cookies/HSTS.
- React login, session refresh, institution selection, role-aware Bootstrap 5
  navigation shell, and invitation UI.
- React resource discovery, resource management, invitation management and
  invitation acceptance UI.
- Availability-aware resource discovery API and campus-timezone filter UI;
  discovery excludes overlapping approved bookings and blocking maintenance,
  and booking lifecycle actions recheck conflicts transactionally.
- `docs/LOCAL_V1.md` documents local PostgreSQL, Django/Vite startup, first
  institution setup, invitation onboarding, and local versus deployment
  integrations.
- React maintenance workspace (`BE-006`) with campus-timezone-aware input and
  display, filtering, detail event history, explicit lifecycle actions, conflict
  handling (`maintenance_booking_conflict`, `campus_timezone_not_configured`),
  and Vitest + React Testing Library component tests.
- React requester booking workspace for Lecturers and Students (list, detail,
  availability lookup, create, edit pending, cancel with reason) against
  `/api/v1/bookings/`.
- Institution settings API and Institution Admin workspace (BE-007, FE-006).
- Membership detail, role changes, suspend/reactivate, and immutable audit
  events (BE-008); FE-007 membership workspace is implemented and committed.
- Reviewer booking, notification, analytics and password-reset workspaces
  (FE-002 through FE-005).
- Bootstrap 5 + custom CSS "allocation register" design system replacing the
  earlier `@fontsource/inter` styling: shared tokens, Archivo/Newsreader type,
  restyled login day sheet, workspace shell, ledger grids, status stamps and
  responsive layouts. Invitations and the expanded resource-management panel
  were re-checked at 390px with no horizontal overflow.

In Progress:
- SEC-001 endpoint/method authorization matrix and complete cross-tenant CI coverage.
- End-to-end and responsive/accessibility verification in staging.

Not Started:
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
- institutions: institution hierarchy and settings, tenant-scoped membership
  administration, append-only institutional audit events, campus assignments,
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
- AuditEvent: append-only membership and institution-settings history with
  actor, institution, object and controlled metadata.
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
- GET/PATCH /api/v1/institutions/{id}/: tenant-scoped institution settings;
  Institution Admin-only updates, with platform booking caps returned read-only.
- GET /api/v1/memberships/ and GET /api/v1/memberships/{id}/: active-tenant
  membership directory and detail; Institution Admin only.
- PATCH /api/v1/memberships/{id}/: role change only. POST `suspend/` and
  `reactivate/` actions enforce self/last-admin/transition guards.
- GET /api/v1/audit-events/: read-only, active-tenant audit history with action,
  object-type and object-id filters. No API write route is exposed.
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
- Booking review workspace (`BookingReviewWorkspace`) for Institution Admins
  and Campus Managers.
- Notification center, analytics workspace and password-reset request/confirm
  screens.
- Institution settings workspace (FE-006).
- Membership administration workspace (FE-007).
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
- Membership search/filter, details, campus assignments, confirmed role/status
  actions, and membership audit history.

Authentication State:
- Access and refresh tokens are held in frontend memory.
- Axios attaches bearer and X-Institution-ID headers.
- Axios refreshes access tokens on 401 and signs out after refresh failure.

API Integration:
- Central Axios client.
- Institution context is sent for tenant operations.
- API and validation errors are surfaced in existing panels.

Role-Based UI:
- Institution Admin navigation, catalog, invitations, maintenance, booking
  review, settings and membership controls.
- Campus Manager resource, invitation, maintenance and booking review controls.
- Lecturer and Student resource discovery and "My bookings" workspace
  (maintenance navigation and actions hidden).
- Bootstrap 5 shell with the custom design system split between `index.css`
  (tokens, type, variable bridge) and `App.css` (surfaces and responsive).

---

# 5. DATABASE AND MIGRATION STATE

Database: PostgreSQL (configured); SQLite is available for local fallback

Latest Migration Files in Repository:
- institutions `0008_auditevent`
- bookings `0004_alter_bookingevent_event_type`
- resources `0001_initial`
- accounts `0002_user_email_verified_at`
- notifications `0002_emaildelivery`

Migration State:
- All migrations applied by the PostgreSQL test database during the 235-test
  regression run. `makemigrations --check --dry-run` reports no model changes.
- Target deployment databases were not inspected in this audit. Apply all
  migrations through institutions `0008_auditevent` before serving this code.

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
- Release order: apply `python manage.py migrate`, then run
  `python manage.py createcachetable`, then start serving traffic. Run the cache
  table command once per environment.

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

Last Test Run: 2026-12-07

Backend:
- Full backend regression: 235 tests passed across all account, institution,
  resource, booking, notification, analytics, health and production-settings
  test modules using explicit labels and `--keepdb` against PostgreSQL.
- `python manage.py check` and `python manage.py makemigrations --check
  --dry-run` pass; no model changes are outstanding.
- Production `check --deploy` did not complete: the local environment does not
  set `DJANGO_DEBUG=false`. Production settings require real deployment values
  for the secret, database, hosts, HTTPS origins, frontend URL and email; rerun
  this check in the configured staging/release environment.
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
- Vitest + React Testing Library: 70 tests passed across 12 files, including
  booking review, notifications, analytics, password reset, institution
  settings and membership administration.
- `npm run lint` and `npm run build` pass (99 modules transformed).
- Component suites use mocked API responses. Staging/browser end-to-end tests
  and the responsive/accessibility review remain open.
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
- Explicit backend test module run with `--keepdb`: 235 passed.
- `python manage.py check`: passed.
- `python manage.py makemigrations --check --dry-run`: no changes detected.
- `npm test`: 70 passed across 12 files.
- `npm run lint`: passed.
- `npm run build`: passed; 99 modules transformed.
- `git diff --check`: passed.
- `python manage.py check --deploy --settings=config.settings.production`:
  environment-gated; stopped because `DJANGO_DEBUG=false` and production
  environment values are not configured locally.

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
| BUG-004 | Booking approval, institution settings and membership administration workflows | Medium | Admin and requester workflows incomplete | Booking review, institution settings and FE-007 membership UI implemented |
| BUG-005 | Multi-label Django test discovery can collide on app test modules | Low | Prefer explicit app test labels | Open |

### 8.1 V1 MVP backend gap register (audited 2026-12-07)

Audited against `MVP TDD.md`, the ADR and this handoff. Status distinguishes
implemented backend capability from remaining work. Ordered by frontend
dependency.

Drafted implementation tickets (all under `docs/tickets/`):
`BE-007-institution-settings-api.md` (GAP-001),
`BE-008-membership-administration-and-audit-events.md` (GAP-002, GAP-008),
`BE-009-in-app-notifications.md` (GAP-003),
`BE-010-email-delivery-pipeline.md` (GAP-004),
`BE-011-analytics-and-reporting.md` (GAP-005),
`BE-012-password-reset-and-auth-throttling.md` (GAP-006, GAP-007),
`BE-013-availability-aware-discovery.md` (GAP-009) and
`BE-014-deployment-hardening.md` (GAP-010, GAP-011).

| ID | Capability and current state | Reference | Severity | Status / frontend dependency |
|---|---|---|---|---|
| GAP-001 | Tenant-scoped institution settings API and Institution Admin settings screen are implemented. | TDD 5.4, 12.2 | High | Complete - BE-007 + FE-006 |
| GAP-002 | Tenant-scoped membership detail, role change, suspend/reactivate APIs and FE-007 workspace are implemented. | TDD 6.3, 12.2, 15.4 | High | Complete - BE-008 + FE-007 |
| GAP-003 | In-app notifications, booking email delivery and notification workspace are implemented. | TDD 10, 12.2 | High | Implemented - BE-009/010 + FE-003; staging SMTP/monitoring remains |
| GAP-004 | SMTP configuration and notification retry are implemented; invitation attempts are persisted and surfaced, with token-rotating resend. | TDD 10.4, 17.2 | High (deployment) | Implemented - BE-010 + Phase 1 |
| GAP-005 | Four read-only analytics endpoints and FE-004 workspace are implemented; utilisation percentage is deferred until opening-hour calendars exist (D-14). | TDD 11, 12.2, D-14 | Medium | Implemented - BE-011 + FE-004; staging validation remains |
| GAP-006 | Non-enumerating password reset with single-use time-limited tokens and FE-005 screens are implemented. | TDD 6.4, D-17 | High (release) | Implemented - BE-012 + FE-005; release security validation remains |
| GAP-007 | Scoped login/reset throttling backed by the shared database cache is implemented; cache provisioning remains a deployment step. | TDD 15.1 | Medium | Implemented - BE-012 |
| GAP-008 | Immutable membership and institution-settings audit events are implemented; resource audit events remain future work. | TDD 7.2, 12.2, 15.4 | Medium | Implemented for MVP - BE-008; resource audit deferred |
| GAP-009 | Resource discovery accepts timezone-aware `available_from` and `available_to` intervals and excludes overlapping approved bookings and blocking maintenance; the frontend converts campus-local inputs. | TDD 8.2 | Low | Implemented locally - BE-013; staging verification remains |
| GAP-010 | Public database health endpoint is implemented at `GET /health/`. | TDD 17.3 | Low | Implemented - BE-014 |
| GAP-011 | Production configuration now validates required secrets, hosts, PostgreSQL, HTTPS origins, mail backend and security settings; deploy verification remains a release gate. | TDD 15.1, 17.2 | Medium (deployment) | Implemented - BE-014 |

Technical Debt:
- Add a repeatable PostgreSQL verification service/configuration for CI.
- Separate test discovery configuration or test package structure if app
  test modules are to be run without explicit labels.
- `AuditEventDetailReadOnlyView` is mapped to a URL but currently has no GET
  handler; list-based audit history works and is what the frontend uses. Either
  implement and verify detail retrieval or remove the unsupported route.
- The API reference is maintained Markdown; no generated OpenAPI schema or
  interactive API explorer is configured.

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
| DEC-005 | Which email provider and delivery strategy applies for v1 (TDD D-16)? | Notification delivery, GAP-004 | Architect | Resolved: provider-agnostic SMTP; post-commit delivery with recorded status and command-driven retry; invitation resend rotates its token |

The BE-005 booking and availability API contract is implemented as specified
in the approved ticket.

---

# 10. CURRENT TASK

Ticket ID: Platform administration
Title: Platform Console for institution oversight and lifecycle management

Status:
Implemented the institution directory and audited lifecycle API for platform
admins, plus a dedicated frontend console with search, status filters, metrics,
and confirmation/reason steps. New platform admins land in the console; accounts
with institutional memberships can switch back to their institution workspace.
The Django Admin link opens `/admin/` separately and does not share the frontend
JWT session. Frontend production build and `manage.py check` passed. No test suite
was run for this change. In the preceding provisioning change, the focused
provisioning tests passed (14); the 253-test backend run had 251 passing and two
booking API status-code assertion failures. Structural provisioning is
documented separately, and demo scenario seeding remains planned.

# 11. PRIOR IMPLEMENTATION AND VERIFICATION RECORD (HISTORICAL)

Tickets:
Current-state audit and documentation reconciliation.

Implementation Summary:
- Replaced the interim `@fontsource/inter` styling with a custom CSS design system on Bootstrap 5: token and type layer in `index.css`, surface styling in `App.css`, and Archivo/Newsreader variable fonts.
- Rebuilt the login screen as a split day-sheet timetable and sign-in sheet; removed the `card`/`card-body` padding override and negative label margin in favour of `.login-field` spacing.
- Restyled workspace chrome, ledger grids, status stamps and the resource, invitation, maintenance and booking surfaces; fixed invitation-row flex, stretched management cards and the odd-count resource grid cell.
- Verified invitations and the expanded resource-management panel at 390px (no horizontal overflow), fixed the mobile login inset and topbar action alignment, and corrected invitation/management capitalisation.
- Added the requester booking workspace and its Vitest suite; audited the backend against the TDD and ADR and recorded the v1 MVP gap register in section 8.1.
- Added production startup validation, secure production settings and a generic public database health check (BE-014).
- Added durable invitation delivery records, failure visibility in the API/admin/frontend and token-rotating safe resend.
- Reconciled STATUS, TDD, ADR and ticket states with current implementation and verification results.

Tests recorded at that earlier implementation checkpoint (not rerun during the
2026-12-10 documentation audit):
- Backend regression suite: 238 passed against PostgreSQL; focused resource
  suite: 18 passed, including availability query-count coverage.
- Frontend `npm test`: 72 passed across 13 files.
- Frontend `npm run lint` and `npm run build`: passed (99 modules transformed).
- `python manage.py check`, `makemigrations --check --dry-run`, and
  `git diff --check`: passed.
- Local frontend and API both returned HTTP 200; `/health/` reported the
  database ready.
- Production `check --deploy` is environment-gated and was not completed because local production environment values, including explicit `DJANGO_DEBUG=false`, are not configured.

# 12. NEXT ACTION

Immediate Next Task:
1. Complete SEC-001's resolved-route/method matrix and targeted authorization
   coverage; review endpoint implementation discrepancies noted in
   `API_REFERENCE.md`.
2. Design the separate local/demo scenario seeder described in
   `SEEDING_PLAN.md`; structural institution provisioning is implemented.
3. Run staging end-to-end workflows, accessibility/responsive review, and
   production configuration checks before making any launch-readiness claim.
   Recurring series and occurrence behavior remain deferred in `ROADMAP.md`.

---

# 13. HANDOFF NOTES

Important Context:
- PostgreSQL migrations and booking exclusion tests have now passed.
- SQLite migration/test runs remain useful for portable model behavior but
  do not prove the PostgreSQL exclusion constraint.

Recent Changes:
- Local v1 milestone: availability-aware discovery, campus-timezone filters,
  PostgreSQL local setup and first-institution onboarding guide; full backend
  and frontend checks pass. SEC-001 CI and staging/release verification remain.
- Implemented BE-008 membership detail, role changes, suspend/reactivate and
  tenant-scoped immutable audit events for membership and institution settings;
  added migration 0008 and 17 focused API tests.
- MVP Phase 1 changes: BE-014 production hardening and public health endpoint;
  persistent invitation email delivery status and safe resend; reconciled
  implementation documents and release sequence.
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
