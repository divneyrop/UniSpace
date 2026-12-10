# Security & Privacy Notes

This document records current implementation behavior and operational limits.
It is not a certification, legal assessment, or claim of regulatory
compliance.

## Implemented controls

- JWT authentication uses email-based accounts, refresh rotation, refresh-token
  blacklist on sign-out, and short-lived access tokens configured by
  environment.
- Login and password-reset routes are throttled using a shared database cache.
  The cache table must be created in each environment.
- Password reset responses do not reveal whether an account exists; reset
  links are single-use and time-limited.
- Institution access is resolved from an active membership. Institution and
  Campus Manager querysets are tenant- and campus-scoped on the server.
- Platform institution directory and lifecycle APIs require the explicit
  `is_platform_admin` flag and record lifecycle changes as audit events.
  Django Admin remains separately session-authenticated and requires Django
  staff permission; a frontend link is not an authorization control.
- Platform Admin access is provisioned through a trusted operator process;
  there is no public signup path that can grant platform privileges. A
  Django-created superuser is also marked as a platform admin by the account
  manager. Signing into the UniSpace console does not create a Django Admin
  session; `/admin/` prompts for a separate login.
- Booking and maintenance transitions run through domain services. The
  PostgreSQL exclusion constraint and transactional resource locking protect
  approved bookings from overlapping writes.
- Institution membership and institution settings changes have append-only
  audit events. Booking and maintenance have immutable lifecycle event
  histories. Resource audit history is not currently implemented.
- Invitation tokens are stored hashed; resending rotates the token.
  Invitation-delivery records store attempt status without the token or message
  body. Booking-notification `EmailDelivery` records currently include the
  recipient, subject, and message body; restrict database/admin access and
  define retention before real institutional data is used.
- Production settings reject debug mode, short/missing secrets, wildcard hosts,
  non-HTTPS frontend origins, non-PostgreSQL databases, and console email.
  Secure cookies, HTTPS redirect, HSTS, clickjacking and content-type
  protections are configured there.

## Known limitations and deployment decisions

- The React client stores access/refresh tokens and active institution context
  in `sessionStorage`. Same-origin scripts can read those tokens; a strict
  Content Security Policy and careful dependency hygiene matter. Moving refresh
  credentials to HttpOnly cookies would require an intentional backend/client
  design change.
- The current MVP does not include SSO, SCIM, MFA, or a hosted self-service
  organization signup flow.
- The repository contains production settings but deployment, provider
  configuration, monitoring, backup/restore, incident response, and staging
  end-to-end behavior still require environment-specific verification.
- Email provider credentials, database credentials, JWT signing secrets, and
  real member data must never be committed to the repository or copied into
  demo fixtures.
- The public `/health/` endpoint reports database readiness. It is not a full
  monitoring, alerting, or dependency-health system.

## Data handling for demos and onboarding

- Use synthetic user accounts and fictional booking purposes in presentation
  data.
- Do not send invitations to real addresses during a demo unless that is the
  intended onboarding activity.
- Local console email exposes generated links to anyone who can read that
  terminal; handle it as private operational output.
- Restrict database access and snapshots, and decide retention/deletion
  policies before using institutional personal data.
- Avoid copying production records into local or staging databases. Anonymize
  and review any approved transfer before it occurs.

## Production security review before launch

- Complete SEC-001's endpoint/method and cross-tenant authorization coverage.
- Review tenant boundaries and campus assignment behavior against the
  production-like dataset.
- Configure and verify secrets, exact allowed hosts, HTTPS CORS/CSRF origins,
  SMTP/provider credentials, `FRONTEND_BASE_URL`, cache table, and database
  TLS mode.
- Verify database backup, restore, migration rollback/forward procedures,
  monitoring, alert routing, log retention, and access ownership.
- Review session storage/CSP, dependency supply chain, administrator access,
  password recovery, and operational incident contacts.
- Define privacy notice, data retention, deletion/export, and institution
  support procedures with the organization before collecting real user data.
