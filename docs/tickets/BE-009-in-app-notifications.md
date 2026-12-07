# UNISPACE-BE-009 - In-app notifications

Ticket ID: UNISPACE-BE-009
Title: In-app booking notifications
Gap Reference: GAP-003 (`STATUS.md` section 8.1)

Status:
Implemented and covered by backend regression tests. The v1 recipient policy is
the booking requester and scoped reviewer(s), as implemented and documented
in the notification service/API contracts.

Objective:
Give requesters and reviewers an in-app record of booking lifecycle changes,
derived from the immutable `BookingEvent` history, without adding new booking
policy decisions or blocking booking workflows.

Scope:
- Add `Notification` in `apps/notifications`:
  - `id` UUID, `user` FK to the user model (`CASCADE`), `institution` FK
    (`PROTECT`), `type`, `message`, `target_type`, `target_id` UUID,
    `source_event` FK to `BookingEvent` (nullable, `PROTECT`), `is_read`,
    `created_at`, `read_at`.
  - Types for this ticket: `booking_submitted`, `booking_approved`,
    `booking_rejected`, `booking_cancelled`, `amendment_requested`,
    `amendment_approved`, `amendment_rejected`.
  - Unique constraint `(user, source_event)` so replaying an event cannot
    duplicate a notification; index `(user, is_read, -created_at)`.
- Add `notify_booking_event(event_id)` in `apps/notifications/services.py` that
  resolves recipients from the `BookingEvent`:
  - `booking_created` -> eligible reviewers (policy below).
  - `booking_approved` / `booking_rejected` / `booking_cancelled` -> the
    requester.
  - `amendment_requested` -> eligible reviewers.
  - `amendment_approved` / `amendment_rejected` -> the requester.
  - Reviewers are active Institution Admins plus Campus Managers assigned to
    the booking's campus; the event actor is excluded; suspended memberships
    and platform administrators without a tenant membership are excluded.
- Schedule notification creation with `transaction.on_commit` from
  bookings `_record_event`, importing the notifications service lazily to avoid
  a module cycle. A rolled-back booking transition creates no notification.
- Message text names the resource, campus and local time range; no review note
  text is copied into the message except the rejection reason.
- API:
  - `GET /api/v1/notifications/` - caller's own notifications only, newest
    first, paginated, filters `is_read` and `type`, search on `message`.
  - `POST /api/v1/notifications/{id}/read/` - marks the caller's own
    notification read, idempotent.
  - `POST /api/v1/notifications/read-all/` - marks all the caller's unread
    notifications read and returns the number updated.
  - `GET /api/v1/notifications/unread-count/` - `{"unread_count": n}` for the
    navigation badge.
- Notification endpoints are user-owned and require no `X-Institution-ID`;
  records carry the institution for display only.
- Email delivery is out of scope here and lands in BE-010.

Out of Scope:
- Email sending, templates and delivery retry (BE-010).
- Maintenance notices, booking reminders and scheduled notifications (no
  scheduler is approved).
- WebSocket push; the frontend polls on navigation/focus.
- Notification deletion, retention policy and preference settings.

Acceptance Criteria:
- `GET /notifications/` returns only the authenticated user's records; another
  user's notification id returns `404` on `read`.
- Booking create, approve, reject, cancel and amendment decisions produce the
  expected notification for the expected recipients exactly once, after the
  booking transaction commits.
- A rolled-back transition (for example a `409` conflict) creates no
  notification.
- Replaying `notify_booking_event` for the same event does not duplicate rows.
- Suspended memberships, the acting reviewer and platform-only administrators
  receive no reviewer notification.
- Message content never includes passwords, tokens or another user's email.
- `read-all` updates only unread records owned by the caller and returns the
  count.

Test Cases:
- TC-01 Creating a pending booking notifies every eligible reviewer once and
  does not notify the requester.
- TC-02 A Campus Manager assigned only to campus A is not notified for a
  booking on campus B; the Institution Admin is notified for both.
- TC-03 Approving a booking notifies the requester with the resource, campus and
  campus-local interval.
- TC-04 Rejecting a booking notifies the requester and includes the rejection
  reason; approving includes no stale review note.
- TC-05 Cancelling a pending or approved booking notifies the requester once.
- TC-06 Amendment request notifies reviewers; approval/rejection notifies the
  requesting user only.
- TC-07 A failed approval that returns `409 booking_conflict` creates no
  notification and no `BookingEvent`.
- TC-08 Calling `notify_booking_event` twice for one event keeps a single row
  per recipient.
- TC-09 `GET /notifications/` requires authentication, returns only own rows,
  applies `is_read`/`type` filters and orders newest first.
- TC-10 `POST /notifications/{id}/read/` by another user returns `404`; by the
  owner sets `read_at` once and a repeat call stays `200`.
- TC-11 `read-all` returns the number of newly read rows and touches no other
  user's notifications.
- TC-12 `unread-count` matches the number of unread rows for the caller.
- TC-13 The acting reviewer receives no notification for their own action, and
  a suspended membership receives none.

Affected Areas:
- `backend/apps/notifications/models.py`
- `backend/apps/notifications/migrations/0001_initial.py` (new)
- `backend/apps/notifications/services.py` (new)
- `backend/apps/notifications/serializers.py` (new)
- `backend/apps/notifications/views.py`
- `backend/apps/notifications/urls.py` (new)
- `backend/apps/notifications/test_notifications.py` (new)
- `backend/apps/bookings/services.py` (`on_commit` hook)
- `backend/config/urls.py`
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- BE-008 for the audit/event conventions only; no hard dependency.
- BE-010 consumes the records created here for email.

Assigned Agent:
VS Code (Copilot SDK)
