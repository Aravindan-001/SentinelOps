# SentinelOps

**Backend-first Cloud Incident Detection and Response Engine**

SentinelOps is a backend-focused project built to collect application and infrastructure events, organize them into incidents, and evolve toward automated cloud incident detection and response.

> **Project Status:** Early Development

Event ingestion, PostgreSQL persistence, database health checks, and initial data models are implemented. Incident management APIs, detection rules, and automated response workflows are planned.

## Current Features

- Event ingestion through REST API.
- PostgreSQL persistence using SQLAlchemy.
- Database connectivity health check.
- Event and Incident data models.
- Many-to-many Event–Incident relationship.
- Database schema migrations using Alembic.
- Automated API tests using Pytest.

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| API Framework | FastAPI |
| Server | Uvicorn |
| Database | Supabase PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| PostgreSQL Driver | pg8000 |
| Configuration | python-dotenv |
| Testing | Pytest, HTTPX |

## Architecture

```text
Event Producers
      |
      v
 FastAPI Application
      |
      v
 Event Ingestion API
      |
      v
 SQLAlchemy ORM
      |
      v
 Supabase PostgreSQL
      |
      +---- Events
      |
      +---- Incidents
      |
      +---- Event-Incident Association
```

## Getting Started

### Prerequisites

- Python 3.12
- Git
- Supabase PostgreSQL project

### 1. Clone the repository

```bash
git clone https://github.com/Aravindan-001/SentinelOps.git
cd SentinelOps
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Configure your Supabase Session Pooler connection string in `.env`:

```env
DATABASE_URL=postgresql+pg8000://postgres.<PROJECT-REF>:<PASSWORD>@<POOLER-HOST>:5432/postgres
```

Replace the placeholders with your actual database credentials.

**Never commit `.env` or expose database credentials.**

### 5. Apply database migrations

```bash
alembic upgrade head
```

### 6. Start the application

```bash
uvicorn app.main:app --reload
```

Application URLs:

- Health Check: http://127.0.0.1:8000/health
- API Documentation: http://127.0.0.1:8000/docs

## API Endpoints

### Health Check

`GET /health`

Checks whether the application can connect to PostgreSQL.

Successful response:

```json
{
  "status": "healthy",
  "service": "sentinelops",
  "database": "connected"
}
```

Returns HTTP 503 when the database is unavailable.

### Create Event

`POST /api/v1/events`

Example request:

```json
{
  "source": "auth-service",
  "event_type": "failed_login",
  "severity": "high",
  "message": "Multiple failed login attempts detected"
}
```

Returns HTTP 201 with the persisted event, generated ID, and timestamp.

## Running Tests

```bash
python -m pytest -q
```

## Project Structure

```text
sentinelops/
├── app/
│   ├── api/
│   ├── core/
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── workers/
├── migrations/
│   └── versions/
├── tests/
├── .env.example
├── .gitignore
├── alembic.ini
└── requirements.txt
```

## Roadmap

- [x] FastAPI application setup
- [x] Event ingestion API
- [x] PostgreSQL integration
- [x] Database health check
- [x] Event and Incident models
- [x] Event–Incident relationship
- [x] Initial database migrations
- [ ] Incident management API
- [ ] Event validation and normalization
- [ ] Rule-based event detection
- [ ] Event correlation and incident generation
- [ ] Background event processing
- [ ] Incident lifecycle management
- [ ] Automated response workflows
- [ ] Cloud provider integrations

## Security

- Environment-based configuration.
- Database credentials excluded from version control.
- Avoid committing production secrets.
- Use least-privilege database access.

## License

No license has been added yet.
