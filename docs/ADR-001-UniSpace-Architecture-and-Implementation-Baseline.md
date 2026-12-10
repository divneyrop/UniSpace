# ADR-001: UniSpace Architecture and Implementation Baseline

- Status: Accepted
- Date: 2026-12-05
- Scope: MVP architecture and implemented baseline

## Context

UniSpace is a multi-tenant campus resource and booking SaaS platform.
It supports universities, colleges, TVET institutions, training centres,
and similar educational organisations. The MVP must secure tenant data,
support institution and campus management, manage resources and bookings,
and remain simple enough for a modular Django monolith.

## Decision

### 1. Modular monolith

UniSpace will use:

- Django and Django REST Framework for the backend.
- React and Vite for the frontend.
- PostgreSQL as the production database.
- Simple JWT for authentication.
- Axios for frontend API communication.
- Render for the backend, Vercel for the frontend, and Neon for PostgreSQL as
  intended hosting targets. These are architecture choices, not evidence that
  UniSpace has been deployed there or that a release has been verified.

The backend will remain a modular monolith divided by Django apps. This
avoids premature microservices and keeps booking operations and database
integrity within one deployable application.

### 2. Shared-schema multi-tenancy

UniSpace will use shared-schema, row-level multi-tenancy.

The resource hierarchy is:

```text
Institution
  └── Campus
       └── Building
            └── Resource
```

Every tenant-scoped request must establish active context through:

- `X-Institution-ID`.
- An active `InstitutionMembership`.
- Institution-aware role permissions.
- Campus-level scope where applicable.

The backend must resolve the requested institution, verify active
lifecycle status and membership, verify role and campus permissions, and
scope ORM queries to the authorised tenant. Frontend filtering is not a
security boundary.

Platform administration is separate from ordinary tenant operations.

### 3. Institution lifecycle

Institution lifecycle statuses are:

- `pending`
- `active`
- `suspended`

Tenant-scoped endpoints must reject `pending` and `suspended`
institutions selected through `X-Institution-ID` with HTTP `403 Forbidden`.
Unknown institutions and active institutions outside the caller's
membership remain `404 Not Found` to avoid disclosing tenant existence.

### 4. Membership and role model

`InstitutionMembership` is the authoritative link between a user,
institution and tenant role.

Supported roles are:

- Institution Admin
- Campus Manager
- Lecturer
- Student

Membership scope is active, invited or suspended. A campus assignment
links a membership to an authorised campus. Users may belong to multiple
institutions, but tenant context must be explicit when it is ambiguous.

Ordinary permissions must derive from database membership and role state,
not request body fields or frontend state.

### 5. Institutional hierarchy and resource management

The implementation represents:

- Institutions and institution lifecycle.
- Campuses and campus lifecycle.
- Buildings and building lifecycle.
- Resource types and resource features.
- Resources with active/inactive lifecycle.

Active status controls whether an entity can participate in new
operations. Availability for a resource is time-dependent and must not
be represented as a permanent global `booked` status.

Tenant-aware and campus-aware queryset scoping must be used for all
campus, building and resource operations.

Campus timezone is an IANA identifier selected for each campus. The API
must expose it and allow only an Institution Admin to set or change it.
There is no universal timezone default. Existing campuses remain
unconfigured through migration until an Institution Admin deliberately
sets their timezone; newly created campuses may also remain unset.
Store booking instants in UTC and use the campus timezone for local
interpretation and display; local-time operations must not proceed for
an unconfigured campus.

### 6. Invitation model

Institution invitations use:

- A case-insensitive pending invitation email constraint.
- A hashed invitation token.
- Pending, accepted, revoked and expired states.
- Optional campus associations.
- Resend, revoke, preview and acceptance workflows.
- Invitation event records for lifecycle actions.

Membership becomes active only through invitation acceptance or an
approved account-provisioning workflow. Ordinary API clients must not
directly activate memberships or forge invitation state.

### 7. Authentication

Authentication uses:

- A custom UUID-based Django user.
- Normalized unique email addresses.
- Simple JWT access and refresh tokens.
- Refresh-token rotation and blacklist on logout.
- JWT bearer authentication for protected APIs.

The frontend stores session state in memory, attaches bearer and
institution headers centrally, refreshes access tokens on 401 responses,
and clears session state after failed refresh.

### 8. Booking integrity

Database-enforced booking integrity is mandatory.

The approved PostgreSQL mechanism is:

- `tstzrange` for booking intervals.
- `btree_gist` extension.
- GiST indexing.
- PostgreSQL exclusion constraints preventing overlapping approved
  bookings for the same resource, using half-open intervals `[start_at,
  end_at)`.
- `transaction.atomic()` for booking creation and state transitions.
- Resource-row locking with `select_for_update()` for booking and
  maintenance workflows; both must lock the same Resource row.
- No shared occupancy table.

Python overlap checks, serializer validation and frontend availability
checks are supplementary. They must not replace database enforcement.

Pending requests do not reserve availability. Approved bookings reserve
availability. Cancelled bookings stop blocking availability immediately.

Approved booking amendments preserve the original approved booking slot
until the amendment is approved.

Booking lifecycle operations belong in transactional domain services,
not generic status updates. Booking history uses dedicated immutable
`BookingEvent` records; the booking history mechanism is not a generic
enterprise audit framework. Availability checks read approved bookings
and blocking maintenance records while holding the shared Resource-row
lock. Future maintenance writers must use that same lock and availability
contract; no shared occupancy table is introduced.

### 9. Booking lifecycle

The booking implementation must use explicit action endpoints for:

- Approval.
- Rejection.
- Cancellation.
- Amendment approval or rejection where applicable.

Ordinary create/update APIs must not allow clients to set approved,
rejected, completed or reviewer fields.

State transitions must be transactional and record the actor and required
reason. Rejection and cancellation require reasons. Editing a pending
request keeps it pending and requires revalidation.

Platform booking limits are four hours maximum duration and sixty days
maximum advance. Institution and campus policies may tighten these
limits only; effective limits are the strictest applicable caps.

### 10. Database and migration discipline

- Preserve migration history and add migrations for schema changes.
- Use UUID public identifiers.
- Prefer foreign keys, PROTECT or CASCADE according to data semantics.
- Prefer deactivation or archiving over destructive deletion.
- Use database constraints for invariants that can be enforced relationally.
- Verify PostgreSQL-specific features against PostgreSQL, not only SQLite.
- Run concurrent PostgreSQL booking tests when booking enforcement exists.

### 11. Frontend scope

The frontend will provide role-aware:

- Login and session management.
- Institution selection.
- Institution, campus and building management.
- Resource discovery and management.
- Invitation management and acceptance.
- Requester booking workflows (create, edit pending, cancel) for Lecturers and
  Students; booking approval screens in later implementation.
- Notification and analytics views in later implementation.

Frontend navigation and permissions must mirror backend authorization,
but backend authorization remains authoritative.

## Consequences

### Positive

- A single shared database and modular Django codebase minimize MVP
  infrastructure.
- Shared-schema tenancy supports multiple institutions without an
  architectural rewrite.
- Database membership and campus assignments provide enforceable tenant
  isolation.
- PostgreSQL constraints provide the strongest available protection
  against concurrent overlapping bookings.
- Resource lifecycle and availability remain conceptually separate.

### Negative

- Tenancy consistency and lifecycle checks must be repeated across many
  endpoints unless centralized consistently.
- PostgreSQL-specific constraint testing requires a test database role
  with sufficient privileges.
- SQLite can verify application behavior but cannot verify range types,
  `btree_gist`, exclusion constraints or concurrent overlap behavior.
- The modular monolith may require careful app boundaries as the MVP grows.

## Not Approved

The following are excluded from the MVP:

- Celery.
- Redis.
- WebSockets.
- Microservices.
- QR-based check-in.
- M-Pesa integration.
- AI recommendations.
- Real-time updates.
- Exam scheduling.
- Advanced configurable approval chains.
- Predictive analytics.

## Implementation Status

Implemented and supported by repository code:

- Custom JWT user model and authentication APIs.
- Institution, membership, campus, building and invitation models.
- Resource type, resource feature and resource models.
- Booking and tenant booking-limit persistence models with database
  constraints.
- PostgreSQL `btree_gist` extension and approved-booking overlap
  exclusion constraint.
- Transactional booking creation, pending edits, approval, rejection,
  cancellation and amendment services with immutable booking events.
- Tenant- and campus-scoped booking and availability REST APIs that delegate
  lifecycle operations to those services and reject protected client fields.
- Maintenance scheduling, rescheduling, explicit lifecycle services,
  tenant-scoped API actions (with filtering, detail event history, and
  `campus_timezone_not_configured` validation), and immutable maintenance events.
- Shared Resource-row availability locking and PostgreSQL concurrency
  verification for booking-versus-maintenance operations.
- Shared X-Institution-ID tenant resolution.
- Institution, campus, building and resource APIs.
- Resource, invitation, maintenance, and requester booking frontend workflows
  plus reviewer booking, notification, analytics, password-reset, institution
  settings and membership administration workspaces on Bootstrap 5 with the
  custom CSS design system (Archivo/Newsreader, shared tokens and surfaces).
- Frontend regression suite: 70 tests across 12 files; lint and production
  build pass. Backend PostgreSQL regression suite: 235 tests pass.

Implemented after the initial BE-005 baseline:

- In-app notifications, provider-agnostic SMTP delivery, persisted notification
  delivery state and command-driven retry (BE-009/010).
- Analytics endpoints for approved booking counts/hours, resource use,
  campus activity and peak periods (BE-011); utilisation percentage remains
  deferred until opening-hour calendars define its denominator.
- Non-enumerating password reset and shared database-backed authentication
  throttling (BE-012).
- Public database health check and strict production settings validation
  (BE-014).
- Invitation email delivery status and safe resend. Delivery records exclude
  the invitation token, URL and message body; resend rotates the token.

Institution settings and immutable membership/institution-settings audit
events are implemented with tenant scoping. The FE-007 membership
administration workspace is implemented and committed as `f5ac043`. Remaining
MVP implementation is availability-aware discovery (BE-013); staging
end-to-end and production-environment verification remain release work.
Resource audit events are deferred. See `STATUS.md` section 8.1 for the current
gap register and next steps.

## Open Decisions

No new architectural decisions are required for the implemented BE-005
booking API. Future API additions must preserve the tenant scoping,
domain-service, and shared availability-locking boundaries above. Two
product/operational decisions are now settled: the first release reports booked
hours and counts rather than a utilisation percentage until opening-hour
calendars exist (TDD D-14 deferred), and email uses provider-agnostic SMTP with
recorded delivery and command-driven retry (TDD D-16). Production settings
require explicit secure configuration; HSTS subdomain and preload remain
disabled until the production domain is reviewed.

## References

- [MVP Technical Design Document](MVP%20TDD.md)

