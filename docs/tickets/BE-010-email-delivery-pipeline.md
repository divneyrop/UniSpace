# UNISPACE-BE-010 - Email delivery pipeline

Ticket ID: UNISPACE-BE-010
Title: Transactional email delivery and retry
Gap Reference: GAP-004 (`STATUS.md` section 8.1)

Status:
Implemented. Provider-agnostic SMTP and post-commit delivery/retry are in place;
invitation delivery observability was completed in MVP Phase 1. D-16 is
resolved.

Objective:
Turn notification records into delivered email through a configurable provider,
recording delivery state and failures so booking workflows never depend on the
mail server being available.

Scope:
- Wire email settings from the environment: `EMAIL_HOST`, `EMAIL_PORT`,
  `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT`,
  `DEFAULT_FROM_EMAIL` and `EMAIL_BACKEND`, with the console backend as the
  development default. Keep secrets in the environment only and never log them.
- Add `EmailDelivery` in `apps/notifications`:
  - `id` UUID, `notification` FK (`PROTECT`), `recipient` email, `subject`,
    `body`, `status` (`pending`, `sent`, `failed`), `attempts`, `last_error`,
    `created_at`, `sent_at`.
  - Index `(status, created_at)`.
- Create one delivery row per notification inside the same
  `transaction.on_commit` callback that creates the notification
  (BE-009), then send synchronously after commit through
  `django.core.mail.EmailMultiAlternatives` with a plain-text body and a link to
  `FRONTEND_BASE_URL`.
- Catch every send error: mark `failed`, store a truncated error string
  without credentials, keep attempts and leave the committed booking intact.
  A delivery failure must never surface as a booking failure.
- Add the management command `send_pending_emails --limit=<n>` to send pending
  rows and retry failed rows, so a platform cron/manual operator can recover
  delivery without Celery or Redis.
- Register `EmailDelivery` read-only in Django admin for support visibility.
- Move invitation email sending onto the configured backend and schedule it
  after the invitation transaction commits (current behaviour already uses
  `send_mail`; keep the token URL construction unchanged).
- Persist invitation delivery attempts separately from notification
  `EmailDelivery`: status, recipient, attempts, safe error class and timestamps
  only. Never persist the invitation token, URL or body. Invitation retry uses
  the existing resend operation, which rotates the token and creates a new
  delivery attempt.
- Email bodies contain the resource name, campus, campus-local interval and the
  action outcome; no passwords, tokens, review-note free text or other users'
  email addresses.

Out of Scope:
- Invitation retry by replaying an old email: resending rotates the token and
  is the supported recovery path.
- Reminder emails and scheduled notifications (no scheduler approved).
- HTML templates beyond a simple accessible text/HTML pair.
- Email preference centre or unsubscribe flow.
- Celery, Redis or a managed task queue.

Acceptance Criteria:
- Notification emails are sent only after their creating transaction commits,
  and a failed send does not roll back or alter the booking transition.
- Delivery rows move `pending` -> `sent` or `failed` with attempts and a safe
  error message; no secret or token appears in stored errors or logs.
- `send_pending_emails` sends pending rows and retries failed rows up to the
  given limit and is safe to run repeatedly.
- The console backend remains the development default, and production refuses
  to silently use it once BE-014's startup validation lands.
- Invitation emails use the same provider configuration and are scheduled after
  commit.
- No email is sent to a user whose membership was suspended before the
  callback runs (recipient resolved at notification creation time).

Test Cases:
- TC-01 An approved booking with the console backend creates one `sent`
  delivery addressed to the requester.
- TC-02 A mocked send failure marks the row `failed`, stores the message, keeps
  attempts at `1` and leaves the booking approved.
- TC-03 `send_pending_emails` sends pending rows, skips rows already `sent`, and
  retries `failed` rows up to `--limit`.
- TC-04 Running the command twice does not duplicate a successful send.
- TC-05 The delivery body contains the resource, campus and interval and does
  not contain the recipient's password, tokens or another user's email.
- TC-06 A booking transition that rolls back creates no delivery row.
- TC-07 Invitation creation with a mocked transport sends exactly one email
  after commit and keeps the existing `/#invite=<token>` URL format.
- TC-08 Missing SMTP host in a production configuration is reported by the
  startup check (BE-014) rather than at first send.
- TC-09 Admin access to `EmailDelivery` is read-only and exposes status,
  attempts and last error.

Affected Areas:
- `backend/config/settings/base.py`
- `backend/apps/notifications/models.py`
- `backend/apps/notifications/migrations/0002_emaildelivery.py` (new)
- `backend/apps/notifications/email.py` (new)
- `backend/apps/notifications/management/commands/send_pending_emails.py` (new)
- `backend/apps/notifications/admin.py`
- `backend/apps/institutions/invitations.py`
- `backend/apps/notifications/test_email_delivery.py` (new)
- `backend/.env.example`
- `docs/MVP TDD.md`
- `docs/STATUS.md`

Dependencies:
- BE-009 for notification records and their `on_commit` creation point.
- Provider choice (TDD D-16) must be confirmed before production.

Assigned Agent:
VS Code (Copilot SDK)
