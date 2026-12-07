# UNISPACE-BE-008 - Membership administration and audit events

Ticket ID: UNISPACE-BE-008
Title: Membership administration and immutable audit events
Gap Reference: GAP-002 and GAP-008 (`STATUS.md` section 8.1)

Status:
Implemented; membership and audit API suites pass.

Objective:
Give Institution Admins a complete, tenant-scoped membership management surface
on top of the existing read-only list, and introduce an append-only
`AuditEvent` trail so institutional administration changes are attributable and
reviewable.

Scope:
- Add `GET /api/v1/memberships/{id}/` returning the existing membership summary
  shape (`user_email`, names, `role`, `status`, `joined_at`, campus assignments).
- Add `PATCH /api/v1/memberships/{id}/` accepting `role` only.
- Add `POST /api/v1/memberships/{id}/suspend/` and
  `POST /api/v1/memberships/{id}/reactivate/` with empty bodies.
- Keep the existing `GET /api/v1/memberships/` list, filters (`role`,
  `status`), ordering and search unchanged.
- Restrict every membership endpoint to active Institution Admins through a
  dedicated `CanManageMemberships` permission; Campus Managers, Lecturers and
  Students receive `403`, and platform-administrator status grants no tenant
  bypass.
- Enforce role-change rules:
  - Only `institution_admin`, `campus_manager`, `lecturer` and `student` are
    accepted.
  - The last active Institution Admin in an institution cannot be demoted
    (`400`, code `last_institution_admin`).
  - An administrator cannot change their own role or suspend their own
    membership (`400`, code `self_administration_not_allowed`).
  - Moving a membership away from `campus_manager` deletes that membership's
    `MembershipCampus` rows in the same transaction.
  - Moving a membership to `campus_manager` is allowed with no assignments;
    assignments stay governed by the existing campus-assignment API.
- Enforce status rules:
  - `suspend` applies only to `active` memberships; `reactivate` only to
    `suspended` ones. `invited` memberships must be accepted first (`400`,
    code `invitation_required`).
  - Suspension takes effect immediately through `resolve_active_membership`, so
    the user's next tenant request is denied. No token revocation is added.
  - Suspending or demoting the last active Institution Admin is rejected by the
    same guard as role changes.
  - Campus assignments survive suspend/reactivate and are never silently
    re-created.
- Add an `AuditEvent` model in `apps/institutions` (institutional
  configuration owns administration history; a dedicated audit app can be split
  out later):
  - `id` UUID primary key, `actor_user` FK to the user model
    (`SET_NULL`, nullable), `institution` FK (`PROTECT`, nullable for platform
    events), `action`, `object_type`, `object_id` UUID, `metadata` JSON
    (default `{}`), `created_at`.
  - Indexes for `(institution, -created_at)` and
    `(object_type, object_id)`.
  - Actions introduced here: `membership.role_changed`,
    `membership.suspended`, `membership.reactivated`, and
    `institution.settings_updated` wired into BE-007's update path.
  - Metadata carries only ids, target email and `from_role`/`to_role` or
    `from_status`/`to_status`; never passwords, tokens or unrelated personal
    data.
- Add `record_audit_event(...)` in `apps/institutions/audit.py` and call it
  inside the same `transaction.atomic()` block as the membership mutation, so
  an audit failure rolls the change back.
- Add read-only `GET /api/v1/audit-events/`, Institution Admin only and scoped
  to the active institution, with filters `action`, `object_type` and
  `object_id`, ordering `-created_at`, pagination and actor email in the
  response.
- Keep `AuditEvent` append-only: no create/update/delete API route and the
  Django admin registers it read-only.

API Contract:
- `GET /api/v1/memberships/{id}/` - `200` summary; `403` non-admin; `404`
  another institution's membership.
- `PATCH /api/v1/memberships/{id}/` - body `{"role": "campus_manager"}`; `200`
  with the updated summary; `400` validation, guard or managed-field errors.
- `POST /api/v1/memberships/{id}/suspend/` and `/reactivate/` - empty body;
  `200` with the updated summary; `400` invalid transition or guard; `403`
  non-admin.
- `GET /api/v1/audit-events/?action=&object_type=&object_id=` - `200`
  paginated list, newest first, each entry naming `actor_email`, `action`,
  `object_type`, `object_id`, `metadata`, `created_at`.
- Managed membership fields `id`, `user`, `institution`, `status`, `joined_at`
  and `campus_assignments` are rejected in a `PATCH` body with `400`.

Out of Scope:
- Hard deletion, cross-institution transfer, and user profile editing.
- Invitation creation/resend/revoke changes and new roles.
- Campus assignment endpoint changes; role changes only clean up stale rows.
- Booking, maintenance and resource audit events beyond the membership and
  institution-settings actions listed above.
- Notifications, analytics, audit export and retention policy.

Acceptance Criteria:
- Membership detail, role change, suspend and reactivate are available under
  `/api/v1/memberships/`; no create, delete or `PUT` route is added.
- Every membership and audit endpoint is Institution Admin only and scoped to
  the active institution; cross-institution ids return `404`.
- Role changes and status transitions are atomic, validated against the guards
  above, and each writes exactly one audit event with actor, institution and
  before/after values.
- Demoting a Campus Manager removes their campus assignments; suspending then
  reactivating keeps them.
- A suspended member's next tenant request is denied, and an `invited`
  membership cannot be suspended or reactivated.
- Demoting or suspending the last active Institution Admin, or acting on
  oneself, returns `400` with the stable codes and leaves state unchanged.
- `AuditEvent` is append-only and institution-scoped, exposes no secrets, and
  has no write route or writable admin form.
- `institution.settings_updated` is recorded from BE-007's update path.
- New migration applies cleanly and `makemigrations --check --dry-run` reports
  no changes.

Test Cases:
- TC-01 `GET /memberships/{id}/` returns the summary for an active institution
  membership and `404` for another institution's id.
- TC-02 Institution Admin `PATCH` a Lecturer role to `campus_manager` returns
  `200`, persists the role and writes one `membership.role_changed` event with
  `from_role` and `to_role`.
- TC-03 Campus Manager, Lecturer and Student get `403` on detail, `PATCH` and
  both actions; a platform admin without a tenant membership gets `403`.
- TC-04 Demoting a Campus Manager to `student` deletes their
  `MembershipCampus` rows in the same transaction; no assignment rows remain.
- TC-05 Demoting the only active Institution Admin returns `400`
  `last_institution_admin`; with a second active admin the demotion succeeds.
- TC-06 An admin changing their own role or suspending themselves returns `400`
  `self_administration_not_allowed` and no audit event is written.
- TC-07 Suspending an active Lecturer returns `200`, writes
  `membership.suspended`, and that user's next tenant request is denied.
- TC-08 Reactivating a suspended Lecturer returns `200`, writes
  `membership.reactivated`, and their tenant access is restored.
- TC-09 Suspend/reactivate on an `invited` membership returns `400`
  `invitation_required`.
- TC-10 `PATCH` with an invalid role, `status`, `user`, `institution`,
  `joined_at` or `campus_assignments` returns `400` and performs no write.
- TC-11 Suspending or reactivating the last active Institution Admin returns
  `400` and leaves the status unchanged.
- TC-12 A suspended Campus Manager keeps campus assignment rows across
  suspend/reactivate.
- TC-13 `GET /audit-events/` returns only the active institution's events,
  newest first, filters by `action`, `object_type` and `object_id`, and `403`s
  for non-admins.
- TC-14 Audit metadata for membership actions contains ids, target email and
  before/after values only; no password, token or session data appears.
- TC-15 An injected audit failure (patched `record_audit_event`) rolls back the
  membership change.
- TC-16 `PATCH`/`DELETE` on `/audit-events/{id}/` or `/audit-events/` return
  `405`; direct model updates are refused by the append-only guard.
- TC-17 `PATCH` institution settings through BE-007 writes one
  `institution.settings_updated` event scoped to that institution.
- TC-18 `python manage.py makemigrations --check --dry-run` reports no changes
  after `AuditEvent` lands.

Affected Areas:
- `backend/apps/institutions/models.py` (`AuditEvent`)
- `backend/apps/institutions/migrations/0007_auditevent.py` (new)
- `backend/apps/institutions/audit.py` (new)
- `backend/apps/institutions/permissions.py` (`CanManageMemberships`)
- `backend/apps/institutions/serializers.py`
- `backend/apps/institutions/views.py`
- `backend/apps/institutions/urls.py`
- `backend/apps/institutions/admin.py` (read-only audit registration)
- `backend/apps/institutions/test_membership_admin_api.py` (new)
- `backend/apps/institutions/test_audit_events.py` (new)
- `docs/MVP TDD.md`
- `docs/ADR-001-UniSpace-Architecture-and-Implementation-Baseline.md`
- `docs/STATUS.md`

Dependencies:
- BE-007 for the `institution.settings_updated` hook; membership work itself is
  independent of it.

Assigned Agent:
VS Code (Copilot SDK)
