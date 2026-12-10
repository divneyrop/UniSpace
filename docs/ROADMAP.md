# UniSpace Engineering Roadmap

Updated: 2026-12-10

Read this alongside [Engineering Status](STATUS.md) and [Release Readiness](RELEASE_READINESS.md).
The MVP supports local presentation and guided onboarding; this roadmap does
not represent production deployment or launch approval.

This roadmap separates MVP delivery from deferred product features. Current
implementation and verification details remain in [STATUS.md](STATUS.md).

### Institution provisioning (implemented locally)

- Provision an institution’s structural catalogue from validated operator JSON.
- Use a dry-run by default, explicit confirmation for writes, transaction
  rollback on failure, and a confirmed-run audit event.
- Keep new institutions pending for a separate authorized activation step.
- Keep user identities, invitations, and presentation booking scenarios in a
  separate future seeding workflow.

## MVP delivery sequence

### Phase 1 — SEC-001: Security baseline (in progress)

- Audit tenant resolution, tenant/campus-scoped querysets and object permissions.
- Maintain multi-tenant fixtures and an endpoint/method authorization matrix.
- Add focused tenant-isolation and role/campus authorization tests.
- Run the security suite in PostgreSQL CI.

**Exit:** Cross-tenant isolation tests pass in CI, with supported methods and
role/campus decisions represented in the security matrix.

### Phase 2 — Shared one-off scheduling and availability (implemented locally)

- Audit the existing availability checks and shared Resource-row transaction
  locking across bookings and maintenance.
- Consolidate duplicated interval decisions only where the audit finds them.
- Preserve one-off booking and maintenance behavior, campus-local timezone
  interpretation, and transactional conflict validation.

**Exit:** One-off booking, maintenance, and discovery can use the same
availability rules without changing lifecycle behavior.

Booking and maintenance lifecycle services continue to share Resource-row
locking and conflict rules. Discovery applies those same approved-booking and
blocking-maintenance overlap rules as a point-in-time filter.

### Phase 3 — BE-013: Availability-aware resource discovery (implemented locally)

- Add interval-aware resource filtering using the existing scheduling rules.
- Treat availability as a point-in-time result; booking creation still checks
  conflicts transactionally.
- Add regression and query/performance coverage.

The existing BE-013 ticket does not return generated slots or alternative-slot
suggestions. Those need a separate product/API contract before being added; do
not expand BE-013 implicitly.

**Exit:** Discovery and booking validation agree on availability for one-off
bookings and maintenance.

### Phase 4 — Frontend discovery integration (implemented locally)

- Extend Browse Resources, Resource Details, and the booking form with
  authoritative availability results.
- Preserve My Bookings and existing requester/reviewer flows.
- Handle conflicts and campus-local time feedback.

**Exit:** Student and authorized administrator one-off workflows work end to
end locally. Staging end-to-end verification remains in Phase 5.

### Phase 5 — Release verification

- Run backend/frontend regression and tenant-isolation CI.
- Verify one-off booking, amendments, maintenance conflicts and concurrency.
- Complete staging end-to-end, accessibility, responsive and production
  configuration review.

**Exit:** Release-readiness approval.

## Deferred feature backlog: recurring bookings

Recurring bookings are deferred until after the MVP. This is a product feature
with unresolved domain rules, not an MVP prerequisite. Do not add recurrence
fields or partial occurrence behavior to the current Booking model before an
architecture specification is approved.

Future discovery/design work should define:

- BookingSeries and occurrence relationships and lifecycle ownership.
- Weekly recurrence generation, bounds, campus timezone and DST behavior.
- Academic calendar integration and institutional term boundaries.
- Partial conflicts, including whether valid occurrences can be accepted when
  other occurrences conflict.
- Maintenance exceptions and their effect on individual occurrences.
- Series and occurrence amendment, cancellation and approval scopes.
- Idempotent generation, concurrency protection, audit history, and how
  discovery presents recurring occupancy.

**Future exit:** An approved recurring-booking technical specification before
implementation is scheduled. Once approved, add recurrence generation,
conflict, amendment, maintenance, availability, and concurrency suites as
dedicated test modules.

## Deferred platform operations: institution archive and purge

Institution archiving is a post-MVP lifecycle improvement. For now, use
**Suspend** to block access while preserving the institution and its records.
Archiving should remove an institution from normal active operations without
deleting bookings, invitations, memberships, or audit history.

Design and implement this after the local MVP onboarding flow:

- Add a reversible archived state/action with an explicit reason and immutable
  audit event. Keep archived institutions visible to Platform Admins in a
  dedicated filter and provide a controlled restore action.
- Prevent archived institutions from normal tenant login, invitations, and
  operational writes while retaining records for review and retention.
- Define institution data retention, export, legal-hold, and backup requirements
  before offering permanent deletion.
- If permanent purge is approved, make it a separate, explicitly confirmed
  operator workflow with a clear retention check and a report of related data;
  do not make institution deletion cascade silently from Django Admin.

Archiving and permanent purge are not MVP requirements. Suspension remains the
supported way to stop institution access until the archive workflow is built.

## Institution onboarding enablement

The operator guide describes the current manual local onboarding flow. The
repeatable seed command and synthetic presentation dataset are planned in
[`SEEDING_PLAN.md`](SEEDING_PLAN.md); neither is implemented yet. Keep the
command local/demo-only, idempotent, and guarded against production before
using it for repeatable onboarding or presentations.
