# UNISPACE-FE-004 — Analytics workspace

Ticket ID: UNISPACE-FE-004  
Status: Implemented; frontend regression suite passes (commit `ca6d902`)
Dependency: BE-011 (analytics API)

## Objective

Expose the implemented booking activity reports to authorised institutional
reviewers without implying that booked hours are a utilisation percentage.

## Scope

- Add an analytics workspace for Institution Admins and Campus Managers.
- Consume the existing overview, resources, peak-periods, and campuses
  endpoints under `/api/v1/analytics/`.
- Support the existing reporting window and filters; present Campus Manager
  scope as returned by the API.
- Show booked counts and booked hours, resource rankings, peak periods, and
  campus activity.
- Show a clear "utilisation percentage not available" explanation; do not
  calculate or infer a denominator in the browser.
- Add focused tests for report rendering, filters, empty results, error states,
  and deferred utilisation.

## Boundaries

- Frontend source and frontend tests only.
- Do not add backend queries, API fields, caching, exports, or metric
  definitions.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.
- Treat server-provided campus-local peak-period buckets as authoritative.

## Acceptance criteria

- The UI displays only values returned by the existing endpoints.
- It does not show a utilisation percentage, available hours, or an inferred
  denominator.
- It surfaces loading, empty, invalid-filter, and server-error states.
- Tests, lint, and production build pass.
