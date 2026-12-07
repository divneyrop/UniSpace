# UNISPACE-FE-002 — Reviewer booking workspace

Ticket ID: UNISPACE-FE-002  
Status: Implemented; frontend regression suite passes (commit `16c61ee`)
Dependency: BE-005 (booking and availability REST APIs)

## Objective

Replace the Institution Admin and Campus Manager booking-approval placeholders
with a reviewer workspace using the existing booking API.

## Scope

- Add a reviewer queue for pending bookings, with pagination and useful filters
  supported by the existing API.
- Show booking details, resource and campus context, campus-local times, and
  immutable booking history where the current response provides it.
- Allow authorised reviewers to approve or reject pending bookings.
- Require a non-empty rejection reason and show API validation/conflict errors.
- Refresh the queue and detail state after a successful action.
- Respect role and active-campus scope in the interface; backend authorization
  remains authoritative.
- Add focused component tests for loading, empty, error, approval, rejection,
  conflict, and campus-time display states.

## Boundaries

- Frontend source and frontend tests only.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.
- Use the existing Axios client and API response shapes. If the current API
  cannot support a requirement, record the mismatch and stop rather than
  implementing a backend workaround.
- Preserve the requester "My bookings" workflow.

## Acceptance criteria

- Institution Admins and Campus Managers can review only bookings available to
  their existing backend scope.
- Approval and rejection use the existing action endpoints and present
  domain errors without claiming a failed action succeeded.
- The view is usable at narrow mobile widths and has accessible labels/status
  announcements.
- Frontend tests, lint, and production build pass.
