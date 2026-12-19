# SentinelOps

**Backend-first Cloud Incident Detection and Response Engine**

## Project Overview

SentinelOps is a backend-first service for ingesting application and infrastructure events, correlating them with detection rules, and managing resulting incidents. The current implementation includes a FastAPI API, PostgreSQL persistence, and a separate background worker.

> **Project status:** Active development. The backend detection and incident-management paths are implemented, but SentinelOps is not production-ready. Automated response workflows and cloud-provider integrations are not implemented.

## Implemented Features

- FastAPI event ingestion with support for legacy events that omit structured detection fields.
- PostgreSQL persistence through SQLAlchemy.
- Incident management APIs for creating, listing, retrieving, and updating incidents.
- Many-to-many Event–Incident associations.
- A rule-based detection engine with an initial failed-login threshold rule: ten matching failures from the same source within five minutes produce a high-severity incident.
- Source-based event correlation and deduplication into an existing active incident.
- A PostgreSQL-backed detection job queue. Event and pending job creation share a database transaction.
- A separate worker process with `FOR UPDATE SKIP LOCKED` job claims, bounded retries, stale-lease recovery, and failure recording.
- Alembic database migrations and automated unit and PostgreSQL integration tests.

The worker evaluates events using each triggering event's timestamp. Jobs can be processed out of order; each job uses its own event-time correlation window.

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| API framework | FastAPI |
| ASGI server | Uvicorn |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| PostgreSQL driver | pg8000 |
| Migrations | Alembic |
| Configuration | python-dotenv |
| Testing | pytest, HTTPX |

## Architecture

```text
Event Producers
      |
      v
   FastAPI
      |
      v
 Event Ingestion
      |
      v
 PostgreSQL
      |
      +---- Events
      |
      +---- Detection Jobs (pending)
                 |
                 v
        Background Worker
                 |
                 v
         Detection Engine
                 |
                 v
   Incident Creation / Deduplication
                 |
                 +------> PostgreSQL
                           Incidents and
                           Event–Incident links
```

`POST /api/v1/events` saves an event and its pending detection job in one transaction, then returns without running detection. The worker claims jobs from PostgreSQL and commits detection changes and job completion together.

## Windows Setup

### Prerequisites

- Python 3.12
- Git
- A PostgreSQL database

### 1. Clone the repository

```powershell
git clone https://github.com/Aravindan-001/SentinelOps.git
Set-Location SentinelOps
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure the database

Create a local `.env` from the supplied template:

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env` to a PostgreSQL connection URL, for example:

```text
DATABASE_URL=postgresql+pg8000://<user>:<password>@<host>:5432/<database>
```

Replace the placeholders with your database details. Do not commit `.env` or expose credentials.

### 5. Apply migrations

```powershell
python -m alembic upgrade head
```

### 6. Start the API

```powershell
python -m uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Interactive API documentation is at `http://127.0.0.1:8000/docs`.

The commands use `python -m` to invoke installed modules through the selected Python interpreter, which is compatible with Windows Application Control restrictions.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Check API and database connectivity. |
| `POST` | `/api/v1/events` | Persist an event and enqueue background detection. Returns the saved event. |
| `POST` | `/api/v1/incidents` | Create an incident, optionally associating existing event IDs. |
| `GET` | `/api/v1/incidents` | List incidents; supports `skip` and `limit` query parameters. |
| `GET` | `/api/v1/incidents/{id}` | Retrieve an incident. |
| `PATCH` | `/api/v1/incidents/{id}` | Update an incident's status and/or severity. |
| `GET` | `/api/v1/incidents/{id}/events` | List events associated with an incident. |

### Event request example

Structured fields are optional for legacy-event compatibility. When supplied, `event_category`, `event_action`, and `event_outcome` must be provided together.

```json
{
  "source": "identity-provider",
  "event_type": "authentication_event",
  "event_category": "authentication",
  "event_action": "login",
  "event_outcome": "failure",
  "severity": "medium",
  "message": "Login attempt failed"
}
```

### Health response

```json
{
  "status": "healthy",
  "service": "sentinelops",
  "database": "connected"
}
```

The endpoint returns HTTP 503 when the database is unavailable.

## Background Worker

Run the worker in a separate terminal, using the same virtual environment and `.env` database configuration as the API:

```powershell
.\.venv\Scripts\Activate.ps1
python -m app.workers.detection
```

The worker polls the PostgreSQL detection-job queue. Jobs are claimed with `FOR UPDATE SKIP LOCKED`; failed attempts are retried with bounded backoff, stale processing leases can be recovered, and jobs that exhaust their attempt limit are marked failed. Keep the worker running separately from the API for queued detections to be processed.

## Testing

Run the unit and API test suite with:

```powershell
python -m pytest -q
```

PostgreSQL-specific concurrency and lease tests are in `tests/test_detection_worker_postgres.py`. They require a separate local PostgreSQL test database named `sentinelops_test`; they must never use a production database. The tests read only `SENTINELOPS_TEST_DATABASE_URL` (they do not fall back to `DATABASE_URL`), verify the connected database and PostgreSQL backend, and require the database to be at the current Alembic head. They skip when the dedicated variable is absent.

For example, set the dedicated URL in the current PowerShell session and run the integration tests:

```powershell
$env:SENTINELOPS_TEST_DATABASE_URL = "postgresql+pg8000://<user>:<password>@localhost:5432/sentinelops_test"
python -m pytest tests/test_detection_worker_postgres.py -q
```

Replace the placeholders with credentials for the local test database. URL-encode special characters in credentials. Do not point this variable at production.

SQLite unit tests do not verify PostgreSQL locking or concurrency behavior.

## Project Structure

```text
sentinelops/
├── app/
│   ├── api/                 # Event and incident endpoints
│   ├── core/                # Database, configuration, and detection engine
│   ├── models/              # Event, incident, and detection-job models
│   ├── schemas/             # API request and response schemas
│   ├── services/            # Detection job claim and processing logic
│   └── workers/             # Runnable background worker
├── migrations/
│   └── versions/            # Alembic migration history
├── tests/
│   ├── test_detection_engine.py
│   ├── test_detection_worker.py
│   ├── test_detection_worker_postgres.py
│   ├── test_events_api.py
│   └── test_incidents_api.py
├── .env.example
├── .gitignore
├── alembic.ini
└── requirements.txt
```

## Roadmap

- [x] FastAPI application and event ingestion API
- [x] PostgreSQL persistence, data models, and Alembic migrations
- [x] Event field validation and structured-field normalization
- [x] Incident create, read, and update APIs with Event–Incident associations
- [x] Initial rule-based failed-login detection and source-based correlation
- [x] Background job queue, worker processing, retries, and stale-lease recovery
- [x] Unit tests and PostgreSQL integration-test suite implemented
- [ ] Run PostgreSQL integration tests against the dedicated local test database (6/6 passed)
- [ ] Monitoring, metrics, and operational alerting
- [ ] Automated response workflows
- [ ] Cloud-provider event integrations
- [ ] Further operational resilience and production hardening

## Security

- Store database configuration in environment variables; do not commit `.env`.
- Never expose database credentials or production secrets.
- Use a separate local `sentinelops_test` database for PostgreSQL integration tests; do not point test configuration at production.
- Use least-privilege database access.

## License

No license has been added yet.
