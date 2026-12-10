# UniSpace Product & User Guide

**Audience:** Institution leaders, administrators, campus managers, lecturers,
students, and people evaluating the UniSpace MVP.

## What UniSpace is

UniSpace is a campus resource operations workspace. It gives an institution a
shared catalogue of rooms and other facilities, a way for members to find and
request those resources, a review process for booking requests, maintenance
blocks, and operational booking reports.

The core promise is: **find a resource, understand whether the requested time
works, and know what happens next.**

## What the MVP supports

- Multiple institutions in one application, with institution-scoped records
  and memberships.
- A resource hierarchy: **institution → campus → building → resource**.
- Campus-local timezone configuration for displaying and interpreting local
  booking and maintenance times.
- Resource types, institution features, descriptions, capacity, active status,
  and discovery filters.
- One-off booking requests, availability checks, review, cancellation, and
  requests to amend an existing booking.
- Scheduled maintenance that blocks affected resources, with explicit
  lifecycle actions and event history.
- Institution invitations, member role administration, campus assignments,
  in-app notifications, and booking activity reports.
- A platform console for the UniSpace operator to review institutions and
  activate, suspend, or reactivate them with an audit trail.
- Password reset and session sign-out flows.

The product currently supports a local institution onboarding and presentation
workflow. That does not by itself mean a hosted production service has been
deployed or release-certified. See [Release Readiness](RELEASE_READINESS.md).

## Roles and responsibilities

| Role | Main workspace tasks | Scope |
| --- | --- | --- |
| Institution Admin | Set institution booking limits and campus timezones; manage campus hierarchy, catalog, memberships, invitations, campus assignments, booking review, maintenance, and analytics. | Institution-wide, within the active institution. |
| Campus Manager | Manage assigned campus resources and maintenance; review bookings; invite student and lecturer members for assigned campuses; view reports. | Assigned campuses only. |
| Lecturer | Find resources, check a time, request a booking, follow its status, and manage their own requests. | Own bookings and resources visible in the active institution. |
| Student | Find resources, check a time, request a booking, follow its status, and manage their own requests. | Own bookings and resources visible in the active institution. |
| Platform administrator | Review institutions, manage lifecycle, and oversee onboarding in the Platform Console. | Platform-wide setup. Distinct from tenant Institution Admin access. |

Platform Admin accounts are created through a trusted operator process; users
cannot grant themselves platform access through public signup. The **Open
Django Admin** link goes to `/admin/`, which requires a separate Django staff
login even when the operator uses the same email and password.

Every account action is authorized by the backend. Hiding a screen or control in
the frontend is not the security boundary.

## The main workflows

### 1. Prepare an institution

Provision the institution structure, then activate it from the Platform
Console after review. Invite its first Institution Admin, then configure
campuses, each campus timezone, buildings, resource types, features, and
resources. Add manager memberships and assign them to the campuses they manage.
The detailed sequence is in the [Onboarding & Operations Guide](ONBOARDING_OPERATIONS.md).

### 2. Find a space

Members search the active institution’s resource directory, then narrow by
campus, building, type, features, capacity, or status where their role permits.
They can inspect a resource’s location, capacity, features, and details. An
availability result is a point-in-time view of the requested interval; the
server checks again when a booking is submitted and when it is approved.

### 3. Request and review a booking

The requester selects a resource, enters a campus-local start and end time, and
provides a purpose. A new request is pending until a reviewer approves or
rejects it. A requester may edit a pending request, cancel a request they are
allowed to cancel, or ask for an amendment to an existing booking. Amendments
have their own review step; the original booking remains the source of truth
until the amendment is approved.

Booking states are `pending`, `approved`, `rejected`, `cancelled`, and
`completed`. Only approved bookings block the resource calendar. Intervals use
the half-open convention **[start, end)**, so one booking may end at the exact
instant another begins. PostgreSQL and transactional service checks enforce
conflict protection.

### 4. Schedule maintenance

Institution Admins and Campus Managers can create maintenance records for
resources in their scope, reschedule them, start them, complete them, or cancel
them. Scheduled and in-progress maintenance blocks availability. A maintenance
write that conflicts with an approved booking is rejected; it does not silently
cancel or move that booking.

Maintenance states are `scheduled`, `in_progress`, `completed`, and
`cancelled`. The record keeps an event history of lifecycle actions.

### 5. Review operations

Administrators and campus managers can use the booking queue, dashboards,
notifications, and analytics to see pending demand and approved activity.
Membership administration exposes role/status changes and institution audit
history to Institution Admins.

## Time and booking policy

- Every campus needs a valid IANA timezone such as `Africa/Nairobi` before
  booking or maintenance times can be interpreted.
- Enter and read times in the campus’s local timezone. The API accepts
  offset-aware ISO 8601 timestamps; it does not infer a timezone from the
  browser or the server.
- A campus timezone cannot be cleared. Once booking or maintenance records
  exist for a campus, changing its configured timezone is locked. Configure it
  before importing or creating operational records.
- Platform maximums are four hours per booking and 60 days of advance booking.
  An institution or campus may set a lower cap, but cannot raise the platform
  maximum. Blank overrides inherit the parent/platform cap.
- Availability discovery is currently limited to intervals no longer than
  seven days. It filters out overlapping approved bookings and blocking
  maintenance, but it does not reserve the resource.

## Reports and their limits

The reporting workspace provides booking activity counts and booked hours,
ranked resource activity, campus activity, and peak periods grouped by the
campus-local weekday and hour. Institution Admin reports cover the institution;
Campus Manager reports cover assigned campuses.

There is no utilisation percentage yet. UniSpace does not currently store
opening-hour calendars, so it has no defensible denominator for “available
hours.” Peak-period reports require a configured campus timezone.

## Notifications and email

Booking lifecycle events create in-app notifications for relevant members.
Email delivery is configured separately: local development prints messages to
the backend console; an installed service needs a real outbound mail backend.
Invitation delivery attempts are recorded and can be retried by an operator.

## Current MVP boundaries

- Scheduling is **one-off**. Recurring bookings and generated slots are not
  supported.
- Availability checks do not create reservations or temporary holds.
- There is no SCIM/SSO provisioning, academic calendar integration, QR check-in,
  M-Pesa workflow, AI scheduling, live updates, or resource utilisation
  percentage in the MVP.
- The current analytics are read-only queries over operational booking data;
  there is no analytics warehouse or cache.
- A management-command seed process is planned but not implemented. See the
  [Seed Data Plan](SEEDING_PLAN.md).

## Terms

| Term | Meaning |
| --- | --- |
| Institution | The tenant boundary for users, settings, catalogues, and activity. |
| Membership | A user’s role and active/suspended access within one institution. |
| Campus assignment | The set of campuses a Campus Manager is authorized to manage. |
| Resource | A bookable shared space or facility, such as a room, lab, or equipment item. |
| Availability check | A point-in-time check for a resource and interval; it is not a hold. |
| Amendment | A proposed change to a booking that requires review. |
| Campus-local time | A wall-clock time interpreted using that campus’s configured IANA timezone. |
