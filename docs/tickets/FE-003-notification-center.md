# UNISPACE-FE-003 — Notification center

Ticket ID: UNISPACE-FE-003  
Status: Implemented; frontend regression suite passes (commit `d5c156c`)
Dependency: BE-009 (notification API)

## Objective

Give authenticated users a clear place to review and manage their own
booking-related notifications.

## Scope

- Add a notification center for the authenticated user.
- Display the unread count from `GET /api/v1/notifications/unread-count/`.
- List paginated notifications from `GET /api/v1/notifications/`, with useful
  read/unread filtering.
- Support marking one notification read and marking all notifications read
  through the existing endpoints.
- Refresh the count and list after state changes and handle loading, empty,
  error, and retry states.
- Add focused component tests for ownership-safe navigation, read actions,
  unread counts, and API failures.

## Boundaries

- Frontend source and frontend tests only.
- Do not send an institution header for these user-owned endpoints.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.
- Do not add polling, WebSockets, email settings, or notification preferences.

## Acceptance criteria

- A user sees only notifications returned for their authenticated account.
- Read and read-all actions use the current API and are safe to repeat.
- Failures are visible and do not silently mark notifications as read.
- The view is responsive and accessible; tests, lint, and build pass.
