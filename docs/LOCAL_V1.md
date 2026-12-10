# Run UniSpace locally

This guide runs the one institution v1 on a developer machine. Local setup uses
PostgreSQL, Django's development settings, and console email. It does not require
a hosted database, email provider, analytics account, or deployment service.
For role capabilities and first-institution configuration, see the
[Product Guide](PRODUCT_GUIDE.md) and
[Onboarding & Operations Guide](ONBOARDING_OPERATIONS.md). The proposed seed
command is not implemented; see the [Seed Data Plan](SEEDING_PLAN.md).

## Requirements

- Python 3.11 or newer
- Node.js 20 or newer and npm
- PostgreSQL 14 or newer, with permission to create a database

PostgreSQL is required for the booking overlap constraint (`btree_gist` and a
GiST exclusion constraint). Do not use SQLite for a working v1 installation.
The migrations install `btree_gist` in the configured database.

## Prepare the database and backend

From the repository root, create a PostgreSQL role and database for local use.
For example, in `psql` as a PostgreSQL administrator:

```sql
CREATE ROLE unispace WITH LOGIN PASSWORD 'unispace';
CREATE DATABASE unispace OWNER unispace;
```

Use a different password if the database is reachable beyond your own machine.
Copy `backend/.env.example` to `backend/.env`, replace the example development
secret with a random local-only value, then set `DATABASE_URL` to your local
database. The example URL is
`postgres://unispace:unispace@127.0.0.1:5432/unispace`.

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createcachetable
python manage.py createsuperuser
python manage.py runserver
```

The default settings are `config.settings.development`. They keep local
security settings suitable for localhost. Email defaults to Django's console
backend: invitation messages and links appear in the backend terminal. The
health endpoint is available at <http://127.0.0.1:8000/health/> and the Django
admin is at <http://127.0.0.1:8000/admin/>.

## Create and onboard the first institution

1. Sign in to Django admin with the superuser you just created. A Django
   superuser has the platform-admin role in UniSpace.
2. In **Institutions**, create the institution and set its status to **Active**.
   Save it, then use **Invite Institution Admin** on that institution's page.
3. Enter the first administrator's email. Open the invitation URL printed in
   the backend terminal and accept it in the frontend. The first administrator
   can then invite campus managers, lecturers, and students from the app.
4. Sign in as the Institution Admin. Create campuses and set each campus's IANA
   timezone (for example `Africa/Nairobi`), then add buildings, resource types,
   features, and resources. Assign campus managers to the campuses they manage.
5. Sign in as a lecturer or student, find a resource, submit a booking request,
   then review it as a campus manager. Discovery displays campus-local time;
   the booking service checks conflicts again at submission and approval.

## Run the frontend

In a second terminal, from the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173/>. The frontend defaults to the local API at
`http://127.0.0.1:8000/api/v1`; override it with `VITE_API_BASE_URL` only when
your local API uses a different address.

## Local integrations and deployment boundary

| Capability | Local v1 | Deployment requirement |
| --- | --- | --- |
| Database | PostgreSQL on the developer machine | Managed PostgreSQL with TLS and backups |
| Email | Django console backend; messages are printed locally | SMTP or another configured Django email backend |
| Frontend and API | Vite and Django development servers | Hosted frontend and Django WSGI server |
| Analytics | Local database queries and in-app reports | No separate analytics service is required |
| Static assets | Vite development server | Production static collection/serving configuration |

Python packages are listed in `backend/requirements.txt`; frontend packages are
locked in `frontend/package-lock.json`. Production settings stay separate and
strict in `backend/config/settings/production.py`. They require production
secrets, PostgreSQL, HTTPS origins, and a non-console email backend. Do not use
production settings or credentials for local onboarding, and do not treat this
local workflow as a deployment verification.
