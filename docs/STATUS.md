# UniSpace - Engineering State Handoff

> Purpose: Persistent implementation context shared between
> ChatGPT (Principal Architect), VS Code (Builder), and Claude
> (Reviewer / Technical Mentor).

Last Updated: 2026-12-05 08:20 UTC
Updated By: VS Code (Copilot SDK)
Current Branch: main
Latest Commit: cd2ac23c83ed4c3f2c7cc2ec7835ea543c9c12e0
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
- Tenant-scoped, role-scoped and campus-scoped resource discovery and management APIs.
- React login, session refresh, institution selection, role-aware navigation and invitation UI.
- React resource discovery and resource-management UI.

In Progress:
- Repository handoff and implementation-state documentation.
- Phase 3 booking workflow implementation.

Not Started:
- Database-enforced booking overlap prevention.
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
- bookings: Django app shell only; no implemented models, migrations, serializers or APIs.
- notifications: Django app shell only; no implemented models or APIs.
- analytics: Django app shell only; no implemented models or APIs.

Implemented Models:
- User: custom UUID-based authentication user with platform-admin flag.
- Institution: tenant lifecycle and institutional metadata.
- InstitutionMembership: institution role and active/invited/suspended membership.
- Campus: institution-owned campus with lifecycle.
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
- Active institutions only are resolved by the current helper.

Authorization:
- Institution Admin, Campus Manager, Lecturer and Student role constants.
- Campus Manager resource and invitation scope is limited to assigned campuses.
- Institution Admin manages catalog and campus assignments.
- Platform admin is represented by a user flag but no tenant endpoint bypass is implemented.

Booking Conflict Enforcement:
- Not implemented.
- No booking model, API, transaction or PostgreSQL exclusion constraint exists.

Database Extensions and Constraints:
- Institutions, resources and invitations use UUIDs, unique constraints and indexes.
- No btree_gist extension or PostgreSQL booking exclusion constraint is present.
- makemigrations --check --dry-run reports no missing migrations.
- Production settings require a >=50-character Django secret, explicit
  host and HTTPS CSRF-origin lists, PostgreSQL, and an accepted SSL mode.
- Production settings enable HTTPS redirect, secure cookies, one-year HSTS,
  nosniff, DENY framing, and console logging.
- Production CORS still uses the base setting; configure
  CORS_ALLOWED_ORIGINS to the exact frontend origin during deployment.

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
- institutions 0004_alter_institutioninvitation_invited_by_membership
- resources 0001_initial
- accounts 0002_user_email_verified_at

Pending Migrations:
- None detected by makemigrations --check --dry-run

Important Constraints:
- InstitutionMembership unique (user, institution).
- MembershipCampus unique (membership, campus).
- Campus unique nonblank code within institution.
- Building unique nonblank code within campus.
- Pending invitation unique case-insensitive email within institution.
- ResourceFeature unique case-insensitive name within institution.
- ResourceType unique case-insensitive name for global and institutional types.
- ResourceFeatureLink unique (resource, feature).

Extensions:
- No btree_gist extension migration.

Known Schema Issues:
- Booking app has no migration.
- Analytics and notifications apps have no migrations.
- Current lifecycle helper behavior for pending/suspended tenants is not
  consistent with the required 403 invariant.

Data Migration Risks:
- Booking implementation will require PostgreSQL range types, extension
  setup and exclusion constraints.
- Existing bookings were not present, so initial booking migration is
  schema-only but must still be PostgreSQL-verified before deployment.

---

# 6. TESTING STATE

Last Test Run: 2026-12-05

Backend:
- Unit tests: Pass (SQLite isolated test database)
- API tests: Pass (accounts, institutions and resources)
- Authentication tests: Pass (16 accounts tests)
- Tenant isolation tests: Pass (27 institutions tests)
- Booking integrity tests: Not Run

Frontend:
- Component tests: Not Run
- Integration tests: Not Run
- Build: Pass
- Lint: Pass

PostgreSQL Verification:
- btree_gist: Not Verified
- Exclusion constraints: Not Verified
- Concurrent booking tests: Not Verified

Test Commands:
- `python manage.py test apps.accounts.tests` - blocked by configured PostgreSQL role's lack of CREATE DATABASE permission.
- Explicit SQLite runner for `apps.accounts.tests` - 16 tests passed.
- Explicit SQLite runner for `apps.institutions.tests` - 27 tests passed.
- Explicit SQLite runner for `apps.resources.tests` - 13 tests passed.
- `python manage.py makemigrations --check --dry-run` - no changes detected.
- `npm run build` - passed; 83 modules transformed.
- `npm run lint` - passed.

Known Failures:
- The configured PostgreSQL test connection cannot create a test database,
  so PostgreSQL verification could not run.
- The initial unlabelled Django test command discovered zero tests.
- Multi-label test discovery can collide on `tests` modules; app-level
  test labels were used for the successful isolated runs.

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
- Pending booking requests do not reserve resource availability.
- Approved bookings reserve availability.
- v1 maximum booking duration: 4 hours.
- v1 maximum advance window: 60 days.
- Approved booking amendments preserve the original approved booking slot
  until amendment approval.

Proposed but Not Approved:
- Institution lifecycle response mismatch: 403 is required by the
  architectural invariant and 404 is currently implemented by the resolver.
- Exact API contract details not already present in the TDD.

---

# 8. KNOWN ISSUES AND TECHNICAL DEBT

| ID | Issue | Severity | Impact | Status |
|---|---|---|---|---|
| BUG-001 | Pending and suspended institutions may return 404 instead of invariant-required 403 | High | Security/lifecycle contract inconsistency | Open |
| BUG-002 | Booking app is empty | Critical | Core booking MVP unavailable | Open |
| BUG-003 | No PostgreSQL test role with CREATE DATABASE permission | High | PostgreSQL constraint and concurrency verification blocked | Open |
| BUG-004 | Unimplemented notification and analytics apps | Medium | MVP features unavailable | Open |
| BUG-005 | Frontend booking navigation leads to placeholders | Medium | User workflow incomplete | Open |
| BUG-006 | Multi-label Django test discovery collides on app test module names | Low | Full-suite command is unreliable | Open |

Technical Debt:
- Add repeatable PostgreSQL verification tooling for local and CI environments.
- Separate test discovery configuration or test package structure if app
  test modules are to be run together.

Security Concerns:
- Tenant lifecycle mismatch must be fixed consistently across tenant endpoints.
- PostgreSQL database enforcement remains the highest-priority missing
  booking integrity control.

Performance Concerns:
- No booking indexes, range indexes or overlap constraints exist yet.
- No production analytics aggregation infrastructure is currently implemented.

---

# 9. OPEN ARCHITECTURAL QUESTIONS

| ID | Question | Impact | Owner | Status |
|---|---|---|---|---|
| DEC-001 | Which exact booking statuses participate in conflict prevention beyond pending/approved semantics? | Overlap policy and exclusion constraint | Architect | Pending |
| DEC-002 | Should lifecycle 403 handling use one shared exception across all tenant endpoints? | API consistency and security | Architect | Pending |
| DEC-003 | Are institution defaults and campus overrides for booking duration and advance window approved for implementation? | Booking validation policy | Architect | Pending |

Do not independently resolve pending architectural questions.

---

# 10. CURRENT TASK

Ticket ID: HANDOFF-001
Title: Engineering state review and STATUS handoff

Objective:
Record the repository's verified implementation state without overstating
untested or unimplemented functionality.

Scope:
- Review backend, frontend, migrations and tests.
- Execute available verification commands.
- Create the root STATUS.md handoff.

Out of Scope:
- Booking implementation.
- Notification or analytics implementation.
- PostgreSQL service provisioning.
- Architectural policy changes.

Acceptance Criteria:
- STATUS.md exists at the repository root.
- Existing implementation is accurately described.
- Test outcomes distinguish passed, failed, not run and blocked.
- Booking and PostgreSQL gaps are explicit.

Affected Areas:
- Root STATUS.md.

Dependencies:
- Repository snapshot and current toolchain.

Assigned Agent:
VS Code (Copilot SDK)

---

# 11. LAST COMPLETED TASK

Ticket:
HANDOFF-001 - Engineering state review and STATUS handoff

Implementation Summary:
Created the repository-wide handoff after reviewing models, migrations,
API endpoints, frontend integration, tests and git state.

Files Modified:
- STATUS.md

Tests Executed:
- Accounts: 16/16 passed under isolated SQLite test configuration.
- Institutions: 27/27 passed under isolated SQLite test configuration.
- Resources: 13/13 passed under isolated SQLite test configuration.
- Frontend build passed.
- Frontend lint passed.
- Migration consistency check passed.
- PostgreSQL booking verification not run.

Review Status:
Pending

Outstanding Issues:
- PostgreSQL test permissions.
- Pending/suspended tenant 403 mismatch.
- Booking, notification and analytics implementation.

---

# 12. NEXT ACTION

Immediate Next Task:
Implement the approved booking domain and PostgreSQL conflict-constraint ticket.

Reason:
Booking integrity is the highest-priority remaining MVP invariant and the
booking app is currently empty.

Prerequisites:
- Resolve or confirm the exact booking status conflict policy.
- Obtain PostgreSQL test credentials with CREATE DATABASE permission.
- Confirm institution lifecycle 403 behavior.

Definition of Done:
- Booking models and migration exist.
- btree_gist and tstzrange exclusion constraints are installed and tested.
- Create and approval workflows use transaction.atomic().
- Tenant and campus authorization are enforced.
- Concurrent PostgreSQL overlap attempts are verified.
- Relevant tests pass.

---

# 13. HANDOFF NOTES

Important Context:
- The repository worktree was clean before creating STATUS.md.
- The latest commit only changes the MVP TDD; it does not implement
  the booking model despite the commit title.
- PostgreSQL is configured in the environment, but test database creation
  is denied to the configured role.
- SQLite test runs verify Django application behavior but not PostgreSQL
  ranges or exclusion constraints.

Recent Changes:
- Added root STATUS.md.
- No source code or migration changes were made during this handoff.

Potential Regressions:
- Institution lifecycle handling.
- Cross-tenant resource, building and invitation access.
- Campus Manager assigned-campus filtering.
- JWT refresh and logout behavior.

Instructions to Next Agent:
- Verify PostgreSQL behavior, not only SQLite behavior.
- Fix the pending/suspended institution 403 contract before adding
  additional tenant endpoints.
- Do not mark the booking feature complete based on serializer or Python
  overlap checks alone.
- Preserve the existing resource and invitation implementation while
  adding booking workflows.

---

END OF HANDOFF
