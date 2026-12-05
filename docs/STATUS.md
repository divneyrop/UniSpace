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
- Tenant-scoped, role-scoped and campus-scoped resource discovery and management APIs.
- React login, session refresh, institution selection, role-aware navigation and invitation UI.
- React resource discovery and resource-management UI.

In Progress:
- Phase 3 booking workflow implementation, beginning with model persistence
  and PostgreSQL integrity foundation.

Not Started:
- Booking creation, editing, approval, rejection, cancellation and amendment workflows.
- Maintenance scheduling.
- Notifications and notification delivery.
- Analytics and utilisation reporting.
- QR, M-Pesa, AI, real-time updates and exam scheduling.

Blocked:
- None for the handoff itself.
- PostgreSQL-specific booking verification is blocked until a PostgreSQL role
  with test-database creation permission is available.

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
- bookings: booking persistence and PostgreSQL overlap constraints; no
  serializers or APIs yet.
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
- Booking APIs, transaction services, resource-row locking and maintenance
  scheduling are not implemented.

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
- bookings 0001_initial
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
- PostgreSQL: 72 account, institution, resource and booking tests passed.
- SQLite: 67 tests passed and the five PostgreSQL-only exclusion tests were
  skipped (72 tests total).
- Booking exclusion behavior and migration were verified on PostgreSQL.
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
- Concurrent approval/maintenance workflows: Not applicable yet; workflow
  services are not implemented.

Test Commands:
- `python manage.py test apps.accounts.tests apps.institutions.tests apps.resources.tests apps.bookings.tests` - 72 passed on PostgreSQL.
- Same command with `DATABASE_URL=sqlite:///:memory:` - 67 passed,
  5 PostgreSQL-only tests skipped (72 tests total).
- `python manage.py migrate institutions --noinput` - campus timezone
  migration applied on PostgreSQL; existing campus count stayed at 1 and
  its timezone remained null.
- `python manage.py makemigrations --check --dry-run` - no changes detected.
- `python manage.py check` - no issues.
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
| BUG-001 | Booking API/workflow services and resource-row locking are not implemented | Critical | Booking actions and future maintenance coordination unavailable | Open |
| BUG-002 | Booking workflows must require campus timezone configuration before interpreting local times | High | Unconfigured campuses cannot safely accept local booking times | Open |
| BUG-003 | Maintenance, notifications and analytics are unimplemented | Medium | Follow-on MVP features unavailable | Open |
| BUG-004 | Frontend booking navigation leads to placeholders | Medium | User workflow incomplete | Open |
| BUG-005 | Multi-label Django test discovery can collide on app test modules | Low | Prefer explicit app test labels | Open |

Technical Debt:
- Add a repeatable PostgreSQL verification service/configuration for CI.
- Separate test discovery configuration or test package structure if app
  test modules are to be run without explicit labels.

Security Concerns:
- Booking endpoints must reuse tenant membership and campus-scoping helpers.
- Approval and maintenance services must lock the same Resource row.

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

Ticket ID: UNISPACE-BE-001
Title: Booking persistence and database integrity

Objective:
Implement the foundational Booking model, validation, migration and
PostgreSQL overlap protection without booking APIs/workflows.

Scope:
- Booking model relationships and basic validation.
- Platform and tighter tenant-level booking limits.
- `btree_gist` extension and approved-only exclusion constraint.
- Focused model and PostgreSQL tests.
- Engineering status and architecture documentation updates.

Out of Scope:
- Booking API and lifecycle services.
- Maintenance scheduling and resource-row locking implementation.
- Frontend booking work.

Acceptance Criteria:
- Booking model/migrations exist and enforce approved overlap protection.
- Cross-institution requester/resource relationships are rejected by
  model validation.
- PostgreSQL-specific behavior passes PostgreSQL tests.
- Tests and STATUS accurately distinguish verified work from follow-ups.

Affected Areas:
- Root STATUS.md.

Dependencies:
- Repository snapshot and current toolchain.

Assigned Agent:
VS Code (Copilot SDK)

---

# 11. LAST COMPLETED TASK

Ticket:
UNISPACE-BE-002 - Campus timezone foundation

Implementation Summary:
Added validated Campus IANA timezone storage, API exposure and
Institution-Admin-only updates. Campus creation may leave the timezone
unset, but no default is inferred and local-time operations require
deliberate configuration. The nullable migration preserves existing
records without a guessed default. Added UTC-to-campus conversion utility
and DST/API regression tests. No booking API or lifecycle workflow was
added.

Files Modified:
- `backend/apps/institutions/models.py`
- `backend/apps/institutions/timezones.py`
- `backend/apps/institutions/migrations/0006_campus_timezone.py`
- `backend/apps/institutions/serializers.py`
- `backend/apps/institutions/tests.py`
- `backend/requirements.txt`
- `docs/MVP TDD.md`
- `docs/ADR-001-UniSpace-Architecture-and-Implementation-Baseline.md`
- `docs/STATUS.md`

Tests Executed:
- PostgreSQL account/institution/resource/booking suites: 72 passed.
- SQLite account/institution/resource/booking suites: 67 passed,
  5 PostgreSQL-only tests skipped (72 total).
- Campus timezone migration applied successfully on PostgreSQL and
  existing campus data remained intact and unset.
- Django system check passed; no missing migrations.

Review Status:
Ready for review

Outstanding Issues:
- Booking APIs, transactional lifecycle services, maintenance scheduling,
  and resource-row locking remain out of scope and unimplemented.
- Existing campuses require deliberate timezone assignment by an
  Institution Admin before local-time booking workflows can be enabled.

---

# 12. NEXT ACTION

Immediate Next Task:
Implement tenant-scoped booking API and transactional domain services.

Reason:
The persistence foundation exists; API operations must build on it without
bypassing validation, membership scope, database exclusion or resource-row
locking requirements.

Prerequisites:
- Require a configured campus timezone before interpreting booking
  request times.
- Define stable API request, response and error contracts.
- Use `transaction.atomic()` and lock the same Resource row with
  `select_for_update()` in booking and maintenance workflows.

Definition of Done:
- Tenant and campus authorization are enforced through existing helpers.
- Booking creation/edit/review/cancel/amendment behavior follows the TDD.
- Database conflicts return stable `409 booking_conflict` responses.
- Booking and maintenance paths coordinate on Resource-row locks.
- PostgreSQL concurrency tests cover approval and maintenance races.
- Relevant tests pass.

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
