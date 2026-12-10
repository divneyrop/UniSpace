# Institution Onboarding & Operations Guide

**Audience:** the person preparing a local v1 demonstration and the first
institution’s platform and institution administrators.

This guide describes local institution onboarding. Structural provisioning is
available through the operator command in [Institution Provisioning Guide](PROVISIONING.md).
Demo users and booking scenarios still require a separate future seeding tool.

## Before the onboarding session

1. Follow [Local V1 Setup](LOCAL_V1.md) and confirm PostgreSQL, Django, and Vite
   are running.
2. Sign in to Django admin using the platform superuser. Keep this account for
   institution bootstrap; do not hand it to the institution as its admin login.
3. Prepare and validate the institution’s campuses and catalogue using the
   provisioning JSON and `provision_institution --dry-run`. Review the report,
   then apply it with `--confirm`. See the provisioning guide for the schema,
   natural keys, and safety behavior.
4. The command creates the institution as `pending`. After confirming the
   institutional setup, an authorized Platform Admin activates it in the
   Platform Console. The Institution model uses `pending`, `active`, and
   `suspended`; `inactive` applies to campus/building/resource lifecycle.
5. In Django Admin, use **Invite Institution Admin** on the institution record.
   The Platform Console’s **Open Django Admin** link opens `/admin/` in a
   separate session. Enter the first administrator’s email and send the
   invitation.
6. For local mail, retrieve the invitation URL from the backend console and
   open it in the frontend. In a deployed environment this step requires a
   configured production mail backend and a verified frontend base URL.
7. Have the Institution Admin accept the invitation and sign in using their
   own account.

## Configure the institution

Perform this setup before creating booking or maintenance records.

1. In **Institution settings**, enter the institution contact information and,
   if needed, lower the maximum booking duration or advance window. Blank values
   inherit platform caps (four hours and 60 days).
2. In **Resource management**, create each campus with a clear name, code, and
   location.
3. In **Institution settings → Campus timezones**, set each campus’s IANA
   timezone. Check the campus’s official local timezone; do not guess from the
   operator’s current browser location.
4. Create buildings under each campus.
5. Create institution resource types and features, then enter representative
   rooms/labs/equipment with meaningful names, descriptions, capacity, and
   feature tags.
6. Create or invite Campus Managers. Assign each manager to only the campuses
   they operate. Check their scope by signing in as that manager.
7. Invite lecturers and students. Campus Managers can invite these member
   roles for their assigned campus scope; Institution Admins can invite across
   the institution.

**Timezone is an onboarding dependency.** The campus timezone cannot be
cleared and becomes immutable after any booking or maintenance record exists
for that campus. Correct it before demonstration data, user testing, or real
operations begin.

## Suggested presentation scenario

Use a clearly identified demo institution and synthetic accounts/data. Do not
use personal student or staff data in a presentation database.

1. Sign in as a Student and search for a room by campus, capacity, and feature.
2. Pick a future interval in campus-local time and run availability discovery.
3. Submit a request with a clear purpose; point out that it remains pending.
4. Sign in as the assigned Campus Manager and review the request. Approve it,
   then show the requester’s updated status and notification.
5. Create a second request that overlaps the approved booking and show the
   conflict feedback.
6. As a manager, schedule maintenance on an otherwise free resource and show
   that the interval disappears from availability. Try a maintenance interval
   that overlaps an approved booking to show conflict protection.
7. As the Institution Admin, show membership roles/assignments, the audit
   history, campus timezone settings, and the booking activity reports.

Structural records can be created with the provisioning command. For repeatable
presentation users and booking scenarios, see the planned
[Demo Scenario Seeding Plan](SEEDING_PLAN.md); no scenario seeder is available
yet. Until then, create demo operational records manually or with a separately
reviewed local-only script.

## Routine operations

- **Invitation delivery:** inspect invitation email status in the institution
  workflow/admin if delivery fails; fix mail configuration, then use the
  invitation resend action. Resending rotates the token, so only the newest
  link remains valid.
- **Password reset:** verify the configured mail backend and frontend URL. The
  user receives a generic request response regardless of whether the email is
  eligible; reset links are single-use and time-limited.
- **Unavailable booking controls:** confirm the selected resource’s campus has
  an IANA timezone set in Institution settings.
- **Timezone correction rejected:** if any booking or maintenance record
  exists for that campus, the timezone is locked. Resolve the data discrepancy
  under a reviewed data-change procedure; do not bypass the API validation.
- **Manager cannot see a record:** verify the active institution and campus
  assignment before changing permissions.
- **Unexpected conflict:** inspect approved bookings and scheduled/in-progress
  maintenance on the same resource and interval. Availability results are
  point-in-time and are recalculated at writes.
- **Email retry:** the `send_pending_emails` management command retries
  eligible pending/failed delivery records. Run it only after checking the
  mail configuration and operational policy.

## Closeout checklist

- The institution and every demo campus have the correct status and timezone.
- Resource/building hierarchy and capacity/features make sense to the audience.
- Demo member roles and campus assignments match the intended scenarios.
- Synthetic accounts have safe, known local credentials and no reused
  production passwords.
- Booking and maintenance records use future/past dates appropriate for the
  presentation date and campus timezone.
- The demo database and console email are clearly separated from any future
  production environment.
