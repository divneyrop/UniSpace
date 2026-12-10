# Demo Scenario Seeding Plan

**Status: planned.** Structural institution provisioning is implemented by
[`provision_institution`](PROVISIONING.md). This plan covers the distinct future
tool for local/demo identities and operational scenarios; that seeder is not
implemented and is not available to run today.

## Why a management command

UniSpace presentation scenarios need a connected graph of memberships,
booking events, notifications, and maintenance records. The structural
institution, campus, building, and catalogue graph should be created first
with the provisioning command. Static fixtures are awkward for generated UUID
relationships, environment-specific passwords, and future-relative booking
dates. Prefer a Django management command that calls model/service APIs and
maintains stable natural keys.

## Proposed interface

```text
python manage.py seed_unispace \
  --profile presentation \
  --institution-key north-university-demo \
  --mode ensure
```

Proposed profiles:

| Profile | Purpose | Data |
| --- | --- | --- |
| `minimal` | Smoke walkthrough of the core workflow | Against an already provisioned demo institution: a few synthetic roles and one pending plus one approved booking on existing resources. |
| `presentation` | Product walkthrough across the main screens | Against an already provisioned demo institution: assigned managers, several synthetic members, pending/approved/rejected/cancelled examples, an amendment, maintenance, notifications, and enough historical bookings for reports. |

The command must require an explicit non-production mode/environment. It must
refuse to run when Django is using production settings or when an explicit
production guard is set. Do not implement an unrestricted `--flush`,
`--delete-all`, or broad `--reset` option.

## Dataset contract

- Require an explicit provisioned institution target. The scenario seeder must
  never create or select an institution by a guessed name; the structural
  provisioning guide defines institution matching and campus/building natural
  keys.
- Clearly mark generated identities as synthetic, use deterministic keys for
  scenario-owned records, and reuse those records on reruns without affecting
  institution-owned data.
- Use reserved synthetic addresses such as `@example.test`; never send email
  to those accounts. If the application emits emails during seeding, the
  command must use a safe no-send/console path and clearly report it.
- Never hard-code a reusable password in source control. For local-only demo
  accounts, require a password from a local environment variable or have the
  operator set one interactively; document that mechanism before implementing
  it.
- Verify every targeted campus has its IANA timezone before adding any booking
  or maintenance record. Timezone mutation is locked once operational records
  exist.
- Create scenario data in dependency order: memberships/assignments →
  bookings/amendments/maintenance → notifications as supported by services.
- Use model validation and domain services for operational records. Do not
  bypass transaction, conflict, event, notification, or exclusion-constraint
  behavior by writing around it.
- Derive example times relative to the current date and the selected campus
  timezone. Avoid dates that become stale after a year boundary or cross a DST
  gap/fold. Use explicit offsets when creating timestamps.
- Keep presentation scenarios conflict-safe by default, and create a separate
  clearly named conflict pair only when the scenario specifically demonstrates
  conflict handling.

## Proposed presentation dataset

All names below are illustrative. Use a fictional institution.

### Locations and catalogue

- Pre-provisioned institution: `North University — DEMO`.
- Existing campuses: `Central Campus` (`Africa/Nairobi`) and `Innovation Campus`
  (`Africa/Nairobi`).
- Buildings: `Library`, `Science Block`, and `Innovation Hub`.
- Resource types: `Classroom`, `Lecture theatre`, `Computer lab`, `Meeting room`.
- Features: `Projector`, `Video conferencing`, `Whiteboard`, `Step-free access`.
- Resources: distinct capacities and feature combinations, including one
  inactive resource for the management workflow.

### Synthetic memberships

- One Institution Admin.
- One Campus Manager assigned to Central Campus only.
- One Lecturer and two Students, assigned to the demo institution.
- Optional second institution membership for one synthetic user to show
  institution switching without mixing tenant data.

### Scenarios

1. Pending request awaiting review.
2. Approved future request with a requester notification.
3. Rejected request with a clear reviewer reason.
4. Cancelled historical request.
5. A pending amendment to an approved booking, plus an independent approved
   amendment for notification/history display.
6. Scheduled and in-progress maintenance on free resources.
7. A named conflict scenario where an attempted interval overlaps an approved
   booking, with the attempted conflict represented as documentation/demo
   instructions rather than an invalid persisted booking.
8. A spread of completed/approved records across recent weeks for booked-hours
   and peak-period reports.

The seed data must not claim a utilisation percentage because opening hours are
not modeled.

## Idempotency and safety requirements

- Rerunning the same profile and institution key creates no duplicates.
- Existing records outside the command’s natural-key namespace are untouched.
- A profile upgrade can add missing named records without resetting operator
  changes unless a future explicit versioned update policy is approved.
- Print a concise summary of created, reused, and updated object counts.
- Wrap dependent writes in transactions where practical; on failure, report
  which phase failed and avoid leaving a misleading “complete” dataset.
- Support a dry-run/report-only mode before any write is introduced.
- Include a manual cleanup plan limited to the uniquely keyed demo tenant and
  its related records, with explicit operator review.
- Do not create or modify production institutions, invitations, credentials,
  SMTP messages, or user-owned data.

## Implementation checklist

- [ ] Agree on CLI interface, provisioned-institution selection, profiles, and demo-account credential policy.
- [ ] Add deterministic natural-key helpers and synthetic data definitions.
- [ ] Add `seed_unispace` command with production guard and dry-run mode.
- [ ] Create records through supported model/services and preserve lifecycle
  events and notifications.
- [ ] Add repeatability, conflict, timezone, and production-guard tests.
- [ ] Document exactly how local passwords are set and how data is removed.
- [ ] Verify the scenario from each role’s UI and against report outputs.

Until those items are implemented, follow the manual setup steps in
[Onboarding & Operations](ONBOARDING_OPERATIONS.md).
