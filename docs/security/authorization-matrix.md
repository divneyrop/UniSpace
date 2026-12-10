# API authorization matrix — SEC-001

Updated: 2026-12-10
Status: Initial inventory; endpoint-by-method regression coverage is in progress.

This matrix records the current intended access boundary. Tenant object lookup
outside the caller's scope should normally be indistinguishable from a missing
object (`404`). Role denial within a visible tenant is normally `403`. Anonymous
tenant API access is `401`.

For DRF views, `HEAD` follows `GET` where a GET handler exists, and `OPTIONS` is
provided by the framework subject to the view's authentication and permission
checks. The route-by-role matrix below records the data/action methods; SEC-001
will verify these implicit methods in the method inventory as well.

| API group | Supported methods | Tenant/user scope | Role policy |
|---|---|---|---|
| `auth/token`, `auth/token/refresh`, password reset request/confirm | `POST` | Public contract; reset response must not enumerate accounts | Any caller; login/reset throttled |
| `auth/logout` | `POST` | Authenticated user's refresh token | Any authenticated user |
| `users/me` | `GET` | Authenticated user and own memberships | Any authenticated user |
| `institutions/{id}` | `GET`, `PATCH` | Active institution context and matching institution ID | Read: active member; update: Institution Admin |
| `campuses` | `GET`, `POST` | Active institution | Read: active member; create: Institution Admin |
| `campuses/{id}` | `GET`, `PUT`, `PATCH` | Active institution/campus | Read: active member; update: Institution Admin |
| campus activate/deactivate | `POST` | Active institution/campus | Institution Admin |
| `buildings` | `GET`, `POST` | Active institution; Campus Manager limited to assigned campuses | Institution Admin or Campus Manager may write |
| `buildings/{id}` | `GET`, `PUT`, `PATCH` | Active institution and assigned campus | Institution Admin or Campus Manager may write |
| building activate/deactivate | `POST` | Active institution and assigned campus | Institution Admin or Campus Manager |
| `campus-assignments` | `GET`, `POST` | Active institution | Institution Admin |
| `campus-assignments/{id}` | `DELETE` | Active institution | Institution Admin |
| `memberships`, `memberships/{id}`, suspend/reactivate | `GET`; `PATCH`; `POST` as applicable | Active institution | Institution Admin |
| `audit-events` | `GET` | Active institution | Institution Admin; immutable, no write method |
| `audit-events/{id}` | Route registered, no GET handler | Active institution | Known implementation gap: current view returns method-not-allowed; do not describe detail retrieval as available |
| `invitations` | `GET`, `POST` | Active institution; Campus Manager limited to assigned campuses | Institution Admin or Campus Manager |
| invitation resend/revoke | `POST` | Active institution and assigned campus | Institution Admin or Campus Manager |
| invitation preview/accept | `POST` | Token-bound public action | Public, token validation required |
| `resources` | `GET`, `POST` | Active institution; Campus Manager limited to assigned campuses | Read: active member; write: Institution Admin or Campus Manager |
| `resources/{id}` | `GET`, `PUT`, `PATCH` | Active institution and assigned campus | Read: active member; write: Institution Admin or Campus Manager |
| resource activate/deactivate | `POST` | Active institution and assigned campus | Institution Admin or Campus Manager |
| `resource-types`, `resource-features` | `GET`, `POST`; detail `GET`, `PUT`, `PATCH` | Global resource types are intentionally readable; tenant records remain institution-scoped | Institution Admin writes; global resource types are immutable |
| `bookings` | `GET`, `POST`; detail `GET`, `PATCH` | Active institution; requester own records; Campus Manager assigned campuses | Requesters create/edit eligible own records; reviewers act within scope |
| booking lifecycle, events and amendments | `GET` or `POST` as defined per action route | Booking queryset/service validates institution, campus, requester and lifecycle | Requester/reviewer permissions enforced by booking services |
| booking availability | `GET` | Active institution and assigned campus | Active member; booking service revalidates policy |
| `maintenance` | `GET`, `POST`; detail `GET`; lifecycle actions `POST` | Active institution; Campus Manager assigned campuses | Read: active member; writes: Institution Admin or Campus Manager |
| `notifications` | `GET`; read/read-all `POST`; unread count `GET` | Authenticated user's records only | Any authenticated user; never trust tenant header for ownership |
| `analytics/*` | `GET` | Active institution; Campus Manager assigned campuses | Institution Admin and Campus Manager; Lecturer/Student denied |
| `health` | `GET` | Public readiness only; no tenant data | Public |

## Coverage tracking

- Existing focused API tests cover a number of route-specific tenant, campus,
  and role cases in each app's `tests.py` and `test_*_api.py` modules.
- New `test_tenant_isolation.py` covers a shared two-institution fixture,
  foreign institution headers, foreign resource IDs, and tenant-filtered lists.
- New `test_campus_authorization.py` covers assigned/unassigned campus
  visibility and student resource write denial across write verbs.
- CI invokes the full backend API regression modules against PostgreSQL.
- Remaining SEC-001 work: reconcile this method inventory against Django's
  resolved URL patterns; add explicit positive and negative tests for each
  route/method/role combination; clarify any mismatch before changing access
  policy. In particular, route-level method behavior around invitations,
  campus assignments, booking lifecycle actions, and status endpoints needs
  dedicated matrix-driven verification.
