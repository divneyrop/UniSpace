# UniSpace Architecture Overview

## System shape

```text
React + Vite browser client
        │ JSON / JWT / X-Institution-ID
        ▼
Django 5.2 + Django REST Framework API
   ├── accounts and authentication
   ├── institutions and memberships
   ├── resources and catalogue
   ├── bookings and maintenance
   ├── notifications and email delivery
   └── analytics selectors
        │
        ▼
PostgreSQL (required for booking overlap constraints)
```

The client uses React, Vite, Axios, Bootstrap 5, and project CSS with Archivo
and Newsreader fonts. Navigation state is stored in the URL hash, so supported
views, filters, and selected records can survive refreshes or be shared. The
backend is Django REST Framework with Simple JWT. Analytics are calculated
from operational records; there is no separate analytics store.

## Tenant and authorization model

The database uses a shared schema and institution-owned rows. An institution
contains campuses; campuses contain buildings; buildings contain resources.
Memberships associate a user with one institution and one role. A
`MembershipCampus` assignment narrows Campus Manager access.

Tenant API requests use `X-Institution-ID`. When an authenticated user has one
active membership in an active institution, the server can resolve it without
the header. If there are multiple memberships, clients must send the selected
institution. The frontend obtains membership context from `GET /users/me/` and
uses the header on institution-scoped requests.

The backend derives tenant and campus scope from the authenticated
membership. It does not trust a submitted institution ID as proof of access.
Platform administration is separate from institution roles. The JWT-protected
Platform Console API grants institution-directory and lifecycle operations
only to `is_platform_admin` accounts. Django Admin remains a separate
session-authenticated interface at `/admin/` and independently requires
`is_staff`; the frontend link does not grant either permission.

## Booking integrity and time

Booking intervals are stored as timezone-aware timestamps. Campus IANA
timezone is required to interpret local input. The database has a PostgreSQL
`btree_gist`-backed exclusion constraint preventing overlapping approved
bookings for the same resource using half-open `[start, end)` intervals.
Pending/rejected/cancelled/completed bookings do not trigger that approved
booking constraint.

Booking and maintenance write services lock the same Resource row, check
approved bookings and blocking maintenance, then apply lifecycle changes in a
transaction. Discovery is a point-in-time query and never reserves a slot.
Availability and write checks therefore remain authoritative at submission
and review time.

## Notifications and email

Booking events create notifications and schedule email work after transaction
commit. Delivery results are recorded; the `send_pending_emails` management
command supports retry. Institution invitations have their own delivery
records and resend rotates the invitation token. Local configuration uses the
Django console mail backend. Hosted use requires a separately configured,
tested provider/backend.

## Analytics

Analytics selectors aggregate booking rows per request. Booked hours are
clipped to the selected reporting interval. Peak periods are bucketed using
the campus-local timezone. No opening-hour calendar exists, so a utilisation
percentage is intentionally deferred. There is no cache or warehouse in the
current implementation.

## Environment boundary

Local v1 uses `config.settings.development`, PostgreSQL, Django/Vite development
servers, and console mail. Production uses `config.settings.production` and
requires explicit secrets, PostgreSQL with TLS, exact HTTPS origins, a
non-console email backend, secure cookies, HTTPS redirect, and HSTS settings.
The existence of strict production settings is not evidence that a production
deployment has been performed. See [Release Readiness](RELEASE_READINESS.md).

## Current extension points and limits

- Backend dependency list: `backend/requirements.txt`.
- Frontend dependency lock: `frontend/package-lock.json`.
- API routes are in the Django app `urls.py` files and
  `backend/config/urls.py`.
- A generated OpenAPI endpoint and interactive Swagger/Redoc UI are not
  currently configured. The manually maintained [API Reference](API_REFERENCE.md)
  documents the current public routes.
- Recurring booking series, live push updates, external identity/SCIM, and
  resource utilisation percentages are outside the current MVP.
