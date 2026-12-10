# UniSpace

> A campus resource operations workspace for discovering, booking, managing,
> and reporting on shared institutional spaces.

## What it does

UniSpace gives institutions one place to organize campuses, buildings, rooms,
labs, and other shared resources; lets members discover resources and request
one-off bookings; routes requests through a review workflow; and accounts for
maintenance that blocks a resource. Institution administrators manage
membership and policy. Campus managers work within assigned campuses. Analytics
summarize booking activity and booked hours.

The current MVP is suitable for a local presentation and guided institution
onboarding. Staging validation and production release gates remain open; see
[Release Readiness](docs/RELEASE_READINESS.md).

## Start here

- [Documentation index](docs/DOCS_INDEX.md)
- [Product & User Guide](docs/PRODUCT_GUIDE.md)
- [Institution Onboarding & Operations](docs/ONBOARDING_OPERATIONS.md)
- [Institution Provisioning Guide](docs/PROVISIONING.md)
- [Run UniSpace locally](docs/LOCAL_V1.md)
- [API Reference](docs/API_REFERENCE.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Demo Scenario Seeding Plan](docs/SEEDING_PLAN.md) — planned separately from
  structural institution provisioning.
- [Security & Privacy Notes](docs/SECURITY_AND_PRIVACY.md)
- [Engineering Status](docs/STATUS.md) and [Roadmap](docs/ROADMAP.md)

## Technology

- **Frontend:** React, Vite, Axios, Bootstrap 5, and UniSpace CSS using Archivo
  and Newsreader.
- **Backend:** Django 5.2, Django REST Framework, and Simple JWT.
- **Database:** PostgreSQL for normal local v1 and deployed use. Booking
  overlap protection relies on PostgreSQL `btree_gist` and a GiST exclusion
  constraint.
- **Email:** Django email backend; local v1 defaults to console delivery.
- **Production configuration:** strict Django production settings are present
  in `backend/config/settings/production.py`; actual deployment is a separate
  release gate.

## Repository map

```text
backend/   Django API, domain apps, migrations and settings
frontend/  React/Vite client and UI
docs/      Product, onboarding, engineering and release documentation
```

## Proprietary notice

This repository contains proprietary and confidential software.

Copyright © 2026 Divney. All rights reserved. No part of this project may be
copied, reproduced, distributed, modified, or commercialised without prior
written permission from the project owner.
