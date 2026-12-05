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
- Render for the backend, Vercel for the frontend, and Neon for PostgreSQL.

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
institutions with HTTP `403 Forbidden`.

The current active-membership resolver rejects inactive institutions, but
some paths return HTTP `404`. This mismatch is an implementation gap,
not an architectural exception, and must be corrected consistently.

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
- PostgreSQL exclusion constraints preventing overlapping conflict
  reservations for the same resource.
- `transaction.atomic()` for booking creation and state transitions.

Python overlap checks, serializer validation and frontend availability
checks are supplementary. They must not replace database enforcement.

Pending requests do not reserve availability. Approved bookings reserve
availability. Cancelled bookings stop blocking availability immediately.

Approved booking amendments preserve the original approved booking slot
until the amendment is approved.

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

Booking duration is limited to four hours and advance reservations are
limited to sixty days. Institution defaults and campus overrides remain
pending policy details and must not be invented independently.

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
- Booking workflows in later implementation.
- Notification and analytics views in later implementation.

Frontend navigation and permissions must mirror backend authorization,
but backend authorization remains authoritative.

### 12. Production settings

Production uses the dedicated `config.settings.production` module.
It forces `DEBUG=False` and fails startup unless:

- `DJANGO_SECRET_KEY` has at least 50 characters.
- `DJANGO_ALLOWED_HOSTS` is a non-empty comma-separated list of hostnames
  without schemes, paths or wildcards.
- `CSRF_TRUSTED_ORIGINS` is a non-empty comma-separated list of HTTPS
  origins without paths or wildcards.
- `DATABASE_URL` configures PostgreSQL with `sslmode=require`,
  `verify-ca` or `verify-full` (defaulting to `require` when unspecified).

Production redirects HTTP to HTTPS, trusts `X-Forwarded-Proto` from the
hosting proxy, marks session and CSRF cookies secure, enables one-year
HSTS, enables content-type sniffing protection, denies framing, and logs
to stderr.

`CORS_ALLOWED_ORIGINS` is loaded from base settings and defaults to
localhost origins. Production deployment must override it with the
explicit deployed frontend origin; the production settings module does
not currently validate that this override is present.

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
- Production settings fail fast for critical deployment secrets, host
  configuration, HTTPS CSRF origins and PostgreSQL SSL configuration.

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
- Shared X-Institution-ID tenant resolution.
- Institution, campus, building and resource APIs.
- Resource and invitation frontend workflows.
- Migration structure and SQLite application tests.

Not implemented:

- Booking models and APIs.
- PostgreSQL booking exclusion constraints.
- Maintenance scheduling.
- Notifications.
- Analytics and reporting.

## Open Decisions

The following decisions require architect approval before implementation:

1. The exact set of booking statuses that participate in conflict
   prevention.
2. Shared HTTP handling for pending and suspended institution contexts,
   including the required 403 response.
3. Institution default booking duration and advance-window overrides,
   including campus-level override rules.

Deployment configuration must also supply the production CORS allowlist
and preserve the forwarded-protocol header at the hosting proxy.

## References

- [MVP Technical Design Document](MVP%20TDD.md)

