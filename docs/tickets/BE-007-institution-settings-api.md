# UNISPACE-BE-007 - Institution settings API

Ticket ID: UNISPACE-BE-007
Title: Institution settings API
Gap Reference: GAP-001 (`STATUS.md` section 8.1)

Status:
Implemented; focused API tests pass.

Objective:
Expose the active institution's settings through a tenant-scoped API so an
Institution Admin can read and update institutional details and booking caps
without Django Admin, without adding institution creation, deletion or
lifecycle changes to tenant APIs.

Scope:
- Add `InstitutionSerializer` covering `id`, `name`, `email`, `phone`, `status`,
  `max_booking_duration_minutes`, `max_advance_booking_days`, `created_at` and
  `updated_at`, plus read-only `platform_max_booking_duration_minutes` and
  `platform_max_advance_booking_days` so clients never hard-code the ceilings.
- Add `GET /api/v1/institutions/{id}/` and `PATCH /api/v1/institutions/{id}/`.
  No list, create, PUT or delete endpoint.
- Resolve the object through the active institution membership only; any other
  institution id is `404`.
- Allow partial updates of `name`, `email`, `phone` and both booking caps.
  Reject `id`, `status`, `created_at` and `updated_at` as server-managed input.
- Validate caps as `null` (inherit the platform maximum) or an integer within
  `1..PLATFORM_MAX_BOOKING_DURATION_MINUTES` (240) and
  `1..PLATFORM_MAX_ADVANCE_BOOKING_DAYS` (60), returning `400` rather than a
  database error.
- Normalise `email` by trimming and lower-casing, and allow blank `email` and
  `phone`.
- Keep reads available to any active member of the institution (consistent with
  campus reads) and restrict writes to Institution Admins with
  `CanManageInstitutionCatalog`.
- Emit no audit event in this ticket; `institution.settings_updated` is wired in
  BE-008 once `AuditEvent` exists.

API Contract:
- `GET /api/v1/institutions/{id}/` - `200` with the institution settings
  payload; `401` unauthenticated; `403` when no active membership is available;
  `404` for another institution or for an unknown/out-of-membership id.
- `PATCH /api/v1/institutions/{id}/` - `200` with the updated payload; `400`
  for validation or managed-field errors; `403` for non-admin roles; `404` as
  above.
- Response shape:

```json
{
  "id": "institution-uuid",
  "name": "Example University",
  "email": "registrar@example.ac.ke",
  "phone": "+254700000000",
  "status": "active",
  "max_booking_duration_minutes": 120,
  "max_advance_booking_days": 30,
  "platform_max_booking_duration_minutes": 240,
  "platform_max_advance_booking_days": 60,
  "created_at": "2026-12-01T09:00:00Z",
  "updated_at": "2026-12-06T13:00:00Z"
}
```

Out of Scope:
- Institution creation, deletion and `status` transitions (platform/Django Admin
  only).
- Institution list endpoints for platform administration.
- Campus-level settings and timezone changes (existing campus API).
- Reconciling existing campus caps when an institution cap becomes stricter;
  booking validation already applies the strictest configured cap.
- The frontend institution settings screen.
- Audit history (BE-008).

Acceptance Criteria:
- The two endpoints exist under `/api/v1/institutions/` with no list, create or
  delete route.
- Only the caller's active institution is retrievable; a platform administrator
  flag grants no tenant bypass.
- Institution Admins can update `name`, `email`, `phone` and both caps; Campus
  Managers, Lecturers and Students receive `403` on `PATCH`.
- Managed fields (`id`, `status`, `created_at`, `updated_at`) supplied in a
  `PATCH` body return `400` before any write.
- Caps outside the platform range, non-integers and `0` return `400` field
  errors; `null` clears an override; boundary values `1`/`240` and `1`/`60` are
  accepted.
- Responses include the platform maxima as read-only constants.
- Pending or suspended selected institutions still return `403`, and unknown or
  out-of-membership active institutions still return `404`.
- No new migration is required; `makemigrations --check --dry-run` stays clean.

Test Cases:
- TC-01 Institution Admin `GET` own institution returns `200` with all settings
  fields and both platform maxima.
- TC-02 Institution Admin `PATCH` name, email, phone persists trimmed/lower-case
  values and returns the updated payload.
- TC-03 Institution Admin `PATCH` caps at `1`, `240`, `1`, `60` is accepted and
  stored.
- TC-04 Caps `0`, `241`, `61`, `-1` and `"abc"` each return `400` with the field
  error and leave the stored values unchanged.
- TC-05 `PATCH` with both caps `null` clears the overrides and returns `null`.
- TC-06 Campus Manager, Lecturer and Student `GET` returns `200`; `PATCH`
  returns `403`.
- TC-07 `PATCH` with `status`, `id`, `created_at` or `updated_at` returns `400`
  managed-field errors and performs no write.
- TC-08 `GET`/`PATCH` for another institution's id returns `404`, even for an
  Institution Admin of a different institution.
- TC-09 A platform administrator/user with `is_platform_admin` but no active
  membership receives `403`; with an active membership it sees only that
  institution.
- TC-10 Unauthenticated requests return `401`; requests without
  `X-Institution-ID` while holding several active memberships return `400` with
  the institution-header error.
- TC-11 Selecting a pending or suspended institution via `X-Institution-ID`
  returns `403`; an unknown or out-of-membership id returns `404`.
- TC-12 Invalid email and `name` longer than 255 characters return `400`; empty
  `PATCH` body returns `200` with unchanged values.
- TC-13 A stricter institution cap does not fail because an existing campus has
  a looser cap, and booking validation keeps using the strictest value.
- TC-14 `python manage.py makemigrations --check --dry-run` reports no changes.

Affected Areas:
- `backend/apps/institutions/serializers.py`
- `backend/apps/institutions/views.py`
- `backend/apps/institutions/urls.py`
- `backend/apps/institutions/test_institution_settings_api.py` (new)
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- Repository snapshot and current toolchain.
- Audit emission for settings updates depends on BE-008.

Assigned Agent:
VS Code (Copilot SDK)
