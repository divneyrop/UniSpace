# UniSpace Release Readiness

## Current readiness statement

The repository contains an MVP suitable for a **local presentation and guided
institution onboarding**. This is an implementation/readiness statement, not a
claim that a production service is deployed, supported, or security-certified.

The current project state is “core one-off workflows implemented; release
verification open.” A recent code change, passing local build, or CI result
must not be described as a successful production launch.

## Readiness stages

| Stage | Meaning | Current evidence/status |
| --- | --- | --- |
| Local development | Run Vite, Django, PostgreSQL, and console email on a workstation. | Setup steps in `LOCAL_V1.md`; verify against the current checkout/environment. |
| Presentation/demo | Demonstrate synthetic institution setup and core role workflows locally. | Product workflows are implemented; presentation data seeding is still manual because no seed command exists. |
| Institution onboarding | Prepare a real institution’s campuses, timezones, hierarchy, members, and workflows. | Local onboarding procedure exists. Before real personal data is used, environment access, data handling, email, privacy, and support procedures must be reviewed. |
| Staging | Verify production-like services, migrations, email, tenant isolation, restore, accessibility, and end-to-end flows. | Open release gate. |
| Production | Operate the app with approved domain, provider, backups, monitoring, incident, privacy, and support controls. | Not asserted as deployed or launch-ready by these docs. |

## Staging/release gates

- Complete the SEC-001 endpoint/method authorization matrix and targeted
  tenant-isolation coverage in PostgreSQL CI.
- Run the current backend/frontend suites against the approved release commit
  (not performed during the documentation audit unless separately requested).
- Complete end-to-end scenarios for authentication, multi-institution
  selection, invitation acceptance/resend/revoke, timezone setup, discovery,
  booking lifecycle/amendment, maintenance conflict, membership actions,
  notifications, password recovery, and analytics.
- Verify current visual layouts at supported desktop/mobile sizes and conduct
  keyboard, focus, screen reader, and color contrast review.
- Provision production-like PostgreSQL, run migrations, confirm `btree_gist`,
  cache table, TLS, backup, and restore procedure.
- Configure strict production environment values and verify Django production
  checks without exposing secrets in logs.
- Verify SMTP/provider delivery, bounce/failure visibility, retry procedure,
  invitation links, reset links, and correct public frontend URL.
- Define monitoring, alerting, incident owner/contact, log retention, data
  retention, institution support, and user privacy notices.
- Review tenant-scoped authorization and admin/manager access with the actual
  institution roles and campus assignments.
- Record the tested commit SHA, environment, migration state, and sign-off.

## Local startup reference

Use [Local V1 Setup](LOCAL_V1.md). Local `runserver`, Vite, and console email
are developer services; do not attach production data or credentials to them.
