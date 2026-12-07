# UNISPACE-BE-012 - Password reset and authentication throttling

Ticket ID: UNISPACE-BE-012
Title: Account recovery and authentication rate limiting
Gap Reference: GAP-006, GAP-007 (`STATUS.md` section 8.1)

Status:
Implemented and covered by backend regression tests. Confirmed defaults: 60-minute single-use reset token;
DRF scoped throttles backed by Django's database cache so limits are shared
across worker processes.

Objective:
Add a secure, non-enumerating password reset flow and rate limits on the
authentication endpoints so the MVP can safely hold real institutional accounts.

Scope:
- `POST /api/v1/auth/password-reset/` accepting `email`:
  - Always returns `200` with a generic message, whether or not the address
    exists, is inactive, or belongs to a suspended membership.
  - For an active account, send a reset link to
    `FRONTEND_BASE_URL/#reset?uid=<uid>&token=<token>` using Django's
    `default_token_generator` and the BE-010 email configuration.
  - Set `PASSWORD_RESET_TIMEOUT` from the environment with a 3600-second
    default; the token also stops working after a successful reset because it
    is derived from the password hash.
  - Email failures are logged without the token and never change the response.
- `POST /api/v1/auth/password-reset/confirm/` accepting `uid`, `token` and
  `new_password`:
  - Validate the uid, token and expiry through
    `default_token_generator.check_token`; run Django password validators.
  - Set the password once and return `204`.
  - Invalid, expired, reused or unknown tokens all return `400` with the same
    generic message and code `invalid_password_reset`.
- Throttling:
  - Add a custom token view with DRF `ScopedRateThrottle`: login scope
    `auth_login`, default `10/min` per client IP.
  - Password reset request scope `auth_password_reset`, default `5/hour` per
    client IP; confirmation scope `auth_password_reset_confirm`, default
    `10/hour` per client IP.
  - Read rates from environment-configurable settings, never hard-coded in
    views; document the variables in `.env.example`.
  - Configure `CACHES` to Django's `DatabaseCache` (table
    `unispace_throttle_cache`) in base settings so throttle counters are shared
    by all Render workers. Add the `createcachetable` release step to the
    deployment notes and a startup check that the table exists, returning a
    clear configuration error rather than a 500 on first login.
  - Tests that do not exercise shared-cache behaviour override `CACHES` to
    locmem; at least one test asserts the configured production backend is the
    database cache and that the table is created by the documented step.
  - Throttled requests return `429` with `Retry-After` and no account detail.
- Keep the existing login response shape and error behaviour; throttling must
  not reveal whether an email exists.

Out of Scope:
- Password change for an authenticated user, email verification, MFA and SSO.
- Per-account lockout, administrator unlock tooling and login history.
- Frontend reset screens (separate frontend ticket).
- Redis or another external cache service.

Acceptance Criteria:
- The reset request endpoint responds identically for known, unknown, inactive
  and suspended-membership addresses, and sends at most one email per request.
- Reset links are single-use, expire after 60 minutes by default (configurable),
  and reject tampered tokens with the generic error.
- Password policy violations return `400` with field errors and leave the old
  password working.
- Login and both reset endpoints enforce their configured scoped rates across
  worker processes through the database cache and return `429` after the limit;
  other API endpoints are unaffected.
- A missing throttle cache table produces a clear configuration error, not a
  500 during login.
- Login responses do not change shape or timing signals based on whether the
  email exists.
- No token, password or reset link is written to application logs.

Test Cases:
- TC-01 Reset request for a known active email sends one email and returns
  `200` with the generic message.
- TC-02 Reset request for an unknown email, inactive user and suspended
  membership returns the same `200` body and sends no email.
- TC-03 A valid uid/token plus a policy-compliant password returns `204`, the
  new password authenticates and the old password fails.
- TC-04 Reusing the same token after a successful reset returns `400`
  `invalid_password_reset`.
- TC-05 A token used after `PASSWORD_RESET_TIMEOUT` (frozen time at 61 minutes,
  or an overridden shorter timeout) returns the same generic `400`.
- TC-06 A tampered uid or token returns the same generic `400`.
- TC-07 A weak or numeric password returns `400` field errors and the old
  password still authenticates.
- TC-08 Login attempts beyond the configured `auth_login` rate return `429`
  with `Retry-After`; a valid login before the limit still succeeds.
- TC-09 Reset request and confirm endpoints independently enforce their scopes;
  booking endpoints remain unthrottled.
- TC-10 Two simulated workers sharing the database cache reach the limit
  collectively (throttle state is not per process).
- TC-11 With the throttle table removed, login reports the documented
  configuration error rather than a 500.
- TC-12 The generic reset response body and status are byte-identical for
  known, unknown, inactive and suspended addresses.
- TC-13 Email send failure during reset still returns the generic `200` and
  logs no token.
- TC-14 Throttle rates overridden in settings take effect without code changes.

Affected Areas:
- `backend/apps/accounts/views.py`
- `backend/apps/accounts/serializers.py` (new)
- `backend/apps/accounts/tests.py` (or new `test_password_reset.py`)
- `backend/config/urls.py`
- `backend/config/settings/base.py` (`CACHES`, throttle rates, reset timeout)
- `backend/.env.example`
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- BE-010 for email configuration and delivery (console backend is acceptable
  until then).
- Deployment must run `python manage.py createcachetable` before serving
  traffic; BE-014 documents it in the release checklist.
- D-17 account recovery policy confirmation.

Assigned Agent:
VS Code (Copilot SDK)
