# Institution Provisioning Guide

`provision_institution` creates an institution and its structural catalogue
from operator-supplied JSON. It is for staging or production onboarding; it is
not a demo-data seeder. It never creates users, memberships, invitations,
bookings, maintenance, notifications, or historical analytics data.

## Before you start

- Prepare a UTF-8 JSON file and keep it in a restricted operator-controlled
  location. Do not commit private institutional contacts or onboarding files.
- Confirm the active Django settings and database target. Production settings
  and credentials must point at the intended PostgreSQL environment.
- Make sure every campus’s official IANA timezone is confirmed. The command
  requires a timezone and does not guess or default one.
- The institution API has `pending`, `active`, and `suspended` states. The
  command creates new institutions as `pending`; tenant APIs reject access
  while pending. `inactive` is used by campus/building/resource models, not by
  the Institution model.

## Dry-run and apply

From the backend directory, first validate the proposed records and inspect
the report:

```powershell
python manage.py provision_institution --file C:\secure\onboarding\sample-institution.json --dry-run
```

The default is also dry-run. It performs the relational checks in a database
transaction and rolls every write back before returning. It prints the
institution UUID that would be assigned, the source-file SHA-256, and created
and reused record counts.

After reviewing the file and report, deliberately apply it:

```powershell
python manage.py provision_institution --file C:\secure\onboarding\sample-institution.json --confirm
```

`--confirm` is required for all writes in every environment, including staging
and production. There is no delete, reset, flush, or activation flag. When
running on Render, execute the same command in a shell attached to the intended
service and verify that its `DATABASE_URL` points at the intended Neon database
before using `--confirm`.

## JSON schema, version 1

The top-level fields are all required. Empty catalog/building/resource arrays
are allowed where the schema permits them; at least one campus is required.
Unknown fields are rejected so typos and attempted identity/operational writes
do not pass silently.

```json
{
  "schema_version": 1,
  "institution": {
    "name": "Example University",
    "email": "operations@example.test",
    "phone": "+254700000000",
    "max_booking_duration_minutes": 180,
    "max_advance_booking_days": 45
  },
  "resource_types": [
    { "key": "classroom", "name": "Classroom", "description": "Teaching room" }
  ],
  "resource_features": [
    { "key": "projector", "name": "Projector" },
    { "key": "whiteboard", "name": "Whiteboard" }
  ],
  "campuses": [
    {
      "key": "main",
      "name": "Main Campus",
      "location": "Nairobi",
      "timezone": "Africa/Nairobi",
      "max_booking_duration_minutes": 120,
      "buildings": [
        {
          "key": "science-block",
          "name": "Science Block",
          "description": "Science teaching facilities",
          "resources": [
            {
              "key": "lab-1",
              "name": "Computer Lab 1",
              "resource_type_key": "classroom",
              "description": "Teaching lab with fixed workstations",
              "capacity": 32,
              "feature_keys": ["projector", "whiteboard"]
            }
          ]
        }
      ]
    }
  ]
}
```

This example uses fictional organization data and a reserved `.test` email
domain; replace it with approved institution data in a private onboarding
file. No example institution dataset is shipped with the application.

### Fields

| Object | Required fields | Optional fields and rules |
| --- | --- | --- |
| Root | `schema_version` (integer `1`), `institution`, `campuses`, `resource_types`, `resource_features` | No additional fields are accepted. |
| Institution | `name` | `email`, `phone`, `max_booking_duration_minutes`, `max_advance_booking_days`. Blank/omitted contact fields are allowed. Caps accept `null` to inherit, or a positive whole number no higher than platform caps: 240 minutes and 60 days. |
| Resource type | `key`, `name` | `description`, `is_active` (defaults to `true`). Created as institution-specific. |
| Feature | `key`, `name` | `description`. Created as institution-specific. |
| Campus | `key`, `name`, `timezone`, `buildings` | `code` (optional, max 32 chars), `location`, and the two optional booking caps. `timezone` must be an explicitly supplied IANA name. |
| Building | `key`, `name`, `resources` | `code` (optional, max 32 chars) and `description`. |
| Resource | `key`, `name`, `resource_type_key`, `feature_keys` | `description` and non-negative integer/null `capacity`. `feature_keys` must be an array, even when empty. New resources use the model’s active default. |

All names are trimmed and must not be blank. Keys are lowercase dataset-local
identifiers using letters, numbers, `_`, and `-`; keys connect JSON objects but
are not stored in the database. Campus/building `code` values remain optional.

## Identity and natural-key rules

The current data model does not have an Institution code field. At runtime,
institutions are identified by their UUID primary key. During provisioning,
the normalized institution name is the lookup natural key; an ambiguous
same-name match is rejected instead of guessing which institution to reuse.
The provisioning command serializes runs for the same institution name in
PostgreSQL.

| Record | Provisioning natural key |
| --- | --- |
| Institution | Case-insensitive, whitespace-normalized institution name (global). |
| Campus | Non-empty code within the institution when supplied; otherwise normalized name within the institution. |
| Building | Non-empty code within its campus when supplied; otherwise normalized name within its campus. |
| Resource type | Normalized name within the institution. |
| Resource feature | Normalized name within the institution. |
| Resource | Normalized name within its building. |

Resource type/feature keys and campus/building/resource keys in the JSON are
references for the current file only. Changing a JSON key while retaining its
natural values does not create another record. Changing a natural value is not
an update: unmatched input is additive, existing supplied-field differences
are rejected, and existing records are never renamed, overwritten, deactivated,
or deleted by this command.

Since codes are optional in the current schema, records without codes use
parent-scoped names. If that name matches more than one existing row, the
command rejects the ambiguity and asks the operator to resolve the records or
provide a stable code. Names/codes are application-level natural keys here;
the existing database uniqueness constraints continue to enforce non-empty
campus and building codes and institution-scoped resource-type/feature names.

## Idempotency and reconciliation

- An identical re-run reuses the same records and creates no duplicates.
- The command is additive. It does not remove structural records absent from
  the input file.
- Only fields present in the input are compared during reuse, except campus
  timezone and resource type/feature associations, which are required inputs
  and always compared. Omitted optional fields on an existing record are left
  alone. On a new record, omitted optional values use model defaults.
- An explicitly supplied value that differs from an existing value is a
  conflict. The command reports the object path and differing fields; it does
  not update them. `updated` remains zero by design.
- If any object or relationship fails validation, the entire transaction is
  rolled back. Correct the input or resolve the conflicting existing record,
  then run dry-run again before applying.
- Confirmed runs create an immutable institution audit event with the source
  file hash and created/reused counts. Dry runs persist no records or audit
  events.

## Activation and access

Provisioning never changes an institution to `active`. After provisioning,
review the institution in the Platform Console and activate it there through
the platform-only lifecycle API. That transition is audited. Only after
activation should the operator invite the first Institution Admin through the
existing Django Admin invitation action. The command itself creates no identity
or invitation. `/admin/` uses a separate Django session and does not share the
UniSpace frontend JWT session.

## Failure and recovery

The command performs structural writes in one database transaction. A
validation, relationship, uniqueness, or database error aborts the run and
rolls back the institution and every dependent row created during that run.
The command has no cleanup/reset option and does not delete existing records.
Inspect the path-specific error, resolve any operator-managed conflict, rerun
the dry-run, and apply only after reviewing the result. PostgreSQL advisory
locking prevents two provisioning commands for the same normalized institution
name from racing each other.
