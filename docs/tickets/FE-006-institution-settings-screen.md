# UNISPACE-FE-006 — Institution settings screen

Ticket ID: UNISPACE-FE-006  
Status: Implemented; frontend regression suite passes (commit `41a2091`)
Dependency: BE-007 (institution settings API)

## Objective

Replace the Institution Admin settings placeholder with a form for the active
institution's details and booking-policy caps.

## Start condition

Begin implementation only after BE-007's tenant-scoped `GET` and `PATCH`
contract is merged and documented. Until then, do not mock an assumed endpoint
in production code.

## Scope

- Load the active institution's name, contact details, and booking caps.
- Let Institution Admins edit only the fields allowed by BE-007.
- Explain that `null` inherits the platform maximum and display the read-only
  platform caps returned by the API.
- Handle validation, permission, and network errors without losing unsaved
  input.
- Add focused component tests for loading, validation, save, and errors.

## Boundaries

- Frontend source and frontend tests only.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.
- Do not expose institution lifecycle changes or institution creation.

## Acceptance criteria

- The UI uses only the merged BE-007 response and update contract.
- Non-admin users do not receive edit controls; backend authorization remains
  authoritative.
- Tests, lint, and production build pass.
