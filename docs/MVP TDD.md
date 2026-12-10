# UniSpace --- MVP Technical Design Document

> **Project:** UniSpace\
> **Document:** MVP Technical Design Document (TDD)\
> **Version:** 1.0\
> **Status:** Initial technical baseline --- review before
> implementation\
> **Product type:** Multi-tenant SaaS web application\
> **Initial rollout:** One university, with architecture designed to
> support multiple institutions\
> **Primary stack:** Django + Django REST Framework, React + Vite,
> PostgreSQL

------------------------------------------------------------------------

## 1. Purpose and how to use this document

This document translates the UniSpace product description, SRS v1.0, and
MVP scope into an implementation-oriented technical blueprint. It
establishes component boundaries, data ownership, security expectations,
core workflows, API conventions, testing requirements, and a build
sequence.

It is a design baseline, not evidence that any feature has already been
implemented.

Implementation note (2026-12-10): This is the initial pre-implementation
blueprint. Some sections preserve proposals such as React Router and named
hosting providers. The current frontend uses hash-based URL state without
React Router, and no production deployment is asserted. For implementation
reality and the current public API, use [`STATUS.md`](./STATUS.md),
[`API_REFERENCE.md`](./API_REFERENCE.md), and
[`ARCHITECTURE.md`](./ARCHITECTURE.md).

For implementation reality, verified tests, deployment readiness and remaining
work, use [`STATUS.md`](./STATUS.md). Features below describe the target
contract; their presence here alone does not mean they are complete.

### 1.1 Source scope

The MVP baseline includes:

-   Authentication and access control: JWT authentication, role-based
    access control (RBAC), multiple user roles, and institutional login
    support.
-   Institution management: institutions, campuses, and buildings.
-   Resource management: resource types, resources, resource features,
    and maintenance scheduling.
-   Booking management: create bookings, approval workflow, conflict
    detection, and booking history.
-   Notifications: in-app and email notifications.
-   Analytics: resource utilisation, most/least-used resources, peak
    booking periods, and campus activity reports.

### 1.2 Future enhancements --- not MVP commitments

The following are explicitly outside the initial MVP implementation:

-   QR-based check-in / attendance.
-   M-Pesa integration.
-   AI-powered resource recommendations.
-   Real-time updates / WebSockets.
-   Exam scheduling.
-   Advanced or configurable approval chains.
-   Predictive analytics.

The architecture should avoid blocking these extensions, but should not
build infrastructure for them prematurely.

### 1.3 Decision labels

This document distinguishes three kinds of statements:

-   **MVP scope:** Directly included in the supplied UniSpace MVP scope
    or SRS.
-   **Recommended design:** A technical recommendation to make the MVP
    reliable, secure, and maintainable. It should be reviewed, but is
    not a confirmed business policy.
-   **Open decision:** A product or operational rule that must be
    confirmed before the relevant feature is finalised.

------------------------------------------------------------------------

## 2. Product overview

UniSpace is a web-based platform for educational institutions to manage
and reserve campus resources such as classrooms, computer labs, meeting
rooms, study spaces, projectors, and event venues.

The platform centralises resource discovery, availability, booking
requests, approvals, maintenance blocks, notifications, and utilisation
reporting.

### 2.1 Primary goals

1.  Digitise manual and fragmented resource booking processes.
2.  Prevent conflicting reservations.
3.  Make resource availability discoverable.
4.  Support multiple campuses under an institution.
5.  Give authorised staff tools to manage resources and approvals.
6.  Provide useful utilisation reports to support institutional
    decisions.

### 2.2 Success criteria

The MVP should demonstrate that it can:

-   Support multiple campuses under an institution.
-   Enforce role- and institution-scoped access.
-   Create and manage resources.
-   Accept booking requests and process approvals.
-   Prevent overlapping active bookings for the same bookable resource.
-   Respect resource maintenance and unavailable periods.
-   Provide booking history and notifications.
-   Produce consistent utilisation and activity reports.

------------------------------------------------------------------------

## 3. Architecture overview

### 3.1 Logical architecture

``` text
┌────────────────────────────────────────────────────────────┐
│                        Web Browser                         │
│                                                            │
│                 React + Vite + Bootstrap 5                 │
│                 Axios API client / Router                  │
└──────────────────────────────┬─────────────────────────────┘
                               │ HTTPS / JSON / JWT
                               ▼
┌────────────────────────────────────────────────────────────┐
│                  Django REST Framework API                 │
│                                                            │
│  Authentication & Membership                              │
│  Institution / Campus / Building Management                │
│  Resource & Feature Management                              │
│  Maintenance Scheduling                                    │
│  Booking & Approval                                        │
│  Notifications                                             │
│  Analytics / Reporting                                     │
│  Permission and tenant-scope enforcement                    │
└──────────────────────────────┬─────────────────────────────┘
                               │ Django ORM
                               ▼
┌────────────────────────────────────────────────────────────┐
│                         PostgreSQL                         │
│                                                            │
│  Tenant-owned records, constraints, indexes, transactions  │
└────────────────────────────────────────────────────────────┘

External services:
- Email provider / SMTP (for email notifications)
- Render (backend hosting)
- Vercel (frontend hosting)
- Neon (managed PostgreSQL)
```

### 3.2 Architectural style

**Recommended design:** A modular monolith for the MVP.

Django will run as one deployable backend application, divided into
Django apps with clear ownership. React will be a separate frontend
deployment consuming the REST API.

This is preferable to microservices at this stage because the product is
early, the team is small, and booking integrity benefits from
transactions within one database. App boundaries should be explicit
without introducing network calls between internal modules.

### 3.3 Component responsibilities

  -----------------------------------------------------------------------
  Component                           Responsibility
  ----------------------------------- -----------------------------------
  React application                   User interface, navigation, forms,
                                      client-side validation and
                                      presentation

  Axios API client                    Centralised API requests, token
                                      attachment and error handling

  Django REST Framework               API endpoints, serializers,
                                      permissions and request validation

  Django domain services              Booking, approval, maintenance and
                                      other multi-step business
                                      operations

  Django ORM                          Persistence and database query
                                      construction

  PostgreSQL                          Durable storage, relational
                                      integrity, transactions and booking
                                      conflict constraints

  Email service                       Delivery of email notifications

  Render                              Backend application hosting

  Vercel                              Frontend hosting

  Neon                                Managed PostgreSQL hosting
  -----------------------------------------------------------------------

### 3.4 Request flow

1.  A user interacts with the React application.
2.  React sends an HTTPS request through the central Axios client.
3.  DRF authenticates the request.
4.  Tenant and role permissions are checked on the server.
5.  The serializer validates input shape and basic field rules.
6.  A domain service executes business rules and transactional
    operations where required.
7.  Django ORM reads or writes PostgreSQL.
8.  The API returns a documented JSON response.
9.  React updates the relevant screen and displays success or error
    feedback.

The frontend must never be treated as the security boundary. Every
protected operation must be authorised by the backend.

------------------------------------------------------------------------

## 4. Technology decisions

### 4.1 Backend

  -----------------------------------------------------------------------
  Technology                          MVP use
  ----------------------------------- -----------------------------------
  Python                              Backend language

  Django                              Application framework and ORM

  Django REST Framework               REST API, serializers, permissions
                                      and viewsets

  PostgreSQL                          Relational database

  Simple JWT                          JWT access and refresh token
                                      support
  -----------------------------------------------------------------------

**Recommended additions, subject to project setup:**

-   `django-cors-headers` to configure cross-origin requests from the
    deployed frontend.
-   A PostgreSQL driver supported by the selected deployment
    environment.
-   `pytest` and `pytest-django`, or Django's built-in test framework,
    for automated tests.

Do not add Celery, Redis, Channels, or a separate analytics service for
the MVP unless a demonstrated requirement justifies them.

### 4.2 Frontend

  Technology          MVP use
  ------------------- ----------------------------------------
  React               Component-based user interface
  Vite                Frontend development and build tooling
  Axios               HTTP client
  Bootstrap 5         UI component and layout framework
  Custom CSS          Design tokens, typography and surface styling

**Recommended additions, subject to implementation needs:**

-   React Router for client-side routing.
-   A small, centralised authentication/session layer.
-   A form and validation approach selected after the first forms are
    designed.

Avoid introducing multiple overlapping state-management, data-fetching,
or UI libraries without a clear need.

### 4.3 Deployment

  Layer        Selected service
  ------------ ------------------
  Backend      Render
  Frontend     Vercel
  PostgreSQL   Neon

Deployment providers and their free-tier limits can change. Confirm
current pricing, sleeping behaviour, connection limits, backup policy,
region availability, and production suitability before launch.

------------------------------------------------------------------------

## 5. Multi-tenancy and institutional boundaries

### 5.1 Recommended approach: shared database, shared schema, tenant-scoped rows

For the MVP, use one PostgreSQL database and one schema. Every
institution-owned record must be associated with an institution either
directly or through a parent record.

This is commonly called a shared-schema, row-level multi-tenancy model.

**Why this approach:**

-   One university can be onboarded without creating a special
    deployment.
-   Additional institutions can be added without changing the
    fundamental schema.
-   Database migrations and operations remain manageable.
-   Institution scoping can be enforced consistently in backend
    querysets and permissions.

Schema-per-tenant or database-per-tenant isolation is not recommended
for the initial MVP. Revisit it only if contractual, regulatory, scale,
or customer-isolation requirements demand it.

### 5.2 Tenant ownership

Recommended ownership relationships:

``` text
Institution
  ├── Campuses
  │    └── Buildings
  │         └── Resources
  ├── Users / Institution Memberships
  └── Institution-level settings

Campus
  ├── Campus Managers
  ├── Buildings
  └── Campus-scoped operational activity
```

A resource should be traceable to exactly one institution through its
building and campus. For high-value integrity checks, consider storing
`institution_id` on selected records as well as the parent relationship,
but only if consistency is enforced. Do not duplicate tenant identifiers
casually.

### 5.3 Tenant isolation rules

-   A normal institution user must operate within an institution to
    which they belong.
-   Tenant-scoped API access is allowed only when both the user's
    `InstitutionMembership` and the `Institution` are active. Pending and
    suspended institutions deny all tenant-scoped access, even if a user's
    membership is active.
-   A campus manager must be limited to their assigned campus or
    campuses.
-   A user must not gain access to another institution by changing an ID
    in a URL or request body.
-   List endpoints must scope querysets before returning data.
-   Detail endpoints must retrieve objects through the already-scoped
    queryset.
-   Create endpoints must derive tenant ownership from the authenticated
    user's authorised membership, not trust an arbitrary client-supplied
    `institution_id`.
-   Updates must not allow users to move records across institutions or
    campuses unless a specifically authorised workflow exists.
-   Platform-admin or Django superuser status does not bypass tenant
    membership, institution-status, or campus-assignment checks in
    ordinary tenant APIs. Platform administrators need an explicit active
    membership in an active institution to use a normal tenant role there.
-   Cross-tenant access tests are mandatory for every tenant-owned
    module.

**Recommended defence in depth:** Use PostgreSQL constraints and, if the
team can operate it correctly, evaluate PostgreSQL Row-Level Security
(RLS) later. RLS is not a substitute for application permissions and
introduces connection/session-context complexity. Do not enable it
without tests and a clear operational design.

### 5.4 Institution onboarding

The SRS states that the UniSpace Super Admin manages institution
creation. The wider project decision is that the Super Admin approves
and creates institutions.

MVP onboarding and provisioning rules:

1. A platform Super Admin creates the institution in Django Admin. This is
   the MVP bootstrap workflow; ordinary tenant-facing React APIs must not
   expose institution creation.
2. The Super Admin sends the first Institution Admin invitation from the
   institution's Django Admin page. Acceptance creates the active
   `InstitutionMembership` with role `institution_admin`; a pre-existing
   invited membership of that role is activated instead.
3. The Institution Admin signs in under the institution context and
   configures campuses and buildings.
4. The Institution Admin creates or invites Campus Managers and assigns
   each manager to one or more campuses using `MembershipCampus`.
5. Institution Admins may invite/manage users across their institution.
   Campus Managers may invite only Students and Lecturers, and only for
   their assigned campus or campuses. They cannot grant Institution Admin
   or Campus Manager roles.
6. Invited users accept before their membership becomes active, then
   operate only within authorised institution and campus scopes.

Invitation lifecycle and acceptance rules:

- An invitation is a separate record from both a `User` and an
  `InstitutionMembership`. A membership is activated or created only when the
  invitee explicitly accepts.
- Invitation links use a cryptographically random, single-use token. Store only
  its SHA-256 hash, expire it after seven days by default, and make the expiry
  configurable. Resending rotates the token and expiry; revocation invalidates
  it immediately.
- Record creation, resend, acceptance, revocation, and expiry as invitation
  events. A pending invitation is unique per institution and email address.
- An existing account must sign in as the invited email and explicitly accept;
  acceptance must not change its password or account details. A new invitee
  supplies their name and password, and their account is created only during
  acceptance. The delivered invitation token is the proof of control of the
  invited email address.
- Create or activate the membership, apply Campus Manager campus assignments,
  and mark the invitation accepted in one database transaction. Never accept
  for a different signed-in account. Institution Admins may invite users
  institution-wide; Campus Managers may invite only Students and Lecturers
  and must associate the invitation with campuses assigned to them. Those
  campus associations constrain the inviter's authority and do not narrow
  Student or Lecturer membership access.
- Tenant invitation management is institution-scoped. A Campus Manager may
  list, resend, or revoke only invitations whose associated campuses are all
  within their assignments. Invitation preview and acceptance are token-based
  public endpoints; invalid, expired, revoked, and consumed tokens must not
  reveal invitation details.
- Development may use Django's console email backend. Before deployment,
  configure a real email backend and the frontend base URL; email delivery is
  scheduled after the database transaction commits.
- Tenant invitation APIs are `GET/POST /api/v1/invitations/`,
  `POST /api/v1/invitations/{id}/resend/`,
  `POST /api/v1/invitations/{id}/revoke/`,
  `POST /api/v1/invitations/preview/`, and
  `POST /api/v1/invitations/accept/`. Token preview uses a POST body rather
  than a query parameter so the raw token is not placed in URL logs.

Self-registration is disabled for the MVP. A future platform provisioning
API, if needed, must use separate explicit platform-admin authorisation;
it must not create a Super Admin bypass in tenant APIs. Institutional SSO
is deferred.

------------------------------------------------------------------------

## 6. Identity, authentication and authorisation

### 6.1 User identity model

**Recommended design:** Separate a global user identity from
institution-specific membership and role assignment.

A single person may eventually work with more than one institution or
have different responsibilities at different institutions. A role stored
as one global field on the user would make that difficult and could
create privilege leakage.

Suggested conceptual model:

``` text
User
  ├── identity and login credentials
  └── InstitutionMembership (one or more)
         ├── institution
         ├── role
         ├── status
         └── optional campus assignments
```

A platform-level Super Admin role is distinct from institution-level
roles. It should not be granted through ordinary institution membership.

### 6.2 Roles in the MVP

  -----------------------------------------------------------------------
  Role                    Intended responsibility Scope
  ----------------------- ----------------------- -----------------------
  Super Admin             Create/manage           Platform
                          institutions, platform  
                          oversight               

  Institution Admin       Manage institution      One institution
                          configuration and       membership
                          users; view institution 
                          reports                 

  Campus Manager          Manage resources and    Assigned campus or
                          process bookings        campuses

  Staff / Lecturer        Discover and request    Institution and
                          resources; manage own   permitted campuses
                          bookings                

  Student                 Discover resources,     Institution and
                          request bookings, track permitted campuses
                          own bookings            
  -----------------------------------------------------------------------

The supplied MVP screenshot describes lecturers and students. For the MVP,
Staff/Lecturer uses the existing Lecturer membership role. Do not introduce
a separate Staff role unless a later product decision defines distinct
permissions for it.

### 6.3 Permission matrix --- initial proposal with confirmed Phase 3 rules

  -----------------------------------------------------------------------------------------------------------
  Action                      Super Admin  Institution Admin     Campus Manager   Staff/Lecturer      Student
  -------------------- ------------------ ------------------ ------------------ ---------------- ------------
  Create institution                  Yes                 No                 No               No           No

  Manage institution     Platform support                Yes Limited / assigned               No           No
  users                                                                   scope                  

  Manage                 Platform support                Yes  Only if delegated               No           No
  campuses/buildings                                                                             

  Create/edit            Platform support                Yes    Assigned campus               No           No
  resources                                                                                      

  View resource                   Support                Yes    Assigned campus              Yes          Yes
  availability                                                                                   

  Request booking        No tenant bypass                 Yes                Yes              Yes          Yes

  Approve booking        No tenant bypass   Institution-wide    Assigned campus               No           No

  Cancel own booking     No tenant bypass    Yes (reason)       Yes (reason)       Yes (reason)    Yes (reason)

  View institution         Platform-level                Yes       Campus-level    No by default           No
  analytics                                                                                      
  -----------------------------------------------------------------------------------------------------------

This matrix is a starting point, not a final business policy. "Platform
support" means a separate platform operation, not an unconditional bypass
in tenant-scoped views. For MVP bootstrap, institution creation and first
Institution Admin provisioning take place in Django Admin. Institution
Admins may invite users across their institution. Campus Managers may
invite only Students and Lecturers within assigned campus scope.
All requester cancellations are limited to before the booking start and
require a reason. Institution Admins may also cancel within their
institution; Campus Managers may also cancel within assigned campuses.

Membership detail, role and status administration is restricted to active
Institution Admin membership in the selected institution. The last active
Institution Admin cannot be demoted or suspended, and an administrator cannot
change their own role or suspend their own membership. Invited memberships must
be accepted before status actions; suspending an active membership denies its
next tenant request. Changing a Campus Manager to another role removes their
campus assignments in the same transaction.

### 6.4 Authentication

MVP scope includes JWT authentication using Django REST Framework and
Simple JWT.

Recommended API behaviour:

-   Login returns an access token and refresh token.
-   Protected endpoints require a valid access token.
-   Refresh endpoints issue a new access token according to configured
    token lifetime and rotation policy.
-   Logout should invalidate refresh tokens if token blacklisting is
    enabled and configured.
-   Passwords are stored only as Django password hashes; never store
    plaintext passwords.
-   Password reset must use a secure, time-limited flow before
    production.
-   Authentication errors must not disclose whether an email address
    exists.

Implemented password reset contract (BE-012):

- `POST /api/v1/auth/password-reset/` accepts `email` and always returns `200`
  with the same generic message, whether the address is unknown, inactive, or
  attached to a suspended membership. Only an active user with an active
  membership on an active institution receives an email.
- The email links to `FRONTEND_BASE_URL/#reset?uid=<uid>&token=<token>` using
  Django's `default_token_generator`. `PASSWORD_RESET_TIMEOUT` defaults to 3600
  seconds (configurable, minimum 60). Tokens are single-use because they derive
  from the password hash, so a successful reset invalidates the link.
- `POST /api/v1/auth/password-reset/confirm/` accepts `uid`, `token` and
  `new_password`, validates the token and Django password validators, and
  returns `204`. Invalid, expired, reused, tampered and unknown tokens all
  return `400` with the same body and code `invalid_password_reset`; empty uid
  or token values are accepted by the serializer so they take the same path.
- Email failures are logged without the token, uid or link and never change the
  response.

Implemented authentication throttling (BE-012):

- Login uses `auth_login` (default `10/min` per client IP), the reset request
  `auth_password_reset` (default `5/hour`) and reset confirmation
  `auth_password_reset_confirm` (default `10/hour`) through DRF's scoped
  throttle. Rates come from `AUTH_LOGIN_THROTTLE_RATE`,
  `AUTH_PASSWORD_RESET_THROTTLE_RATE` and
  `AUTH_PASSWORD_RESET_CONFIRM_THROTTLE_RATE`, and are read from settings on
  each request so environment overrides need no code change.
- `CACHES['default']` is Django's `DatabaseCache` on table
  `unispace_throttle_cache`, so throttle counters are shared by every worker.
  Deployment runs `python manage.py createcachetable` before serving traffic
  (the table is not a migration); the test runner mirrors that step.
- If the cache table is missing, throttled endpoints return `503` with code
  `throttle_cache_unavailable` and a clear instruction, instead of a generic
  500 or a silent limit bypass. Throttled requests otherwise return `429` with
  `Retry-After` and no account detail; other endpoints remain unthrottled.

**Browser token storage decision:** Do not casually store long-lived
refresh tokens in `localStorage`. A safer production design is to keep
refresh tokens in `HttpOnly`, `Secure`, appropriately `SameSite` cookies
and use short-lived access tokens in memory, with CSRF protections where
cookie-based authentication requires them. The exact Simple JWT and
cookie implementation must be tested against the chosen frontend/backend
domain setup. If the MVP initially uses browser storage for simplicity,
document the risk and do not treat it as the final production security
posture.

### 6.5 Authorisation implementation

-   Use DRF permission classes for role and membership checks.
-   Use scoped querysets for institution and campus isolation.
-   Put reusable business permissions in a clear module rather than
    scattering role-string checks across views.
-   Derive the active institution context from an authorised membership.
    If a user belongs to several institutions, require an explicit
    institution context and validate it against an active membership and
    an institution whose status is `active`.
-   Never rely on a role value sent by React.
-   Never allow users to assign themselves Super Admin, Institution
    Admin, or Campus Manager privileges through public registration.
-   Do not treat `is_superuser` or `is_platform_admin` as a tenant API
    bypass. A platform administrator needs an explicit active membership
    in an active institution to use tenant-scoped features.
-   Enforce invitation authority on the server: Institution Admins may
    invite/manage users institution-wide; Campus Managers may invite only
    Students and Lecturers within their assigned campus scope.

------------------------------------------------------------------------

## 7. Domain model and database design

The following is a proposed logical model. Exact field types,
nullability, deletion policies, and constraints should be confirmed
during implementation.

### 7.1 Entity relationship overview

``` mermaid
erDiagram
    USER ||--o{ INSTITUTION_MEMBERSHIP : has
    INSTITUTION ||--o{ INSTITUTION_MEMBERSHIP : contains
    INSTITUTION ||--o{ CAMPUS : operates
    CAMPUS ||--o{ BUILDING : contains
    BUILDING ||--o{ RESOURCE : contains
    RESOURCE_TYPE ||--o{ RESOURCE : classifies
    RESOURCE ||--o{ RESOURCE_FEATURE_LINK : has
    RESOURCE_FEATURE ||--o{ RESOURCE_FEATURE_LINK : describes
    INSTITUTION_MEMBERSHIP ||--o{ BOOKING : requests
    RESOURCE ||--o{ BOOKING : reserved_for
    USER ||--o{ BOOKING : reviews
    BOOKING ||--o{ BOOKING_AMENDMENT : amended_by
    RESOURCE ||--o{ MAINTENANCE_RECORD : has
    USER ||--o{ NOTIFICATION : receives
    NOTIFICATION ||--o{ EMAIL_DELIVERY : delivered_as
    INSTITUTION ||--o{ INSTITUTION_SETTING : configures
```

### 7.2 Proposed entities

#### Institution

Represents a customer organisation.

Suggested fields:

-   `id` --- UUID primary key recommended.
-   `name`
-   `slug` --- unique identifier for URLs or tenant selection, if
    needed.
-   `email`
-   `phone`
-   `status` --- e.g. pending, active, suspended.
-   `max_booking_duration_minutes` --- optional stricter limit; `null`
    inherits the platform maximum of 240 minutes.
-   `max_advance_booking_days` --- optional stricter limit; `null`
    inherits the platform maximum of 60 days.
-   `created_at`
-   `updated_at`

The SRS lists name, email, and phone. Status and timestamps are
recommended operational fields.

#### User

Represents a person's global login identity.

Suggested fields:

-   `id`
-   `email` --- unique login identifier if email-based login is
    confirmed.
-   `first_name`
-   `last_name`
-   `password` --- Django-managed hash, never a manually managed
    plaintext field.
-   `is_active`
-   `is_staff` --- Django administrative capability; do not confuse with
    UniSpace Staff/Lecturer role.
-   `date_joined`

**Implementation requirement:** Create a custom Django user model before
the first migration. Changing `AUTH_USER_MODEL` after the project has
accumulated migrations and data is disruptive.

#### InstitutionMembership

Connects a user to an institution and defines their institutional role.

Suggested fields:

-   `id`
-   `user_id`
-   `institution_id`
-   `role`
-   `status` --- invited, active, suspended, or another agreed
    lifecycle.
-   `joined_at`

Recommended constraint: unique `(user_id, institution_id)` if each user
has one role per institution. If multiple simultaneous roles are
required, model that deliberately rather than silently allowing
duplicate memberships.

#### MembershipCampus

Optional assignment table connecting a membership to one or more
campuses.

Suggested fields:

-   `id`
-   `membership_id`
-   `campus_id`

Use this for Campus Manager scope and any other campus-limited
permissions. Enforce that the campus belongs to the same institution as
the membership.

#### Campus

Suggested fields:

-   `id`
-   `institution_id`
-   `name`
-   `code` --- optional institution-unique code.
-   `location`
-   `timezone` --- IANA timezone used to interpret and display campus
    schedules. There is no universal default; each institution must
    deliberately configure the campus timezone.
-   `max_booking_duration_minutes` --- optional stricter limit, further
    capped by the institution and platform maximums.
-   `max_advance_booking_days` --- optional stricter limit, further
    capped by the institution and platform maximums.
-   `status`
-   `created_at`
-   `updated_at`

#### Building

Suggested fields:

-   `id`
-   `campus_id`
-   `name`
-   `code` --- optional campus-unique code.
-   `description`
-   `status`

#### ResourceType

Defines categories such as classroom, computer lab, meeting room, study
room, projector, lecture hall, or event venue.

Suggested fields:

-   `id`
-   `institution_id` --- if institutions can configure their own types.
-   `name`
-   `description`
-   `is_active`

**Open decision:** Are resource types globally standardised,
institution-configurable, or a global default with institution-specific
additions? The MVP needs a clear choice.

#### Resource

Represents a bookable asset or space.

Suggested fields:

-   `id`
-   `building_id`
-   `resource_type_id`
-   `name`
-   `description`
-   `capacity` --- nullable for resources where capacity does not apply.
-   `status` --- active, inactive, or maintenance-related state as
    agreed.
-   `booking_mode` --- optional future-proof field distinguishing
    single-quantity assets from spaces.
-   `created_at`
-   `updated_at`

The SRS includes resource name, type, location, capacity, status, and
description. The building relationship supplies location.

#### ResourceFeature

A feature or capability such as projector, whiteboard, computers, air
conditioning, or accessibility equipment.

Suggested fields:

-   `id`
-   `institution_id`
-   `name`
-   `description`

#### ResourceFeatureLink

Many-to-many join between Resource and ResourceFeature.

Suggested fields:

-   `resource_id`
-   `feature_id`

Recommended unique constraint on `(resource_id, feature_id)`.

#### Booking

Represents a request to reserve a resource for a time interval.

Suggested fields:

-   `id`
-   `resource_id`
-   `requester_membership_id` --- binds the requester to the tenant context
    in which the booking was made; resolve the user through this membership.
-   `start_at` --- timezone-aware timestamp.
-   `end_at` --- timezone-aware timestamp.
-   `purpose`
-   `status` --- pending, approved, rejected, cancelled, completed.
-   `reviewed_by_id` --- nullable reviewer.
-   `reviewed_at` --- nullable timestamp.
-   `review_note` --- nullable generally; required when a booking is
    rejected.
-   `created_at`
-   `updated_at`

Use a timestamp interval rather than separate date/start/end fields.
Store timestamps in UTC and use the resource campus's IANA timezone for
input interpretation and display.

#### Approved-booking amendments

An approved booking is not edited in place by the pending-request edit
operation. Changes to an approved booking use a separate amendment and
approval workflow. Persist each proposal as a `BookingAmendment` record
containing the proposed changes, requester, status, reviewer, review
time, decision note, and timestamps. Keep the original approved interval
in force until the amendment is approved. Approval must revalidate the
proposed values and atomically replace the booking values; the exclusion
constraint remains the final conflict guard. The amendment requester
cannot approve their own amendment.

Record pending edits, approvals, rejections, cancellations, and
amendment decisions in dedicated immutable `BookingEvent` records.
Include actor, event type, timestamp, required reason, and a concise
before/after description of changed fields. Keep these records
append-only for application users and scope access through the booking's
tenant. These lifecycle records do not replace the separately proposed
security/accountability `AuditEvent`.

#### MaintenanceRecord

Represents a maintenance event or unavailable period for a resource.

Suggested fields:

-   `id`
-   `resource_id`
-   `issue`
-   `start_at`
-   `end_at`
-   `status` --- exactly `scheduled`, `in_progress`, `completed`, or
    `cancelled`; only the first two block availability.
-   `resolution` --- nullable.
-   `created_by_id`
-   `created_at`
-   `updated_at`

The SRS includes date, issue, resolution, and status. Start/end
timestamps are recommended to support partial-day maintenance.

Maintenance state changes use explicit domain operations only:

-   `scheduled` may transition to `in_progress`, `completed`, or `cancelled`.
-   `in_progress` may transition to `completed` or `cancelled`.
-   `completed` and `cancelled` are terminal. Reopening requires a new
    maintenance record.

Record creation, rescheduling, and each state transition in immutable
`MaintenanceEvent` history with actor, timestamp, event type, before/after
state including intervals, and any supplied reason.

#### Notification

Implemented fields (BE-009):

-   `id` --- UUID primary key.
-   `user_id` --- recipient; cascade-deletes with the user.
-   `institution_id` --- tenant scope; `PROTECT`.
-   `type` --- `booking_submitted`, `booking_approved`, `booking_rejected`,
    `booking_cancelled`, `amendment_requested`, `amendment_approved`,
    `amendment_rejected`.
-   `message` --- plain-text summary rendered at creation time in the campus
    timezone.
-   `target_type` / `target_id` --- object reference (currently `booking`)
    rather than an embedded record.
-   `source_event_id` --- the `BookingEvent` that produced the notification;
    `PROTECT`, nullable for future non-booking notices.
-   `is_read`, `created_at`, `read_at` --- nullable `read_at` set on first read.

Unique `(user, source_event)` prevents duplicate notifications for the same
lifecycle event, and an index on `(user, is_read, -created_at)` serves the
unread badge and newest-first list. Do not place sensitive data in
notification text unnecessarily.

#### EmailDelivery

Implemented fields (BE-010): one row per notification-to-recipient email.

-   `id` --- UUID primary key.
-   `notification_id` --- `PROTECT`, so delivery history outlives no
    notification.
-   `recipient` --- email address resolved at notification creation time.
-   `subject`, `body` --- rendered message payload.
-   `status` --- `pending`, `sent`, `failed`.
-   `attempts`, `last_error` --- retry bookkeeping; the error is truncated to
    500 characters and never contains credentials.
-   `created_at`, `sent_at` --- nullable `sent_at` on success.

Index on `(status, created_at)` serves the retry command.

#### AuditEvent

The implemented append-only `AuditEvent` model records membership role and
status changes and institution settings updates. It stores a UUID id, nullable
actor user (`SET_NULL`), nullable institution (`PROTECT`), action, object type,
UUID object id, controlled JSON metadata and creation time. Indexes support
institution history and object lookup. Model updates and deletes are refused;
the Django admin and API expose no write controls. `GET /audit-events/` is
Institution Admin only and returns only the active institution's events.
Metadata excludes credentials, tokens and unrelated personal data. Resource,
booking and maintenance audit events remain future work.

### 7.3 Data integrity and deletion

-   Prefer UUID identifiers for public-facing resources to reduce easy
    enumeration; UUIDs do not replace authorisation.
-   Use foreign keys and explicit `on_delete` policies.
-   Prefer deactivation/archiving for institutions, campuses, buildings,
    and resources with historical bookings.
-   Do not cascade-delete booking history when a resource or user is
    deactivated.
-   Use database-level unique constraints for identifiers that must be
    unique.
-   Add indexes for common filters such as institution, campus,
    resource, status, and booking start time.
-   Use `Decimal` only for actual monetary values; the MVP currently has
    no payment feature.

### 7.4 Important tenant consistency constraints

A booking's resource, requester membership, and institution context must
be consistent. A campus assignment must refer to a campus under the same
institution as its membership.

Some cross-table rules cannot be enforced with a simple ordinary `CHECK`
constraint. Enforce them through domain services and, where justified,
database triggers or a schema design that makes invalid relationships
impossible. Do not assume serializer validation alone protects
integrity.

------------------------------------------------------------------------

## 8. Resource management

### 8.1 Resource lifecycle

Recommended initial lifecycle:

``` text
Draft (optional)
   │
   ▼
Active ───────────────► Inactive
   │
   └── Availability can be blocked by maintenance periods
```

The SRS lists Available, Booked, Under Maintenance, and Inactive. A key
design distinction is that **availability is time-dependent**, while
active/inactive is a resource lifecycle state.

Recommended interpretation:

-   `active`: resource may be offered for booking.
-   `inactive`: resource cannot receive new bookings.
-   `under maintenance`: a maintenance period blocks some or all of its
    availability.
-   `booked`: derived from approved bookings for a requested time; do
    not persist it as a single global resource status.

A resource may be booked at 10:00 and available at 14:00 on the same
day. Therefore, a permanent `status = BOOKED` field is misleading.

### 8.2 Resource discovery

MVP search and filters should support:

-   Name.
-   Resource type.
-   Campus.
-   Building.
-   Capacity or capacity range.
-   Features/equipment.
-   Availability for a requested time interval.

Availability filtering must use the same conflict rules as booking
creation. A search result is an availability snapshot; the final booking
operation must re-check availability transactionally.

The resource list accepts both timezone-aware ISO-8601 query parameters
`available_from` and `available_to`. It returns only active resources without
overlapping approved bookings or scheduled/in-progress maintenance in the
requested half-open interval. Either missing parameter returns
`availability_interval_required`; malformed, naive, reversed, or longer than
seven-day intervals return `invalid_availability_interval`. The interval uses
absolute instants, and availability is a snapshot rather than a reservation.

------------------------------------------------------------------------

## 9. Booking domain and conflict prevention

Booking integrity is a core product requirement and should be treated as
a high-risk area.

### 9.1 Booking lifecycle

``` text
                  ┌───────────┐
                  │  Pending  │
                  └─────┬─────┘
                        │
             ┌──────────┴──────────┐
             ▼                     ▼
       ┌──────────┐          ┌──────────┐
       │ Approved │          │ Rejected │
       └────┬─────┘          └──────────┘
            │
      ┌─────┴──────────────┐
      ▼                    ▼
┌───────────┐        ┌───────────┐
│ Completed │        │ Cancelled │
└───────────┘        └───────────┘
```

For MVP v1, pending requests may be approved, rejected, or cancelled.
Approved bookings may be cancelled before their start time. Do not
automatically transition an elapsed booking to `completed`; it may remain
`approved` as a historical record. A manual completion action is not
required for v1.

### 9.2 Confirmed time and tenant semantics

Use half-open intervals: `[start_at, end_at)`.

This means a booking ending at 11:00 does not conflict with another
booking beginning at 11:00.

A valid booking must satisfy:

-   `start_at < end_at`.
-   `start_at` is in the future when created; backdated bookings are not
    supported in v1.
-   The resource is active.
-   The requester has an active membership in the resource's institution
    and is authorised for its campus.
-   The requested interval does not overlap a blocking maintenance
    interval.
-   The requested interval does not overlap another approved booking for
    the same resource.

Store timestamps in UTC. Interpret submitted local times and display
booking times using the resource campus's configured IANA timezone, not
the browser's timezone. The UI must use the campus timezone when
collecting local times. Require timezone-aware ISO-8601 input with an
explicit UTC offset; reject naive timestamps and offsets inconsistent
with the campus timezone at that instant, then normalize accepted values
to UTC. A campus timezone must be deliberately configured before booking
workflows can interpret or display campus-local times; do not assume one
timezone for all institutions.

The campus API returns the configured timezone. Creating a campus
may omit the timezone, but an unset timezone is never inferred and local
time workflows must remain unavailable until an Institution Admin
deliberately configures it. Existing campus records remain unconfigured
after migration. Only Institution Admins may change a campus timezone;
an established timezone cannot be cleared through the API.

### 9.3 Conflict definition

Two half-open intervals overlap when:

``` text
existing.start_at < requested.end_at
AND
existing.end_at > requested.start_at
```

Only `approved` bookings block availability. Any number of pending
requests may overlap; pending, rejected, and cancelled bookings do not
reserve the resource. Availability results are informational. Re-check
availability while approving, because another request may have been
approved since the requester searched.

### 9.4 Concurrency-safe enforcement

A normal "check availability, then save" sequence is not safe under
concurrent requests. Two transactions can both observe availability and
both attempt to approve overlapping bookings.

Use a PostgreSQL exclusion constraint over the resource and time range
for approved bookings. PostgreSQL range types and GiST indexes support
this pattern.

Conceptual SQL pattern (adapt to the final Django model and migration):

``` sql
-- Requires btree_gist for equality on a scalar resource key
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE bookings
ADD CONSTRAINT no_overlapping_active_bookings
EXCLUDE USING gist (
    resource_id WITH =,
    tstzrange(start_at, end_at, '[)') WITH &&
)
WHERE (status IN ('approved'));
```

This matches the confirmed policy: approved bookings alone block
availability. The migration requires `btree_gist`; verify the target
PostgreSQL provider supports the extension and the migration role can
enable it. Run the exclusion-constraint and concurrency tests against
PostgreSQL, not SQLite.

The booking exclusion constraint does not cover maintenance records in a
separate table. Booking approval and maintenance scheduling must both
lock the same Resource row with `select_for_update()` inside
`transaction.atomic()` before checking or writing blocking intervals.
Keep the booking table as the booking source of truth; do not add a
shared occupancy table. Add a PostgreSQL concurrency test for the
booking-versus-maintenance race when maintenance scheduling is
implemented.

### 9.5 Transactional booking approval

Approval must be a domain operation, not a generic status update.
Assigned Campus Managers may approve bookings for their assigned
campuses. Institution Admins may approve bookings anywhere in their
institution. A requester may never approve their own booking.

Recommended sequence:

1.  Begin a database transaction.
2.  Load the booking and verify it is pending.
3.  Resolve the reviewer's active institution membership and verify the
    role and campus scope. Do not grant a platform-admin bypass.
4.  Lock the booking's Resource row with `select_for_update()`; all
    maintenance scheduling workflows must take the same lock.
5.  Re-check resource lifecycle state.
6.  Re-check maintenance overlaps and reject approval if a maintenance
    interval blocks the requested resource/time.
7.  Re-check other blocking bookings.
8.  Update status to approved and record reviewer/time.
9.  Let the database exclusion constraint provide the final concurrency
    guarantee.
10. Commit.
11. Create notification records after successful state change; send
    email after commit.

If the database constraint rejects the approval, return HTTP `409` with
the stable code `booking_conflict` and leave the booking pending. Do not
report approval success.

### 9.6 Booking creation and modification

-   Validate `start_at` and `end_at`.
-   Validate the requester's active membership and resource tenant/campus
    scope on every operation. Use the membership as the booking's
    requester relation so a user with multiple institutions cannot make
    the tenant context ambiguous.
-   Validate resource and maintenance availability.
-   Pending requests do not reserve availability; approved bookings do.
-   Use transactions for multi-step writes.
-   A requester may edit or cancel their own pending request. Revalidate
    every edit, keep it pending, and append an audit event. Editing never
    approves it.
-   Approved bookings cannot use the pending edit path. An approved
    booking change must go through a separate amendment-and-approval
    workflow; the original booking remains approved and holds its slot
    until the amendment is approved.
-   A requester may cancel their own pending or approved booking before
    its scheduled start. An Institution Admin or Campus Manager may
    cancel within their institution/campus scope before start. Every
    cancellation requires a reason and an audit event. Normal
    cancellation at or after the scheduled start is rejected. Cancelled
    bookings stop blocking availability immediately.
-   Do not automatically mark elapsed bookings `completed` in v1.
-   Do not allow a client to directly set `approved`, `rejected`,
    `completed`, or reviewer fields through ordinary booking
    creation/update endpoints.
-   Use explicit action endpoints for approve/reject/cancel.
-   Record who made state transitions and why where a reason is required.
-   Require a rejection reason and a cancellation reason; record both in
    the audit trail.
-   Enforce platform maximums of 4 hours duration and 60 days advance.
    Institution and campus settings may tighten these limits only; the
    effective value is the strictest configured cap.

Campus opening-hour schedules, holiday calendars, recurring bookings,
and special operating-day rules are deferred from booking v1. Recurring
booking series, occurrence rules and recurrence-specific exceptions are future
product work; see [`ROADMAP.md`](ROADMAP.md). No recurrence model or API is part
of this MVP. Interval-based discovery stays within the BE-013 contract; slot
generation and alternative suggestions require a separately approved API scope.

### 9.7 Maintenance conflict behaviour

Maintenance blocks availability and conflicts with bookings that reserve
the resource. If a proposed maintenance interval overlaps an approved
booking, reject the maintenance schedule until the affected booking is
explicitly resolved. Never silently invalidate or cancel an approved
booking.

### 9.8 Availability service contract

Booking approval and future maintenance writers must share one
availability source of truth and coordinate on the same Resource row.
The backend contract is:

- `lock_resources_for_availability(resource_ids)` requires an active
  `transaction.atomic()` block, locks Resource rows in deterministic ID
  order, and returns the locked resources with campus and institution
  state loaded.
- `assert_resource_available(resource_id, start_at, end_at, ...)` requires
  that resource lock and an aware, positive interval. It checks other
  approved booking intervals and blocking maintenance intervals
  (`scheduled` and `in_progress`), using half-open overlap semantics.
- Pending bookings are not availability blockers. PostgreSQL's approved
  booking exclusion constraint remains the final guard against concurrent
  booking overlaps.
- Maintenance scheduling must acquire the same Resource lock and perform
  its conflict checks before writing. Do not introduce a shared
  occupancy table.

BE-003 supplies the minimal `MaintenanceRecord` persistence needed for
these queries. BE-004 implements maintenance lifecycle operations and
must reuse this contract.

### 9.9 Maintenance API boundary

Maintenance writes are exposed through tenant-scoped endpoints backed by
domain services. The collection supports filtered listing (`campus_id`,
`resource_id`, `status`, `start_from`, `end_to`), ordering, search, and create;
detail is read-only and exposes immutable `MaintenanceEvent` history alongside
creator and location metadata. Unconfigured campus timezones return
`campus_timezone_not_configured`. Rescheduling and state transitions use explicit
action endpoints. Do not expose generic `PATCH` or `DELETE` operations that can
bypass lifecycle validation, availability checks, or event history.

------------------------------------------------------------------------

## 10. Notifications

### 10.1 MVP channels

-   In-app notifications.
-   Email notifications.

Both channels are implemented: BE-009 for in-app records and the notification
API, BE-010 for email delivery.

### 10.2 Notification events and recipients (confirmed)

Notifications are derived from immutable `BookingEvent` records, never from
view code, so a transition that rolls back produces nothing.

  ---------------------------------------------------------------------------------------
  Source event                Notification type        Recipients
  --------------------------- ------------------------ ----------------------------------
  `booking_created`           `booking_submitted`      Active Institution Admins of the
                                                       institution plus active Campus
                                                       Managers assigned to the booking's
                                                       campus; the acting user is excluded

  `booking_approved`          `booking_approved`       The requester

  `booking_rejected`          `booking_rejected`       The requester; the message carries
                                                       the rejection reason

  `booking_cancelled`         `booking_cancelled`      The requester

  `amendment_requested`       `amendment_requested`    The same reviewer set as a new
                                                       booking

  `amendment_approved` /      `amendment_approved` /   The requester
  `amendment_rejected`        `amendment_rejected`
  ---------------------------------------------------------------------------------------

Recipient resolution rules:

-   Reviewer notifications require an `active` membership on an `active`
    institution and an active user. Institution Admins are institution-wide;
    Campus Managers must have a `MembershipCampus` assignment for the
    booking's campus.
-   The requester is resolved through `booking.requester_membership`, so the
    tenant context is the one the booking was made in. A suspended membership
    or inactive user receives nothing.
-   The actor of the event never notifies themselves.
-   Maintenance notices and booking reminders remain out of scope until a
    scheduler exists.

### 10.3 In-app notification contract (BE-009)

Creation:

1. The booking or maintenance service writes its `BookingEvent` inside the
   business transaction.
2. `_record_event` schedules `notify_booking_event(event_id)` with
   `transaction.on_commit`, importing the notifications service lazily to keep
   the app dependency one-directional.
3. The callback resolves recipients, formats the interval in the campus
   timezone (falling back to UTC when unconfigured), and creates one
   `Notification` per recipient with `get_or_create` on `(user, source_event)`.
4. Failures are logged and swallowed: notification problems must never fail a
   committed booking.

API (user-owned, no `X-Institution-ID` required, authenticated users only):

- `GET /api/v1/notifications/` --- the caller's notifications only, filterable
  by `is_read` and `type`, searchable on `message`, ordered newest first, and
  paginated like every other list.
- `POST /api/v1/notifications/{id}/read/` --- marks one of the caller's own
  notifications read; idempotent, returns the notification. Another user's id
  returns `404`.
- `POST /api/v1/notifications/read-all/` --- marks every unread notification of
  the caller read and returns `{"updated": n}`.
- `GET /api/v1/notifications/unread-count/` --- `{"unread_count": n}` for the
  unread badge.

Notification deletion, preferences and retention policy remain out of scope.

### 10.4 Email delivery pipeline contract (BE-010)

Ordering:

1. The booking transaction commits.
2. The `on_commit` callback creates the `Notification` rows.
3. Each new notification immediately creates one `EmailDelivery` row
   (`pending`) using the recipient address captured at creation time, then
   sends it synchronously.
4. A failed send records `status = failed`, increments `attempts`, stores a
   truncated error and logs a warning. Nothing is raised to the caller, and no
   booking state changes.

Retry:

- `python manage.py send_pending_emails [--limit N]` re-sends `pending` and
  `failed` deliveries oldest first, incrementing `attempts` and updating
  `last_error`. `sent` rows are never re-sent, so retries are idempotent.
- Invitation email uses the same SMTP configuration and is sent after the
  invitation transaction commits.
- Invitation delivery attempts are persisted separately from notification
  `EmailDelivery` rows. Each attempt records recipient, pending/sent/failed
  status, attempt count, safe error class and timestamps. Do not persist the
  invitation token, URL or email body. A failed delivery is visible in the
  invitation API and admin; the supported retry is resend, which rotates the
  single-use token and creates a fresh attempt.

Configuration (environment, documented in `backend/.env.example`):

- `EMAIL_BACKEND` --- console backend in development, SMTP in production.
- `EMAIL_HOST`, `EMAIL_PORT` (default 587), `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` (default on), `EMAIL_TIMEOUT`
  (default 10 seconds).
- `DEFAULT_FROM_EMAIL` and `FRONTEND_BASE_URL` for message bodies and links.

A provider-agnostic SMTP configuration is the confirmed v1 decision (D-16).
Delivery is synchronous after commit; a durable worker, scheduled reminders and
provider APIs stay out of the MVP stack. Do not claim reliable scheduled
reminders until a scheduler exists.

------------------------------------------------------------------------

## 11. Analytics and reporting

Analytics are MVP scope, but the first release should calculate them
from operational records rather than introduce a separate analytics
platform.

### 11.1 Initial reports

-   Resource utilisation.
-   Most-used resources.
-   Least-used resources.
-   Peak booking periods.
-   Campus activity reports.

### 11.2 Metric definitions --- proposed

  -----------------------------------------------------------------------
  Metric                              Proposed definition
  ----------------------------------- -----------------------------------
  Approved booking count              Number of approved bookings in the
                                      selected reporting period

  Booked hours                        Sum of durations of approved
                                      bookings in the period

  Resource utilisation                Approved booked hours ÷ bookable
                                      available hours × 100

  Most-used resource                  Resource with the highest approved
                                      booked hours in the period

  Least-used resource                 Active resource with the lowest
                                      approved booked hours, with
                                      zero-use resources included

  Peak booking period                 Time bucket with the highest
                                      approved booked hours or booking
                                      count; choose one consistently

  Campus activity                     Aggregated booking counts/hours
                                      grouped by campus
  -----------------------------------------------------------------------

These are proposed definitions, not definitions supplied by the SRS.
Confirm the institution's interpretation before publishing reports.

### 11.3 Important analytics caveats

-   Define the denominator for available hours, including opening hours,
    holidays, closures, and maintenance.
-   Avoid treating cancelled and rejected bookings as actual
    utilisation.
-   Decide whether pending bookings appear in a separate demand metric.
-   Avoid double-counting overlapping intervals.
-   For resources with no meaningful capacity or operating schedule,
    define whether utilisation is measured or marked unavailable.
-   Scope every report to the viewer's institution and, where
    appropriate, campus.
-   Use timezone-aware reporting boundaries.

### 11.4 MVP implementation

Use Django ORM aggregation and database queries initially. Add indexes
and inspect query plans for expensive reports. Cache only after
measurement demonstrates a need.

**MVP v1 reporting decision (2026-12-06):** the first release reports approved
booking counts, booked hours, most/least-used resources, peak periods and
campus activity only. The utilisation percentage is deferred because no
opening-hour, closure or holiday calendars exist to define available hours;
D-14's denominator question is postponed, not answered, until that phase.

### 11.5 Analytics API contract (BE-011)

Read-only endpoints under `/api/v1/analytics/`. Each requires authentication and
an `active` Institution Admin or Campus Manager membership on an active
institution; Lecturers and Students receive `403`, and platform-admin status
grants no tenant bypass.

  ------------------------------------------------------------------------------------
  Endpoint                          Returns
  --------------------------------- --------------------------------------------------
  `GET /analytics/overview/`        Active resources, approved bookings, booked
                                    hours, pending demand and the window; metadata
                                    `"utilisation": "deferred"`

  `GET /analytics/resources/`       One row per active resource with approved
                                    booking count and booked hours; supports
                                    `ordering` and `limit`

  `GET /analytics/peak-periods/`    Weekday x hour buckets in campus-local time and
                                    the single peak bucket

  `GET /analytics/campuses/`        Approved booking count and booked hours per
                                    campus in scope
  ------------------------------------------------------------------------------------

Common query parameters: `start` and `end` (offset-aware ISO-8601, defaulting to
the last 30 days ending now, maximum window 366 days), `campus_id`,
`building_id` and `resource_type_id`. `ordering` accepts `booked_hours`,
`-booked_hours`, `resource_name` or `-resource_name` with a deterministic
resource-name tiebreak; `limit` is a positive integer.

Metric rules for v1:

- Approved booking count counts approved bookings whose interval intersects the
  window; booked hours sum approved durations clipped to the window and rounded
  to two decimals. Adjacent bookings contribute nothing and are not counted.
- Rejected, cancelled and maintenance intervals never contribute. Pending
  bookings appear only as `pending_demand` in the overview.
- Active resources with zero approved bookings report zero values and sort into
  the least-used ordering.
- Peak buckets always use each booking's campus timezone, never the server or
  browser timezone; the highest bucket wins and ties resolve to the earliest
  weekday/hour. An unconfigured campus timezone returns `400` with the shared
  code `campus_timezone_not_configured` and no partial report.
- No utilisation percentage, available hours or denominator is exposed in v1.

Errors follow the existing domain shape `{"code", "detail"}`:
`invalid_analytics_query` (`400`) for malformed windows, UUIDs, ordering or
limits, and `analytics_not_found` (`404`) for campus, building or resource-type
identifiers outside the caller's scope, including other institutions' ids.

Queries live in `apps/analytics/selectors.py` and use ORM aggregation with
Python clipping only. No models or warehouse are added. The overview endpoint
runs four queries (membership, scoped resources, approved rows, pending count);
the approved-booking exclusion index and existing resource/campus indexes serve
these filters, so no new index was added.

------------------------------------------------------------------------

## 12. REST API design

### 12.1 API conventions

Recommended base path:

``` text
/api/v1/
```

Use JSON request and response bodies.

Conventions:

-   Plural resource names.
-   Consistent pagination.
-   Consistent filtering and ordering.
-   Explicit status codes.
-   Stable error response format.
-   Server-side validation for every write.
-   No business-critical rules implemented only in React.
-   Version the API from the beginning.

### 12.2 Proposed endpoint groups

The exact request/response schemas should be written alongside
serializers and tests.

  -------------------------------------------------------------------------------------------------
  Module                              Example endpoints
  ----------------------------------- -------------------------------------------------------------
  Authentication                      `POST /auth/token/`, `POST /auth/token/refresh/`,
                                      `POST /auth/logout/`, `POST /auth/password-reset/`

  Current user/context                `GET /users/me/`, `GET /memberships/`,
                                      `POST /active-institution/` (if active context is explicit)

  Institutions                        `GET /institutions/{id}/`,
                                      `PATCH /institutions/{id}/`

  Memberships                         `GET /memberships/`, `GET /memberships/{id}/`,
                                      `PATCH /memberships/{id}/`,
                                      `POST /memberships/{id}/suspend/`,
                                      `POST /memberships/{id}/reactivate/`

  Audit events                        `GET /audit-events/?action=&object_type=&object_id=`

  Campuses                            `GET /campuses/`, `POST /campuses/`, `GET /campuses/{id}/`,
                                      `PATCH /campuses/{id}/`

  Buildings                           `GET /buildings/`, `POST /buildings/`,
                                      `GET /buildings/{id}/`, `PATCH /buildings/{id}/`

  Resource types                      `GET /resource-types/`, `POST /resource-types/`,
                                      `PATCH /resource-types/{id}/`

  Resources                           `GET /resources/`, `POST /resources/`,
                                      `GET /resources/{id}/`, `PATCH /resources/{id}/`

  Resource features                   `GET /resource-features/`, `POST /resource-features/`,
                                      resource-feature assignment endpoints

  Availability                        `GET /bookings/availability/?resource_id=...&start_at=...&end_at=...`

  Bookings                            `GET /bookings/`, `POST /bookings/`, `GET /bookings/{id}/`,
                                      `PATCH /bookings/{id}/` (pending only),
                                      `POST /bookings/{id}/cancel/`

  Booking review                      `POST /bookings/{id}/approve/`, `POST /bookings/{id}/reject/`
                                      (rejection requires a reason)

  Approved-booking amendments         `POST /bookings/{id}/amendments/`,
                                      `POST /bookings/{id}/amendments/{amendment_id}/approve/`,
                                      `POST /bookings/{id}/amendments/{amendment_id}/reject/`

  Maintenance                         `GET /maintenance/`, `POST /maintenance/`,
                                      `GET /maintenance/{id}/`,
                                      `POST /maintenance/{id}/reschedule/`,
                                      `POST /maintenance/{id}/start/`,
                                      `POST /maintenance/{id}/complete/`,
                                      `POST /maintenance/{id}/cancel/`

  Notifications                       `GET /notifications/`,
                                      `POST /notifications/{id}/read/`,
                                      `POST /notifications/read-all/`,
                                      `GET /notifications/unread-count/`

  Analytics                           `GET /analytics/overview/`, `GET /analytics/resources/`,
                                      `GET /analytics/peak-periods/`, `GET /analytics/campuses/`
                                      (no `/analytics/utilisation/` in v1)
  -------------------------------------------------------------------------------------------------

Maintenance route structure, filters, detail event history, and
`campus_timezone_not_configured` handling are confirmed for BE-004, and the
BE-006 maintenance frontend consumes them. Booking routes are
implemented in BE-005 and delegate lifecycle operations to the domain
services. Booking state and reviewer fields are never writable through
generic `PATCH`; only pending bookings can be edited by their requester.
Booking lists and detail queries are scoped to active institution and
campus access before pagination. Requesters see their own bookings, while
Institution Admins and assigned Campus Managers may review within scope.
Availability reports free only when neither approved bookings nor blocking
maintenance overlaps the requested interval.

Implemented in the repository: authentication, current-user context, institution
settings (`GET/PATCH /institutions/{id}/`), campuses,
buildings, campus assignments, membership administration (list, detail, role
change, suspend/reactivate), immutable membership and institution-settings audit
events, invitations, resources,
resource types, resource features, bookings, booking review, booking
amendments, availability, maintenance, notifications (including the unread
count), analytics reporting, non-enumerating password reset and scoped
login/reset throttling. The membership administration screen (FE-007) is
implemented and committed as `f5ac043`.
The ordered backend gap register with frontend dependencies
lives in `STATUS.md` section 8.1.

### 12.3 HTTP status guidance

  -----------------------------------------------------------------------
  Status                              Use
  ----------------------------------- -----------------------------------
  `200 OK`                            Successful read or update

  `201 Created`                       Resource created

  `204 No Content`                    Successful action with no response
                                      body

  `400 Bad Request`                   Invalid request data

  `401 Unauthorized`                  Missing or invalid authentication

  `403 Forbidden`                     Authenticated but not permitted

  `404 Not Found`                     Resource does not exist or is not
                                      visible in the caller's scope

  `409 Conflict`                      Booking or maintenance interval
                                      conflicts with existing state

  `429 Too Many Requests`             Rate limit exceeded, if configured
  -----------------------------------------------------------------------

For tenant isolation, returning `404` for an object outside the caller's
scope can avoid confirming its existence. Apply this consistently.

### 12.4 Example booking request

``` json
{
  "resource_id": "resource-uuid",
  "start_at": "2027-02-10T09:00:00+03:00",
  "end_at": "2027-02-10T11:00:00+03:00",
  "purpose": "Project group meeting"
}
```

The client must not supply authoritative fields such as requester,
institution ownership, approval status, reviewer, or audit actor. The
backend derives these from authenticated context.

The cancellation action requires a non-empty reason. Booking and
amendment rejection actions require a non-empty reason. Booking
timestamps must include an explicit offset that is valid for the
resource campus's timezone at that instant.

### 12.5 Example conflict response

``` json
{
  "detail": "The resource is no longer available for the requested time.",
  "code": "booking_conflict"
}
```

Do not expose another user's booking details in a conflict response.

------------------------------------------------------------------------

## 13. Django backend structure

Recommended starting structure:

``` text
unispace/
├── backend/
│   ├── manage.py
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── development.py
│   │   │   └── production.py
│   │   ├── urls.py
│   │   ├── asgi.py
│   │   └── wsgi.py
│   ├── apps/
│   │   ├── accounts/
│   │   ├── institutions/
│   │   ├── resources/
│   │   ├── bookings/
│   │   ├── maintenance/
│   │   ├── notifications/
│   │   └── analytics/
│   ├── tests/
│   ├── requirements/
│   │   ├── base.txt
│   │   ├── development.txt
│   │   └── production.txt
│   └── .env.example
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   ├── api/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   ├── dashboard/
│   │   │   ├── institutions/
│   │   │   ├── resources/
│   │   │   ├── bookings/
│   │   │   ├── maintenance/
│   │   │   ├── notifications/
│   │   │   └── analytics/
│   │   ├── layouts/
│   │   ├── routes/
│   │   ├── theme/
│   │   └── main.jsx
│   ├── .env.example
│   └── package.json
├── docs/
│   ├── architecture/
│   ├── api/
│   └── decisions/
├── .gitignore
└── README.md
```

This is a proposed structure. Start with only the apps needed for the
first vertical slice; do not create empty modules just to match the
tree.

### 13.1 Django app ownership

  -----------------------------------------------------------------------
  App                                 Owns
  ----------------------------------- -----------------------------------
  `accounts`                          Custom User, authentication
                                      integration, platform role and
                                      identity-related logic

  `institutions`                      Institution, InstitutionMembership,
                                      Campus, Building and institutional
                                      configuration

  `resources`                         ResourceType, Resource,
                                      ResourceFeature and discovery

  `bookings`                          Booking model, booking lifecycle,
                                      approval and conflict prevention

  `maintenance`                       MaintenanceRecord and resource
                                      blocking rules

  `notifications`                     Notification persistence and
                                      channel adapters

  `analytics`                         Read-only reporting queries and
                                      metric aggregation
  -----------------------------------------------------------------------

Avoid circular app dependencies. For example, `bookings` may reference
`resources` and `accounts`; `analytics` should consume domain models
rather than become the owner of operational data.

### 13.2 Where business logic belongs

-   Models: local invariants and small model-level behaviour.
-   Serializers: request/response validation and representation.
-   Permissions: reusable authorisation rules.
-   Services/domain operations: multi-model transactions and workflows,
    especially booking approval and maintenance scheduling.
-   Views/viewsets: HTTP orchestration, not large blocks of business
    logic.
-   Selectors/query modules: reusable read queries and scoped reporting.

Do not create an abstraction layer for every single field. Introduce
services where there is a real workflow or invariant to protect.

------------------------------------------------------------------------

## 14. React frontend structure and behaviour

### 14.1 Main application areas

-   Login and authentication.
-   Role-aware dashboard.
-   Institution and campus administration.
-   Building management.
-   Resource directory and filters.
-   Resource detail and availability.
-   Booking creation and booking history.
-   Booking approval queue.
-   Maintenance scheduling.
-   Notifications.
-   Analytics and reports.

### 14.2 Frontend responsibilities

-   Present information and collect user input.
-   Provide useful client-side validation and feedback.
-   Hide or disable actions the user is unlikely to be allowed to
    perform.
-   Handle loading, empty, success, and error states.
-   Refresh relevant data after successful mutations.
-   Keep API and authentication logic centralised.

The backend remains authoritative for permissions and validation.

### 14.3 Axios client

Use one configured Axios instance for:

-   API base URL.
-   JSON headers.
-   Access-token attachment.
-   Consistent error handling.
-   Refresh-token flow, if implemented.

Avoid duplicating token logic in individual components. Prevent infinite
refresh loops and handle expired/invalid refresh tokens by clearing the
local authenticated state and redirecting to login.

### 14.4 Role-aware navigation

Navigation should reflect the authenticated user's active institution
membership and permissions. This is a usability feature, not an
authorisation mechanism.

------------------------------------------------------------------------

## 15. Security and privacy requirements

UniSpace may store institutional user data and booking activity. Treat
tenant isolation and access control as core requirements.

### 15.1 Minimum security baseline

-   HTTPS in deployed environments.
-   Django password hashing.
-   Secure secret management through environment variables.
-   No secrets committed to Git.
-   Strict CORS allowlist for known frontend origins.
-   Appropriate CSRF protection for cookie-based authentication.
-   Short-lived access tokens and a documented refresh strategy.
-   Rate limiting for login and password reset endpoints, implemented as
    scoped DRF throttles backed by the shared database cache table.
-   Server-side role, institution, and campus checks.
-   Input validation and safe error responses.
-   Audit records for sensitive administrative actions.
-   Dependency updates and vulnerability review.
-   Database backups and a tested restore procedure.
-   Production `DEBUG=False`, secure host configuration, and secure
    cookies.
-   Avoid logging passwords, tokens, or sensitive personal information.

### 15.2 Data minimisation

Collect only information required to operate the platform. Define
retention and deletion rules for user accounts, bookings, audit events,
and notifications before production use.

### 15.3 Kenyan operating context

If UniSpace is deployed in Kenya, assess applicable obligations under
the Data Protection Act, 2019 and related regulations. Determine
controller/processor roles, lawful basis, notices, data-subject rights,
retention, processor agreements, and cross-border hosting implications
with qualified legal/privacy advice. This document is not legal advice.

### 15.4 Administrative security

-   Super Admin access should be tightly restricted.
-   Role changes should be audited.
-   Institution Admins must not grant platform-level privileges.
-   Campus Managers must not manage campuses outside their assigned
    scope.
-   Sensitive administrative operations should require explicit
    permission checks even if the UI hides the action.

------------------------------------------------------------------------

## 16. Testing strategy

Testing is a release requirement, not a final polishing step.

### 16.1 Backend tests

**Accounts and permissions** - Login succeeds with valid credentials. -
Invalid credentials are rejected. - Inactive users cannot authenticate
or access protected operations. - Each role receives only permitted
actions. - A user cannot access another institution's records. - A
Campus Manager cannot manage an unassigned campus. - Users cannot access
tenant APIs for pending or suspended institutions, even with active
memberships. - A platform superuser without an explicit active
institution membership cannot access tenant data. - Institution Admins
can invite users within their institution. - Campus Managers can invite
only Students and Lecturers within assigned campuses. - A user cannot
elevate their own role.

**Institution hierarchy** - Campus must belong to the selected
institution. - Building must belong to the selected campus. - Resource
must belong to a valid building. - Cross-institution relationships are
rejected.

**Resources** - Resource creation validates required fields. - Inactive
resources cannot receive new bookings. - Search and filters return only
authorised records. - Capacity and feature filters behave correctly.

**Bookings** - Valid booking can be created only for a future interval
with positive duration, a valid active requester membership, and a
resource in the same institution. Test mismatched memberships/resource
tenants. Naive timestamps and campus-inconsistent offsets are rejected;
valid timezone-aware inputs are normalized to UTC and campus timezone
drives display. Adjacent half-open intervals do not conflict. Pending
requests do not block each other; only approved bookings block
availability. Approval checks institution/campus reviewer scope,
disallows self-approval, and re-checks current availability. A conflict
returns HTTP `409` with code `booking_conflict` and leaves the request
pending. Requesters can edit only their own pending bookings; edits are
fully revalidated, stay pending, cannot set protected fields, and are
audited. Approved changes use separate `BookingAmendment` records and
approval; the original interval remains blocking until approval, and an
amendment requester cannot approve their own amendment. Requesters and
authorized Institution Admins/Campus Managers can cancel before start
only, with a required reason and audit record; cancellation at/after
start is rejected. Rejections also require a reason and audit record.
Cancelled bookings stop blocking immediately. Past approved bookings
are not automatically completed. Platform booking-limit ceilings are
four hours maximum duration and 60 days maximum advance; institution and
campus settings may only tighten them. Test both ceilings and stricter
overrides at their boundaries. Concurrent approval attempts cannot create
overlapping approved bookings.

**Maintenance** - Invalid maintenance intervals are rejected. Maintenance
blocks conflicting bookings. Scheduling maintenance that overlaps an
approved booking is rejected until the booking is explicitly resolved;
no booking is silently invalidated or cancelled. Completed/cancelled
maintenance stops blocking availability where appropriate.

**Notifications and analytics** - Correct users receive in-app
notifications. - Email failure does not roll back a committed booking. -
Analytics exclude statuses according to the agreed definitions. -
Reports enforce tenant and campus scope.

### 16.2 Concurrency testing

Use PostgreSQL in integration tests for exclusion constraints and
transaction behaviour. SQLite is not a substitute for PostgreSQL when
verifying PostgreSQL-specific range/exclusion constraints.

Create tests that submit overlapping approval attempts concurrently and
assert that no more than one blocking booking succeeds.
Also race booking approval against maintenance scheduling and assert
that a resource can never end up with both intervals active.

### 16.3 Frontend tests

At minimum, test:

-   Authentication and logout states.
-   Protected routes.
-   Role-aware navigation.
-   Form validation and API error display.
-   Resource filtering.
-   Booking submission and conflict feedback.
-   Approval/rejection actions.
-   Loading, empty, and failure states.

### 16.4 End-to-end tests

Before the first usable release, test a complete workflow:

1.  Super Admin creates an institution.
2.  Institution Admin is provisioned.
3.  Institution Admin creates a campus and building.
4.  Campus Manager is assigned.
5.  Campus Manager creates a resource.
6.  Student or lecturer discovers the resource.
7.  User submits a booking request.
8.  Authorised manager approves or rejects it.
9.  Requester sees the updated status and notification.
10. Analytics reflect the resulting booking according to the agreed
    metric definition.

------------------------------------------------------------------------

## 17. Deployment and environments

### 17.1 Environments

Maintain separate development and production configuration. A staging
environment is recommended before onboarding real institutions.

  Environment         Purpose
  ------------------- ----------------------------------------------------
  Local development   Daily implementation and testing
  Staging             Production-like integration and acceptance testing
  Production          Real institutional use

### 17.2 Environment variables

Backend `.env.example` should document names, not real secrets. Initial
variables may include:

``` dotenv
DJANGO_SECRET_KEY=
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=
DATABASE_URL=
DATABASE_SSL_REQUIRE=False
DATABASE_CONN_MAX_AGE=600
CORS_ALLOWED_ORIGINS=
CSRF_TRUSTED_ORIGINS=
JWT_ACCESS_TOKEN_LIFETIME_MINUTES=
JWT_REFRESH_TOKEN_LIFETIME_DAYS=
EMAIL_BACKEND=
EMAIL_HOST=
EMAIL_PORT=
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=
EMAIL_TIMEOUT=
DEFAULT_FROM_EMAIL=
FRONTEND_BASE_URL=
INVITATION_EXPIRY_DAYS=
PASSWORD_RESET_TIMEOUT=
AUTH_LOGIN_THROTTLE_RATE=
AUTH_PASSWORD_RESET_THROTTLE_RATE=
AUTH_PASSWORD_RESET_CONFIRM_THROTTLE_RATE=
SECURE_HSTS_SECONDS=
```

Frontend `.env.example`:

``` dotenv
VITE_API_BASE_URL=
```

Do not commit `.env` files containing credentials. Validate required
production settings at startup. Production requires `DJANGO_DEBUG=False`,
`DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL`, HTTPS CORS/CSRF
origins and `FRONTEND_BASE_URL`; it refuses the console mail backend. Configure
SMTP host and a valid port when using Django's SMTP backend. PostgreSQL SSL is
required in production. HSTS subdomain and preload flags stay disabled until
the production domain and every subdomain have been reviewed.

### 17.3 Deployment checklist

**Backend --- Render** - Configure build and start commands. - Install
dependencies from locked/controlled requirement files. - Set environment
variables. - Run migrations as a controlled release step. - Configure
allowed hosts, CORS, CSRF and HTTPS settings. - Configure health checks
and application logs. - Verify static/admin assets if Django admin is
used.

Before serving traffic in each environment, run `python manage.py migrate`,
then `python manage.py createcachetable` for the database-backed authentication
throttle cache. The health endpoint is `GET /health/`; it checks database
connectivity and returns only generic status information.

**Database --- Neon** - Create separate development/staging/production
databases or branches as appropriate. - Use a least-privilege
application database role. - Configure connection settings and SSL as
required. - Confirm connection pooling compatibility with the Django
deployment. - Establish backup and restore expectations. - Verify
support for the PostgreSQL extension required by the chosen booking
exclusion constraint.

**Frontend --- Vercel** - Configure the production API base URL. -
Configure SPA route fallback if required by the router. - Restrict
production origins in backend CORS settings. - Ensure no server secrets
are exposed through `VITE_` variables.

### 17.4 Operational readiness

Before real users are onboarded, define:

-   Backup frequency and recovery objectives.
-   Monitoring and alerting.
-   Error tracking.
-   Log retention and access.
-   Database migration and rollback procedure.
-   Incident response owner.
-   Support and institution onboarding process.

The SRS mentions 99% uptime and 500+ concurrent users. These are
targets, not demonstrated capabilities. Validate them with load tests
and an operational plan before making them service commitments.

------------------------------------------------------------------------

## 18. Implementation roadmap

Build in vertical slices so each phase produces working, testable
functionality. This is the original target roadmap; consult `STATUS.md` for
what is currently implemented and independently verified.

### Phase 0 --- Repository and engineering foundation

-   Create repository and README.
-   Agree on branch and commit conventions.
-   Initialise Django backend and React/Vite frontend.
-   Configure PostgreSQL locally.
-   Add environment examples and `.gitignore`.
-   Establish formatting, linting, and test commands.
-   Create initial CI checks.

**Exit criteria:** Both applications run locally; backend connects to
PostgreSQL; automated checks run.

### Phase 1 --- Identity and tenant foundation

-   Create custom Django User model before initial migrations.
-   Implement Institution and InstitutionMembership.
-   Implement platform Super Admin handling.
-   Implement JWT authentication.
-   Implement membership and tenant-scoped permission utilities.
-   Add cross-tenant access tests.
-   Bootstrap institution creation and first-admin provisioning through
    Django Admin; do not expose institution creation to ordinary tenant
    users.
-   Enforce active institution status for every tenant-scoped API and
    deny access for pending or suspended institutions.
-   Enforce the defined institution-wide and campus-scoped invitation
    roles when implementing user provisioning.

**Exit criteria:** A user can authenticate and access only active
institution(s) and role-scoped resources they are authorised to access.
Pending and suspended institutions deny tenant API access. Platform
superuser status alone grants no tenant access. The initial institution
and first Institution Admin can be provisioned through Django Admin.

### Phase 2 --- Institution hierarchy and resources

-   Implement campuses and buildings.
-   Implement resource types, resources, and features.
-   Implement campus assignments for Campus Managers.
-   Implement resource search and filters.
-   Add lifecycle/deactivation rules.

**Exit criteria:** An authorised institution team can configure its
campus hierarchy and manage discoverable resources.

### Phase 3 --- Booking engine

-   Implemented: booking model, lifecycle services, tenant-scoped REST APIs,
    availability queries and PostgreSQL approved-booking exclusion constraint.
-   Implemented: maintenance intervals and transactional conflict checks using
    shared Resource-row locking.
-   Implemented: approval, rejection, cancellation, pending-request edits,
    approved-booking amendments and immutable booking history.
-   Implemented and locally verified: requester and reviewer workspaces,
    campus-local time handling, validation/conflict feedback and API-driven
    lifecycle actions.
-   Remaining: integrated staging end-to-end acceptance and release checks.

**Backend and frontend implementation exit criteria:** Met locally. PostgreSQL
overlap and booking-versus-maintenance concurrency protections have regression
coverage; authorized requester and reviewer workflows are implemented. Staging
end-to-end acceptance remains open before release acceptance.

### Phase 4 --- Maintenance and notifications

-   Implemented: maintenance scheduling/lifecycle and immutable history,
    shared availability protection, in-app booking notifications, post-commit
    email delivery, recorded delivery state and command-driven retry.
-   Implemented: invitation email failure visibility with token-rotating resend.
-   Implemented: notification center frontend (FE-003).
-   Remaining: staging SMTP verification and operational monitoring.
-   Reminders remain out of scope until a reliable scheduler is selected.

**Backend exit criteria:** Met in BE-004/009/010; complete the frontend and
staging checks before treating the end-user workflow as release-ready.

### Phase 5 --- Analytics and dashboards

-   Implemented: read-only overview, booked-hours/counts, resource usage,
    campus activity and peak-period reports with tenant/campus authorization.
-   D-14 remains deferred: do not report a utilisation percentage until
    opening-hour/calendar denominators are defined.
-   Implemented: analytics workspace frontend (FE-004).
-   Remaining: staging validation.

**Backend exit criteria:** Met in BE-011; frontend and staging acceptance
remain.

### Phase 6 --- Frontend completion and release hardening

Frontend work should progress alongside backend phases, but complete the
end-to-end workflows here:

-   Implemented: authentication, role-aware navigation, resource and
    maintenance workflows, invitation acceptance/management, requester and
    reviewer booking, notifications, analytics, password-reset screens,
    institution settings and membership administration (FE-007 committed as
    `f5ac043`).
-   Implemented locally: availability-aware resource discovery (BE-013) and its
    campus-timezone frontend filter. Integrated staging verification remains.
-   Complete responsive/accessibility review and end-to-end workflow tests.
-   Complete staging deployment, production configuration verification,
    security review, backup/restore test and load testing.

**Exit criteria:** The agreed MVP workflows work end to end in staging
and release blockers are resolved.

------------------------------------------------------------------------

## 19. Open decisions register

These questions should be resolved before the relevant implementation
phase. Do not silently convert assumptions into product policy.

  -----------------------------------------------------------------------------------------
  ID                Decision required           Recommended starting      Needed by
                                                point                     
  ----------------- --------------------------- ------------------------- -----------------
  D-01              Can a user belong to        Support multiple          Phase 1
                    multiple institutions?      memberships in the data   
                                                model                     

  D-02              Can a user hold multiple    One role per membership   Phase 1
                    roles within one            initially; revisit if     
                    institution?                required                  

  D-03              How are users               Institution Admin         Phase 1
                    registered/provisioned?     invitation/provisioning   
                                                initially                 

  D-04              How is institutional login  Institution selection or  Phase 1
                    identified?                 institution-specific      
                                                sign-in URL; SSO later    

  D-05              Can a user book resources   Scope by institution      Phase 1
                    at every campus?            membership; add campus    
                                                restrictions only where   
                                                policy requires           

  D-06              Do pending bookings block availability? No; pending do not block; re-check at approval. Phase 3

  D-07              Who approves bookings? Assigned-campus Campus Managers; Institution Admins institution-wide. Phase 3

  D-08              Can requesters edit pending bookings? Yes; fully revalidate, keep pending, and audit edits. Phase 3

  D-09              Who may cancel and when? Requesters and scoped admins before start; reason required. Phase 3

  D-10              What if maintenance overlaps an approved booking? Reject schedule until booking is resolved. Phase 3

  D-11              Are resource types global or institution-configurable? Global defaults; institutional configuration if needed. Phase 2

  D-12              Individual assets or quantity booking? One identifiable resource per booking; quantity pools deferred. Phase 2

  D-13              Opening hours and booking limits? Calendars deferred; platform caps 4 hours/60 days; institution/campus may only tighten. Phase 3

  D-14              What are utilisation definitions? Resolved for v1: report approved booked hours/counts and peak periods; defer utilisation percentage until opening-hour calendars define a denominator. Phase 5

  D-15              What timezone applies? Require a deliberately configured campus IANA timezone; store UTC; no universal default. Phase 3
  D-16              Which email provider will   Resolved: provider-agnostic SMTP;
                    be used?                    post-commit delivery with recorded
                                                state and command-driven retry. Phase 4

  D-17              What is the password reset  Resolved: non-enumerating
                    and account recovery        email reset, single-use
                    policy?                     60-minute token

  D-18              What are data retention and Obtain institutional and  Before production
                    deletion rules?             legal approval            

  D-19              What are subscription plans Keep billing outside MVP  Future
                    and billing rules?                                    

  D-20              What isolation/hosting      Shared-schema baseline;   Before onboarding
                    commitments are required by reassess against          customers
                    customers?                  contracts and compliance  
  -----------------------------------------------------------------------------------------

### Phase 1 decisions for the MVP

The following starting decisions are confirmed for the first implementation:

- **D-01:** A user may belong to multiple institutions.
- **D-02:** A user has one role per institution membership. Staff/Lecturer uses
  the existing Lecturer role; a separate Staff role is out of MVP scope.
- **D-03:** Self-registration is disabled. Institution users are provisioned
  by invitation. The platform Super Admin creates the institution and its
  first Institution Admin through Django Admin. The Institution Admin may
  invite/manage users across their institution. A Campus Manager may invite
  only Students and Lecturers within assigned campus scope and cannot grant
  Institution Admin or Campus Manager roles. The invitation must be
  associated with a campus assigned to the inviting manager; this scopes the
  inviter's authority, not the invited user's access. Student and Lecturer
  memberships remain institution-wide under D-05. Invited users must accept
  before their membership becomes active.
- **D-04:** Users authenticate with email and password. A user with multiple
  active memberships selects context with the `X-Institution-ID` request
  header; the server validates it against active memberships. SSO is deferred.
- **D-05:** Students and Lecturers may operate across all campuses in their
  active institution. Campus Managers are limited to campuses assigned
  through `MembershipCampus`.
- **Tenant status gate:** Only `active` institutions grant tenant-scoped API
  access. Both `pending` and `suspended` institutions deny that access,
  regardless of membership status, with HTTP `403 Forbidden` when selected
  by `X-Institution-ID`. Invalid or unknown institution IDs and active
  institutions the user does not belong to remain `404 Not Found`; this
  preserves tenant-existence privacy without conflating lifecycle denial
  with a missing institution.
- **Platform/tenant boundary:** Superuser or platform-admin status does not
  bypass tenant membership or campus scoping. To test tenant workflows, a
  platform administrator must also have an explicit active membership in the
  target active institution.
- **D-17:** Password recovery will use Django's time-limited, single-use
  email-reset flow with generic responses. Email delivery must be configured
  before production; recovery endpoints are not part of this initial login
  slice.

### Phase 3 booking decisions for the MVP

-   **Availability:** Pending requests do not reserve a resource. Only
  approved bookings block availability. Recheck availability during
  approval; on conflict, return `409 booking_conflict` and leave the
  request pending. Use half-open intervals `[start_at, end_at)`.
-   **Approval authority:** An assigned Campus Manager may approve for
  assigned campus(es); an Institution Admin may approve anywhere in
  their institution. A requester cannot approve their own booking.
  Platform Super Admin status is not a tenant-authorization bypass.
-   **Pending edits:** A requester may edit their own pending booking.
  Fully revalidate edits, keep the booking pending, never grant
  approval, and append an audit event. Do not expose protected review
  or ownership fields to normal writes.
-   **Approved changes:** Do not use the pending edit operation for an
  approved booking. An approved change requires a separate
  revalidation-and-approval workflow. The existing approved interval
  remains in force until approval. Persist proposals as separate
  `BookingAmendment` records; the amendment requester cannot approve
  their own amendment.
-   **Cancellation:** A requester may cancel their own pending or
  approved booking before its start. Institution Admins and properly
  scoped Campus Managers may cancel before start. Require a reason and
  record an audit event. Reject normal cancellation at or after start;
  cancelled bookings immediately stop blocking availability.
-   **Time and validity:** Require a future start and positive duration.
  Store timestamps in UTC; use the campus IANA timezone for input and
  display, not the browser timezone. Reject naive date-times. Use
  each campus's deliberately configured IANA timezone. Do not apply a
  universal timezone default; block local-time workflows until the
  campus timezone is configured.
-   **Scope:** A booking reserves one individually identifiable physical
  resource. Quantity/pool reservations are deferred. Campus opening
  hours, holiday calendars, and special operating-day rules are also
  deferred.
-   **History:** Do not run a background job to mark bookings completed
  in v1. Past approved bookings may remain approved as historical
  records.
-   **Limits:** Platform maximum duration is 4 hours and platform
  maximum advance window is 60 days. Institution and campus policies
  may tighten these limits but may never loosen them; the strictest
  configured cap applies.

### Phase 3 implementation questions and dependencies

-   Enforce that the requester membership and resource campus belong to
  the same institution on every create, edit, approval, and amendment.
  Ordinary foreign keys alone do not guarantee this cross-relation
  invariant.
-   The Campus timezone field is nullable for safe migration of existing
  records. Institution Admins must deliberately configure existing
  campus timezones before local-time workflows are enabled. Verify
  `btree_gist` availability and migration permissions on the target
  PostgreSQL service before relying on the exclusion constraint.
-   D-14 remains open: agree on the utilization denominator and peak
  period definitions before implementing analytics; campus opening
  hours are currently deferred.

------------------------------------------------------------------------

## 20. Explicit MVP exclusions and guardrails

Do not implement the following as part of the first MVP unless the
product owner deliberately changes scope:

-   QR check-in and attendance tracking.
-   M-Pesa payments or other payment processing.
-   AI recommendations or predictive demand models.
-   WebSocket-based live availability.
-   Exam scheduling.
-   Configurable multi-stage approval chains.
-   Microservices.
-   Kubernetes or complex orchestration.
-   A separate analytics warehouse or streaming pipeline.
-   Redis/Celery solely because they appear in a future architecture
    diagram.

The goal is a dependable resource and booking platform, not a collection
of unfinished advanced features.

------------------------------------------------------------------------

## 21. Definition of Done

A feature is not complete merely because its happy path works in the
browser.

A feature is considered done when:

-   Its business rules and permissions are documented.
-   Server-side validation is implemented.
-   Tenant and campus boundaries are enforced.
-   Database constraints protect relevant invariants.
-   Automated tests cover normal, invalid, unauthorised, and important
    edge cases.
-   API responses and errors are consistent.
-   The frontend handles loading, empty, success, and failure states.
-   Sensitive data is not leaked in responses or logs.
-   Relevant documentation is updated.
-   The feature works in the integrated application.

For booking-related work, concurrency and conflict tests are mandatory.

------------------------------------------------------------------------

## 22. First implementation milestone

The first coding milestone should be deliberately narrow:

**Build the identity and tenant foundation before resource or booking
features.**

The initial pull request should establish:

1.  Repository structure.
2.  Django project and settings.
3.  PostgreSQL connection.
4.  Custom User model.
5.  Institution model.
6.  InstitutionMembership model and role choices.
7.  Initial migrations.
8.  JWT login/refresh endpoints.
9.  A `GET /api/v1/users/me/` endpoint exposing safe identity and
    membership context.
10. Tests proving users cannot access unauthorised institution data.

Do not start by building dashboards or booking screens against
placeholder permissions. Those screens will otherwise encode assumptions
that the backend may later reject.

------------------------------------------------------------------------

## 23. References and related project documents

-   **UniSpace Project Description:** Product purpose, target users, key
    features, and vision.
-   **UniSpace SRS v1.0:** Functional and non-functional requirements,
    roles, modules, database entities, success criteria, and future
    enhancements.
-   **UniSpace MVP Scope:** Agreed initial module list and stack:
    Django, Django REST Framework, PostgreSQL, Simple JWT, React, Vite,
    Axios, Bootstrap 5 with custom CSS, Render, Vercel, and Neon.

Keep this TDD aligned with the SRS. When a product decision changes,
update the relevant requirement, decision record, model/API design, and
tests together.

------------------------------------------------------------------------

**End of document --- UniSpace MVP TDD v1.0**
