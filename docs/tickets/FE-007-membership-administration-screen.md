# UNISPACE-FE-007 — Membership administration screen

Ticket ID: UNISPACE-FE-007  
Status: Implemented; focused and full frontend suites pass (commit `f5ac043`)
Dependency: BE-008 (membership administration and audit events)

## Objective

Give Institution Admins a tenant-scoped workspace for managing membership
roles and active status.

## Start condition

Begin implementation only after BE-008's detail, role-change,
suspend/reactivate, and audit-event contracts are merged and documented.

## Scope

- List, search, and filter memberships using the existing list API.
- Display membership details and campus assignments.
- Support only the role and status actions exposed by BE-008.
- Present last-admin and self-administration errors without losing context.
- Display immutable audit events returned by the API.
- Add focused tests for role/status actions, audit rendering, authorization
  states, and API failures.

## Boundaries

- Frontend source and frontend tests only.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.
- Do not implement invitation creation/resend/revoke or campus assignment
  management in this ticket; those are separate existing workflows.

## Acceptance criteria

- The UI uses only the merged BE-008 contracts and never treats frontend role
  checks as authorization.
- Destructive or sensitive membership changes require clear confirmation.
- Tests, lint, and production build pass.
