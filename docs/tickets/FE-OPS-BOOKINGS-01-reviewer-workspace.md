# UNISPACE-FE-OPS-BOOKINGS-01 — Booking approvals and reviewer workspace

Ticket ID: UNISPACE-FE-OPS-BOOKINGS-01
Status: Implemented; frontend regression suite passes
Dependency: BE-005 booking lifecycle API and amendment endpoints

## Objective

Align Booking approvals with the shared shell, the campus-timezone rules and the
maintenance split layout, so a reviewer can inspect a request and act on it
without losing the queue.

## Scope

- Two-column reviewer workspace: queue and filters on the left, request
  inspector on the right. The inspector is sticky on desktop and stacks below
  900px.
- Scope banner: institution-wide for Institution Admins, assigned campuses for
  Campus Managers, plus the reminder that only approved bookings block
  availability.
- Queue rows show resource, campus and building, requester, the campus-local
  interval, purpose and a semantic status badge.
- Filters: search, campus, resource, sort, apply and clear, sent to
  `GET /api/v1/bookings/?status=pending`.
- Approve and reject through the existing action endpoints. Rejection requires a
  reason. A reviewer cannot act on their own request.
- Pending amendments to approved bookings appear in the inspector with a
  current-versus-proposed comparison and the amendment approve and reject
  endpoints. Rejecting an amendment requires a reason.
- Conflict handling: `booking_conflict` explains the overlap, keeps the request
  pending and reloads the queue and details. `campus_timezone_not_configured`
  explains the missing IANA zone. 400, 403, 404, 429, network and server errors
  each get a clear message and a retry.
- Request history shows immutable events with a readable label, actor and
  campus-local time.
- Skeleton placeholders, empty queue and empty filter states, and a prompt when
  no request is selected.

## Boundaries

- Frontend source and frontend tests only. No API, model or permission changes.
- The backend stays authoritative for scope, self-review and lifecycle rules.
- The API has no institution-wide pending-amendment list. Amendments therefore
  appear inside the selected request, not as their own queue. A list filter would
  need a backend ticket.

## Acceptance criteria

- The queue and the inspector stay usable side by side at desktop widths.
- Every action shows a clear result or a clear failure, and a conflict never
  looks like a success.
- Times always use the campus IANA time zone.
- Tests, lint and production build pass.
