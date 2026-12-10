# UniSpace documentation

Use this index to find product, onboarding, engineering, and release information.

## Product and institution teams

- [Product & User Guide](PRODUCT_GUIDE.md) — what UniSpace does, who it is for,
  supported workflows, role capabilities, and current MVP boundaries.
- [Institution Onboarding & Operations Guide](ONBOARDING_OPERATIONS.md) — prepare
  a local institution, invite its first administrator, configure campuses and
  resources, run a presentation, and resolve common setup issues.
- [Institution Provisioning Guide](PROVISIONING.md) — validate and create an
  institution’s structural catalogue from an operator-controlled JSON file.
- [Local V1 Setup](LOCAL_V1.md) — install and run the backend, PostgreSQL, and
  frontend on a developer machine.

## Developers and integrators

- [API Reference](API_REFERENCE.md) — API base path, authentication, tenant
  context, endpoints, filters, errors, and lifecycle constraints.
- [Architecture Overview](ARCHITECTURE.md) — application structure, tenant
  isolation, data flows, booking integrity, and environment boundaries.
- [Demo Scenario Seeding Plan](SEEDING_PLAN.md) — proposed repeatable local
  presentation users and booking scenarios. Structural institution
  provisioning is documented separately; demo scenario seeding is planned.

## Security and release

- [Security & Privacy Notes](SECURITY_AND_PRIVACY.md) — current controls,
  known limitations, data-handling expectations, and production review items.
- [Release Readiness](RELEASE_READINESS.md) — presentation/onboarding readiness
  versus staging and production release gates.
- [Engineering Status](STATUS.md) — implementation handoff and current open
  engineering work.
- [Engineering Roadmap](ROADMAP.md) — MVP scope, sequencing, and deferred work.
- [Architecture Decision Record](ADR-001-UniSpace-Architecture-and-Implementation-Baseline.md)
  — accepted architecture decisions (hosting providers are intended targets,
  not evidence of a deployment).
- [MVP TDD](MVP%20TDD.md) — initial design blueprint and acceptance rules;
  read its current-implementation status notes before treating a proposal as a
  shipped feature.

## Maintenance

Update the relevant guide when a user-visible capability, API contract,
operating procedure, security control, or delivery boundary changes. Prefer
the API source and current implementation over older ticket descriptions.
Keep “implemented,” “verified,” “deployed,” and “planned” as distinct claims.
