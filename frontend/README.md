# SentinelOps Frontend

The SentinelOps frontend is a responsive security operations interface for the
SentinelOps backend. It displays ingested security events, detection incidents,
dashboard metrics, incident status changes, and events associated with an
incident.

This directory contains the Next.js application. The backend API and PostgreSQL
database run separately. For the complete project overview, backend setup, and
architecture, see the [repository README](../README.md).

## Features

- View event records and filter by severity, source, event type, and outcome.
- Paginate event results with the backend's `skip` and `limit` parameters.
- View dashboard totals for events and incidents.
- View active incident counts and incident counts grouped by severity and status.
- View event activity for the latest seven reporting days.
- Review incident details, source, rule name, timestamps, and related events.
- Update incident status through the FastAPI API.
- Use a responsive dark SOC interface on desktop and mobile layouts.

The frontend is a presentation and management interface. Detection, incident
deduplication, and background worker execution are handled by the Python backend.

## Technology Stack

| Area | Technology |
|---|---|
| Frontend framework | Next.js 16 |
| UI library | React 19 |
| Language | TypeScript |
| Styling | Tailwind CSS 4 |
| Charts | Recharts |
| Icons | Lucide React |
| Backend | FastAPI with Python |
| Data access | SQLAlchemy |
| Database | PostgreSQL |
| Backend testing | Pytest |
| Frontend testing | Vitest, React Testing Library, jsdom |

Frontend framework and library versions are defined in `package.json`.

## Project Structure

```text
SentinelOps/
├── app/
│   ├── api/                 # FastAPI event, incident, and dashboard routes
│   ├── core/                # Database and detection configuration
│   ├── models/              # SQLAlchemy models and associations
│   ├── schemas/             # Pydantic request and response schemas
│   ├── services/            # Detection and worker processing services
│   └── workers/             # Runnable background detection worker
├── migrations/
│   └── versions/            # Alembic migrations
├── tests/                   # Backend unit, API, and PostgreSQL integration tests
└── frontend/
    ├── public/              # Static public assets
    └── src/
        ├── app/
        │   ├── page.tsx              # Dashboard
        │   ├── events/page.tsx       # Event list and filters
        │   └── incidents/page.tsx    # Incident list, details, and status updates
        ├── components/
        │   ├── app-shell.tsx         # Responsive navigation shell
        │   └── ui.tsx                # Shared panels and status components
        ├── lib/
        │   ├── api.ts                # Backend API client
        │   ├── format.ts             # Timestamp formatting
        │   └── types.ts              # Backend-facing TypeScript types
        └── test/
            ├── setup.ts              # Vitest and Testing Library setup
            └── fixtures.ts           # Reusable frontend test fixtures
```

## Prerequisites

The project was verified in this environment with:

| Tool | Verified version |
|---|---|
| Node.js | 24.16.0 |
| npm | 11.13.0 |
| Python | 3.12.10 |
| PostgreSQL | 18.4 |
| Git | 2.45.1 |

Python 3.12 is the application runtime used by the backend configuration. Node.js
and npm versions are not enforced through `package.json`; the versions above are
the verified development environment.

PostgreSQL 18.4 is the local integration-test environment. PostgreSQL must be
running and accessible before starting the backend or worker.

## Installation and Setup

Run repository commands from PowerShell.

### 1. Clone the repository

```powershell
git clone https://github.com/Aravindan-001/SentinelOps.git
Set-Location SentinelOps
```

### 2. Create a Python virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell script execution is restricted, activate the environment another
way that is permitted by your system policy, or invoke Python commands through
the virtual environment explicitly.

### 3. Install backend dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Install frontend dependencies

```powershell
Set-Location frontend
npm install
Set-Location ..
```

Use `npm install` from the existing `frontend` directory. Do not reinstall or
replace the existing frontend project.

### 5. Configure PostgreSQL

Create separate databases for normal development and testing. Do not use a
production database for tests.

Example databases:

```sql
CREATE DATABASE sentinelops;
CREATE DATABASE sentinelops_test;
```

Adjust database names and ownership to match your local PostgreSQL setup. The
PostgreSQL integration suite specifically expects a database named
`sentinelops_test`.

### 6. Configure the backend `.env`

Copy the supplied environment template:

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env` using a PostgreSQL SQLAlchemy URL. Do not commit
the `.env` file or paste real credentials into documentation or source control.

Example placeholder format:

```text
DATABASE_URL=postgresql+pg8000://<username>:<password>@<host>:5432/<database>
```

URL-encode special characters in usernames or passwords.

### 7. Apply migrations

With the virtual environment active:

```powershell
python -m alembic upgrade head
```

The migration command requires `DATABASE_URL` to target the intended development
database.

## Running the Application

Start each component in a separate PowerShell terminal.

### FastAPI backend

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

Default API URL:

```text
http://127.0.0.1:8000
```

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

### Background detection worker

```powershell
.\.venv\Scripts\Activate.ps1
python -m app.workers.detection
```

The worker uses the same PostgreSQL database as the API. It polls pending
detection jobs and processes automatic rule evaluation separately from HTTP
event ingestion.

### Next.js frontend

```powershell
Set-Location frontend
npm run dev
```

Default frontend URL:

```text
http://localhost:3000
```

The frontend API client sends browser requests to `/backend-api/v1`. The Next.js
rewrite in `next.config.ts` forwards those requests to
`http://127.0.0.1:8000/api/v1` by default. Set `SENTINELOPS_API_URL` when the
FastAPI server is reachable at another URL.

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Backend runtime | SQLAlchemy/PostgreSQL connection used by the API, migrations, and worker. |
| `SENTINELOPS_API_URL` | Frontend, optional | FastAPI origin used by the Next.js API rewrite. Defaults to `http://127.0.0.1:8000`. |
| `SENTINELOPS_TEST_DATABASE_URL` | PostgreSQL tests only | Dedicated SQLAlchemy URL for the local `sentinelops_test` database. |

Do not place test credentials in `.env` or commit secrets. The PostgreSQL
integration fixtures require `SENTINELOPS_TEST_DATABASE_URL`, validate that it
uses PostgreSQL and targets exactly `sentinelops_test`, and skip safely when it
is absent. They never fall back to `DATABASE_URL`.

PowerShell example for a test-only variable:

```powershell
$env:SENTINELOPS_TEST_DATABASE_URL = "postgresql+pg8000://<username>:<password>@localhost:5432/sentinelops_test"
```

Unset it after testing if it should not remain in the current terminal:

```powershell
Remove-Item Env:SENTINELOPS_TEST_DATABASE_URL
```

## API Documentation

The FastAPI application exposes these implemented routes:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Check service status and PostgreSQL connectivity. |
| `POST` | `/api/v1/events` | Save an event and a pending detection job in one database transaction. |
| `GET` | `/api/v1/events` | List events, newest first, with `skip`, `limit`, severity, source, event type, and outcome filters. |
| `POST` | `/api/v1/incidents` | Create an incident and optionally associate event IDs. |
| `GET` | `/api/v1/incidents` | List incidents with pagination. |
| `GET` | `/api/v1/incidents/{id}` | Retrieve one incident. |
| `PATCH` | `/api/v1/incidents/{id}` | Update incident status or severity. |
| `GET` | `/api/v1/incidents/{id}/events` | List events associated with an incident. |
| `GET` | `/api/v1/dashboard/summary` | Return event/incident totals, active counts, grouped counts, and seven-day activity. |

Event list pagination is bounded by a maximum `limit` of 100. Incident status
values are `open`, `acknowledged`, `in_progress`, `resolved`, and `closed`.
Incident severity values are `low`, `medium`, `high`, and `critical`.

## Testing

Run frontend checks from the `frontend` directory:

```powershell
Set-Location frontend
npm run test
npm run lint
npx tsc --noEmit
npm run build
```

Frontend tests cover the API client, formatters, reusable components, dashboard,
event listing and filters, pagination, and incident selection/status updates.
These Vitest tests run in jsdom and do not provide browser end-to-end coverage.

Run backend tests from the repository root:

```powershell
python -m pytest -q
```

The normal backend suite uses its existing SQLite test behavior for unit/API
coverage. SQLite does not validate PostgreSQL `FOR UPDATE SKIP LOCKED`,
concurrency, or lease behavior.

For PostgreSQL integration tests, create a separate local
`sentinelops_test` database, set `SENTINELOPS_TEST_DATABASE_URL` for the current
PowerShell session, apply the expected Alembic migration head, and run:

```powershell
python -m pytest tests/test_detection_worker_postgres.py -q
```

Never set `SENTINELOPS_TEST_DATABASE_URL` to a production database. The suite
checks PostgreSQL, the database name, and the migration head before integration
tests run.

## Development Notes

The event-to-incident flow is:

```text
Event producer
  -> FastAPI POST /api/v1/events
  -> Event and pending DetectionJob in one transaction
  -> PostgreSQL queue
  -> Background worker
  -> Detection engine
  -> Incident creation or deduplication
```

The current failed-login rule requires ten matching structured authentication
events from the same source within five minutes. Correlation uses each
triggering event's created timestamp rather than the worker's processing time.
The matching threshold and severity are implemented as a high-severity rule.

The worker claims jobs with PostgreSQL `FOR UPDATE SKIP LOCKED`, maintains lease
metadata, retries failed jobs with bounded delays, recovers stale processing
leases, and marks jobs failed after their attempt limit.

Detection changes and job completion are committed in the worker transaction.
Repeated processing and concurrent detection use source/rule deduplication and
database constraints to avoid duplicate active incident associations.

Event ingestion preserves legacy events: structured detection fields are
optional, but when structured fields are used, category, action, and outcome
must be supplied together.

## Roadmap and Limitations

Implemented:

- Backend event ingestion and incident APIs.
- Dashboard summary API.
- PostgreSQL-backed detection jobs and background worker.
- Failed-login threshold detection and active incident deduplication.
- Responsive Next.js dashboard and management interface.
- Frontend and backend automated test coverage.

Not implemented or not established as project functionality:

- User authentication and authorization.
- Role-based access control.
- Automated security response or remediation workflows.
- Cloud-provider integrations.
- Production deployment and infrastructure configuration.
- Continuous production monitoring and alerting delivery.
- Browser end-to-end test coverage.

SentinelOps is a learning-focused MVP, not a production-ready security platform.
