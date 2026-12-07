# UNISPACE-BE-014 - Deployment hardening

Ticket ID: UNISPACE-BE-014
Title: Health endpoint and production configuration hardening
Gap Reference: GAP-010, GAP-011 (`STATUS.md` section 8.1)

Status:
Implemented locally. Focused health/settings tests pass; final full-suite,
`check --deploy` and migration verification are tracked in `STATUS.md`.

Objective:
Make the backend deployable and observable on Render/Neon with a health check,
secure production settings and startup validation that fails fast instead of
degrading silently.

Scope:
- Add `GET /health/`:
  - `AllowAny`, unauthenticated, uncached, excluded from throttling.
  - Run `SELECT 1` against the default database and return
    `{"status": "ok", "checks": {"database": "ok"}}` with `200`, or
    `{"status": "unavailable", "checks": {"database": "error"}}` with `503`.
  - Never return exception text, connection strings, versions or other
    infrastructure detail.
- Wire `CSRF_TRUSTED_ORIGINS` from the environment as a comma-separated list,
  matching the existing `CORS_ALLOWED_ORIGINS` parsing.
- Harden the production settings module:
  - Require explicit `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`,
    `DJANGO_ALLOWED_HOSTS`, PostgreSQL `DATABASE_URL`,
    `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` and an HTTPS
    `FRONTEND_BASE_URL`.
  - Enable `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`,
    `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS` (configurable, default one
    year), `SECURE_PROXY_SSL_HEADER`, `SECURE_CONTENT_TYPE_NOSNIFF`,
    `X_FRAME_OPTIONS = 'DENY'` and `SESSION_COOKIE_HTTPONLY`.
  - Refuse the console email backend and require SMTP host/port when the
    configured backend is SMTP.
  - Keep development settings permissive and the console email backend.
- Add startup validation in `config/settings/production.py` that raises
  `ImproperlyConfigured` with the variable name, never its value.
- Update `backend/.env.example` with every variable the settings read, including
  database connection, CORS/CSRF, mail settings, `JWT_*`,
  `INVITATION_EXPIRY_DAYS`, `PASSWORD_RESET_TIMEOUT`, throttle rates and HSTS,
  with placeholder values only.
- Verify `python manage.py check --deploy` output is clean apart from documented,
  accepted warnings.
- Document the release sequence in `docs/STATUS.md`: `migrate`, then
  `python manage.py createcachetable` for BE-012's database throttle cache,
  before serving traffic.

Out of Scope:
- CI/CD, backups, monitoring/alerting providers, log shipping and load testing.
- Changing hosting providers or containerisation.
- Database migration automation beyond the documented release step.

Acceptance Criteria:
- `/health/` is reachable without authentication, returns `200` when the
  database answers and `503` when it does not, and never leaks connection or
  exception detail.
- Production settings reject missing or unsafe configuration at import time
  with the offending variable named and no secret value echoed.
- Production PostgreSQL connections require an accepted SSL mode.
- `CSRF_TRUSTED_ORIGINS`, secure-cookie, HSTS and proxy-header settings are
  applied in production and absent or disabled in development.
- HSTS subdomain and preload remain disabled until all production subdomains
  have been reviewed.
- The console email backend is refused in production.
- `.env.example` lists every environment variable the settings read and no real
  secrets.
- Existing 131 backend tests still pass and `manage.py check` reports no issues.

Test Cases:
- TC-01 `GET /health/` with a working database returns `200` and the documented
  JSON shape.
- TC-02 A patched failing cursor/server error makes `/health/` return `503` with
  no exception text.
- TC-03 `/health/` requires no authentication, is not throttled and ignores
  `X-Institution-ID`.
- TC-04 Production settings import raises `ImproperlyConfigured` naming
  `ALLOWED_HOSTS`, `DATABASE_URL`, `CORS_ALLOWED_ORIGINS` or
  `FRONTEND_BASE_URL` when each is missing.
- TC-05 Production settings reject `DJANGO_DEBUG=True`, an http frontend URL and
  the console email backend.
- TC-06 Production settings accept a complete environment and expose
  `SECURE_SSL_REDIRECT`, secure cookies, HSTS and the proxy header.
- TC-07 `CSRF_TRUSTED_ORIGINS` parses comma-separated values and trims blanks in
  both environments.
- TC-08 Development settings keep the console backend and do not force SSL.
- TC-09 `check --deploy` output contains only the documented accepted warnings.
- TC-10 `.env.example` covers every `os.environ` key read by settings.

Affected Areas:
- `backend/config/urls.py`
- `backend/apps/accounts/views.py` or a small `config/views.py` for health
- `backend/config/settings/base.py`
- `backend/config/settings/development.py`
- `backend/config/settings/production.py`
- `backend/config/test_health.py` (new)
- `backend/config/test_production_settings.py` (new)
- `backend/.env.example`
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- BE-010 for the email variables validated at startup.

Assigned Agent:
VS Code (Copilot SDK)
