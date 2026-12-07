# UNISPACE-SEC-001 — Multi-tenant security baseline

Ticket ID: UNISPACE-SEC-001  
Status: In progress; six dedicated baseline tests and the full 235-test suite pass locally  
Priority: MVP release gate

## Objective

Verify that tenant resolution, tenant and campus queryset scoping, and role
permissions prevent cross-institution and out-of-assignment access across the
REST API. Keep the security regression suite running in CI against PostgreSQL.

## Scope

- Audit active-institution resolution and the `X-Institution-ID` contract.
- Audit centralized queryset scoping and endpoint-specific querysets.
- Audit object permissions and every supported HTTP method per endpoint.
- Maintain reusable fixtures for multiple tenants, roles, and assigned and
  unassigned campuses.
- Add dedicated `test_tenant_isolation` and `test_campus_authorization` suites;
  cover endpoints/methods in a traceable authorization matrix.
- Run the security suite in PostgreSQL CI.

## Initial audit notes

- Shared tenant/campus helpers live in
  `backend/apps/institutions/permissions.py`; generic scoped views use
  `InstitutionAndCampusScopedQuerysetMixin`.
- Booking and maintenance APIs have separate scope builders in
  `backend/apps/bookings/views.py`; these require explicit regression coverage
  alongside the generic mixin.
- Notifications are user-owned rather than institution-scoped; analytics
  resolves institutional membership and restricts campus managers to assigned
  campuses.
- Existing endpoint suites already test a number of cross-tenant, role, and
  campus cases. SEC-001 adds a dedicated cross-app baseline and closes gaps in
  the method/endpoint matrix rather than replacing those focused tests.
- Global resource types are intentionally readable in tenant catalog lists;
  mutation of global types is not allowed. Record that policy in the matrix.
- `.github/workflows/backend-security.yml` runs backend API regression modules
  against PostgreSQL; the remote workflow has not yet run on this branch.

## Exit criteria

- Cross-tenant isolation and campus authorization suites pass against
  PostgreSQL in CI.
- Each registered endpoint and supported method has a documented expected
  authentication, role, tenant, and campus outcome.
- Negative tests cover foreign tenant identifiers, unassigned campus objects,
  forged tenant/role fields, and unsupported methods.

## Out of scope

Recurring-booking design and implementation are deferred in
[`ROADMAP.md`](../ROADMAP.md). No recurrence model or API is introduced by this
ticket.
