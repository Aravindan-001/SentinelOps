import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import (
    create_engine,
    delete,
    event as sqlalchemy_event,
    or_,
    select,
    text,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.detection_engine import FAILED_LOGIN_THRESHOLD_RULE
from app.models import DetectionJob, Event, Incident
from app.models.incident import event_incidents
from app.services import detection_worker
from app.services.detection_worker import (
    claim_next_detection_job,
    process_detection_job,
)

TEST_DATABASE_NAME = "sentinelops_test"
ALEMBIC_HEAD = "d7f8c1a2b3e4"
INCIDENT_RULE_ID = FAILED_LOGIN_THRESHOLD_RULE.rule_id


@pytest.fixture(scope="module")
def postgres_engine():
    database_url = os.environ.get("SENTINELOPS_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("SENTINELOPS_TEST_DATABASE_URL is not configured.")

    try:
        parsed_url = make_url(database_url)
    except Exception:
        pytest.fail(
            "SENTINELOPS_TEST_DATABASE_URL is not a valid SQLAlchemy URL.",
            pytrace=False,
        )

    if parsed_url.get_backend_name() != "postgresql":
        pytest.fail(
            "SENTINELOPS_TEST_DATABASE_URL must use PostgreSQL.",
            pytrace=False,
        )
    if parsed_url.database != TEST_DATABASE_NAME:
        pytest.fail(
            "SENTINELOPS_TEST_DATABASE_URL must target sentinelops_test.",
            pytrace=False,
        )

    try:
        engine = create_engine(database_url, pool_pre_ping=True)
    except Exception:
        pytest.fail(
            "Could not initialize the dedicated PostgreSQL integration-test connection.",
            pytrace=False,
        )

    try:
        try:
            with engine.connect() as connection:
                connected_dialect = connection.dialect.name
                current_database = connection.execute(
                    text("SELECT current_database()")
                ).scalar_one()
                revision = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one_or_none()
        except Exception:
            pytest.fail(
                "Could not validate the dedicated PostgreSQL integration-test database.",
                pytrace=False,
            )

        if connected_dialect != "postgresql":
            pytest.fail(
                "The integration-test connection did not resolve to PostgreSQL.",
                pytrace=False,
            )
        if current_database != TEST_DATABASE_NAME:
            pytest.fail(
                "The integration-test connection is not using sentinelops_test.",
                pytrace=False,
            )
        if revision != ALEMBIC_HEAD:
            pytest.fail(
                f"sentinelops_test must be at Alembic head {ALEMBIC_HEAD}.",
                pytrace=False,
            )
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def postgres_sessions(postgres_engine):
    return sessionmaker(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )


class PostgresCase:
    def __init__(self, sessions):
        self.sessions = sessions
        self.source = f"it-{uuid4().hex}"
        self.event_ids = []
        self.job_ids = []

    def create_events(self, count, created_at=None):
        timestamp = created_at or datetime.now(timezone.utc)
        with self.sessions() as db, db.begin():
            events = [
                Event(
                    source=self.source,
                    event_type="authentication_event",
                    event_category="authentication",
                    event_action="login",
                    event_outcome="failure",
                    severity="medium",
                    message="PostgreSQL detection worker integration event",
                    created_at=timestamp,
                )
                for _ in range(count)
            ]
            db.add_all(events)
            db.flush()
            ids = [item.id for item in events]
            self.event_ids.extend(ids)
            return ids

    def create_jobs(self, event_ids, **options):
        job_options = dict(options)
        job_options.setdefault("available_at", datetime.now(timezone.utc))
        with self.sessions() as db, db.begin():
            jobs = [
                DetectionJob(event_id=event_id, **job_options)
                for event_id in event_ids
            ]
            db.add_all(jobs)
            db.flush()
            ids = [item.id for item in jobs]
            self.job_ids.extend(ids)
            return ids

    def cleanup(self):
        if not self.event_ids and not self.job_ids:
            return
        with self.sessions() as db, db.begin():
            incident_ids = list(
                db.execute(
                    select(Incident.id).where(
                        Incident.detection_rule_id == INCIDENT_RULE_ID,
                        Incident.deduplication_key == self.source,
                    )
                ).scalars()
            )
            if self.event_ids:
                associated_incident_ids = db.execute(
                    select(event_incidents.c.incident_id)
                    .where(event_incidents.c.event_id.in_(self.event_ids))
                    .distinct()
                ).scalars()
                incident_ids = list(
                    set(incident_ids).union(associated_incident_ids)
                )
            if self.event_ids or incident_ids:
                association_filter = []
                if self.event_ids:
                    association_filter.append(
                        event_incidents.c.event_id.in_(self.event_ids)
                    )
                if incident_ids:
                    association_filter.append(
                        event_incidents.c.incident_id.in_(incident_ids)
                    )
                db.execute(
                    delete(event_incidents).where(or_(*association_filter))
                )
            if incident_ids:
                db.execute(
                    delete(Incident).where(Incident.id.in_(incident_ids))
                )
            if self.job_ids:
                db.execute(
                    delete(DetectionJob).where(DetectionJob.id.in_(self.job_ids))
                )
            if self.event_ids:
                db.execute(delete(Event).where(Event.id.in_(self.event_ids)))


@pytest.fixture
def pg_case(postgres_sessions):
    case = PostgresCase(postgres_sessions)
    yield case
    case.cleanup()


@pytest.fixture
def postgres_api_client(postgres_sessions, monkeypatch):
    dedicated_url = os.environ.get("SENTINELOPS_TEST_DATABASE_URL")
    assert dedicated_url
    monkeypatch.setenv("DATABASE_URL", dedicated_url)

    from app.api.dependencies import get_db
    from app.main import app

    previous_override = app.dependency_overrides.get(get_db)

    def override_get_db():
        db = postgres_sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def _submit_failed_login(client, pg_case):
    response = client.post(
        "/api/v1/events",
        json={
            "source": pg_case.source,
            "event_type": "authentication_event",
            "event_category": "authentication",
            "event_action": "login",
            "event_outcome": "failure",
            "severity": "medium",
            "message": "PostgreSQL end-to-end failed login",
        },
    )
    assert response.status_code == 201
    event_id = response.json()["id"]
    pg_case.event_ids.append(event_id)

    with pg_case.sessions() as db:
        saved_event = db.get(Event, event_id)
        assert saved_event is not None
        jobs = (
            db.query(DetectionJob)
            .filter(DetectionJob.event_id == event_id)
            .all()
        )
        assert len(jobs) == 1
        pg_case.job_ids.append(jobs[0].id)
        assert jobs[0].status == "pending"
        assert jobs[0].attempts == 0

    return event_id


def _process_pending_jobs(sessions, limit):
    with sessions() as db:
        return detection_worker.process_pending_detection_jobs(
            db,
            worker_id="event-to-incident-integration-worker",
            limit=limit,
        )


def test_postgres_event_api_to_worker_creates_one_incident(
    pg_case,
    postgres_api_client,
    postgres_sessions,
):
    event_ids = [
        _submit_failed_login(postgres_api_client, pg_case)
        for _ in range(10)
    ]

    with postgres_sessions() as db:
        pending_jobs = (
            db.query(DetectionJob)
            .filter(DetectionJob.event_id.in_(event_ids))
            .all()
        )
        assert len(pending_jobs) == 10
        assert all(job.status == "pending" for job in pending_jobs)
        persisted_events = (
            db.query(Event)
            .filter(Event.id.in_(event_ids))
            .order_by(Event.created_at.asc(), Event.id.asc())
            .all()
        )
        assert len(persisted_events) == 10
        timestamps = [event.created_at for event in persisted_events]
        assert timestamps[-1] - timestamps[0] <= timedelta(minutes=5)

    assert _process_pending_jobs(postgres_sessions, limit=20) == 10

    with postgres_sessions() as db:
        completed_jobs = (
            db.query(DetectionJob)
            .filter(DetectionJob.event_id.in_(event_ids))
            .all()
        )
        assert len(completed_jobs) == 10
        assert all(job.status == "completed" for job in completed_jobs)

        incidents = (
            db.query(Incident)
            .filter(
                Incident.detection_rule_id == INCIDENT_RULE_ID,
                Incident.deduplication_key == pg_case.source,
                Incident.status.in_(("open", "acknowledged", "in_progress")),
            )
            .all()
        )
        assert len(incidents) == 1
        incident = incidents[0]
        assert incident.severity == "high"
        assert {event.id for event in incident.events} == set(event_ids)
        assert len(incident.events) == 10
        incident_id = incident.id

    associated_events = postgres_api_client.get(
        f"/api/v1/incidents/{incident_id}/events"
    )
    assert associated_events.status_code == 200
    assert {event["id"] for event in associated_events.json()} == set(event_ids)

    assert _process_pending_jobs(postgres_sessions, limit=20) == 0
    with postgres_sessions() as db:
        active_incidents = (
            db.query(Incident)
            .filter(
                Incident.detection_rule_id == INCIDENT_RULE_ID,
                Incident.deduplication_key == pg_case.source,
                Incident.status.in_(("open", "acknowledged", "in_progress")),
            )
            .all()
        )
        assert len(active_incidents) == 1
        assert {event.id for event in active_incidents[0].events} == set(event_ids)


def test_postgres_fewer_than_ten_api_events_create_no_incident(
    pg_case,
    postgres_api_client,
    postgres_sessions,
):
    event_ids = [
        _submit_failed_login(postgres_api_client, pg_case)
        for _ in range(9)
    ]

    assert _process_pending_jobs(postgres_sessions, limit=20) == 9

    with postgres_sessions() as db:
        jobs = (
            db.query(DetectionJob)
            .filter(DetectionJob.event_id.in_(event_ids))
            .all()
        )
        assert len(jobs) == 9
        assert all(job.status == "completed" for job in jobs)
        assert (
            db.query(Incident)
            .filter(
                Incident.detection_rule_id == INCIDENT_RULE_ID,
                Incident.deduplication_key == pg_case.source,
            )
            .count()
            == 0
        )


def test_postgres_legacy_api_event_is_queued_and_processed(
    pg_case,
    postgres_api_client,
    postgres_sessions,
):
    response = postgres_api_client.post(
        "/api/v1/events",
        json={
            "source": pg_case.source,
            "event_type": "legacy_event",
            "severity": "low",
            "message": "Legacy event without structured detection fields",
        },
    )
    assert response.status_code == 201
    event_id = response.json()["id"]
    pg_case.event_ids.append(event_id)

    with postgres_sessions() as db:
        event = db.get(Event, event_id)
        assert event is not None
        assert event.event_category is None
        assert event.event_action is None
        assert event.event_outcome is None
        job = db.query(DetectionJob).filter_by(event_id=event_id).one()
        pg_case.job_ids.append(job.id)
        assert job.status == "pending"

    assert _process_pending_jobs(postgres_sessions, limit=10) == 1
    with postgres_sessions() as db:
        job = db.query(DetectionJob).filter_by(event_id=event_id).one()
        assert job.status == "completed"
        assert (
            db.query(Incident)
            .filter(Incident.deduplication_key == pg_case.source)
            .count()
            == 0
        )


def test_concurrent_workers_never_claim_the_same_job(pg_case):
    event_id = pg_case.create_events(1)[0]
    job_id = pg_case.create_jobs([event_id])[0]
    start = Barrier(2)

    def claim(worker_id):
        with pg_case.sessions() as db:
            start.wait(timeout=10)
            return claim_next_detection_job(db, worker_id=worker_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(claim, "claim-worker-a"),
            executor.submit(claim, "claim-worker-b"),
        ]
        claims = [future.result(timeout=20) for future in futures]

    successful_claims = [item for item in claims if item is not None]
    assert len(successful_claims) == 1
    assert successful_claims[0].id == job_id
    with pg_case.sessions() as db:
        saved_job = db.get(DetectionJob, job_id)
        assert saved_job.status == "processing"
        assert saved_job.attempts == 1
        assert saved_job.locked_by == successful_claims[0].locked_by


def test_concurrent_workers_claim_distinct_pending_jobs(pg_case):
    event_ids = pg_case.create_events(2)
    job_ids = pg_case.create_jobs(event_ids)
    start = Barrier(2)

    def claim(worker_id):
        with pg_case.sessions() as db:
            start.wait(timeout=10)
            return claim_next_detection_job(db, worker_id=worker_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(claim, "distinct-worker-a"),
            executor.submit(claim, "distinct-worker-b"),
        ]
        claims = [future.result(timeout=20) for future in futures]

    assert all(claim is not None for claim in claims)
    assert len({claim.id for claim in claims}) == 2
    assert {claim.id for claim in claims} == set(job_ids)


def test_worker_skips_a_locked_job_and_claims_another_without_blocking(
    pg_case,
):
    event_ids = pg_case.create_events(2)
    job_ids = pg_case.create_jobs(event_ids)
    blocker = pg_case.sessions()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        blocker.execute(
            select(DetectionJob.id)
            .where(DetectionJob.id == job_ids[0])
            .with_for_update()
        ).one()
        future = executor.submit(
            lambda: _claim_in_new_session(pg_case.sessions, "skip-locked-worker")
        )
        claim = future.result(timeout=10)
    except TimeoutError:
        pytest.fail(
            "Claiming the second job blocked behind a locked first job.",
            pytrace=False,
        )
    finally:
        blocker.rollback()
        blocker.close()
        executor.shutdown(wait=True)

    assert claim is not None
    assert claim.id == job_ids[1]


def _claim_in_new_session(sessions, worker_id):
    with sessions() as db:
        return claim_next_detection_job(db, worker_id=worker_id)


def test_concurrent_detection_creates_one_active_incident_and_unique_associations(
    pg_case,
    postgres_engine,
):
    event_ids = pg_case.create_events(
        10,
        created_at=datetime.now(timezone.utc),
    )
    job_ids = pg_case.create_jobs(event_ids)
    claims = []
    with pg_case.sessions() as db:
        for _ in range(2):
            claim = claim_next_detection_job(db)
            assert claim is not None
            claims.append(claim)
    assert {claim.id for claim in claims} == set(job_ids[:2])

    insert_barrier = Barrier(2)

    def synchronize_incident_inserts(
        _connection,
        _cursor,
        statement,
        _parameters,
        _context,
        _executemany,
    ):
        if statement.lstrip().lower().startswith("insert into incidents"):
            insert_barrier.wait(timeout=15)

    sqlalchemy_event.listen(
        postgres_engine,
        "before_cursor_execute",
        synchronize_incident_inserts,
    )
    try:
        def process(claim):
            with pg_case.sessions() as db:
                return process_detection_job(claim, db)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(process, claim) for claim in claims]
            results = [future.result(timeout=30) for future in futures]
    finally:
        sqlalchemy_event.remove(
            postgres_engine,
            "before_cursor_execute",
            synchronize_incident_inserts,
        )

    assert results == [True, True]
    with pg_case.sessions() as db:
        active_incidents = (
            db.query(Incident)
            .filter(
                Incident.detection_rule_id == INCIDENT_RULE_ID,
                Incident.deduplication_key == pg_case.source,
                Incident.status.in_(("open", "acknowledged", "in_progress")),
            )
            .all()
        )
        assert len(active_incidents) == 1
        association_rows = db.execute(
            select(event_incidents.c.event_id).where(
                event_incidents.c.incident_id == active_incidents[0].id
            )
        ).scalars().all()
        assert len(association_rows) == 10
        assert set(association_rows) == set(event_ids)


def test_postgres_stale_lease_recovery_reclaims_job(pg_case, monkeypatch):
    monkeypatch.setattr(
        detection_worker,
        "DETECTION_JOB_LEASE_TIMEOUT_SECONDS",
        30,
    )
    event_id = pg_case.create_events(1)[0]
    job_id = pg_case.create_jobs(
        [event_id],
        status="processing",
        attempts=1,
        max_attempts=3,
        locked_at=datetime.now(timezone.utc) - timedelta(seconds=31),
        locked_by="expired-integration-worker",
    )[0]

    with pg_case.sessions() as db:
        claim = claim_next_detection_job(db, worker_id="recovery-integration-worker")
    assert claim is not None
    assert claim.id == job_id
    assert claim.attempts == 2
    assert claim.locked_by != "expired-integration-worker"

    with pg_case.sessions() as db:
        saved_job = db.get(DetectionJob, job_id)
        assert saved_job.status == "processing"
        assert saved_job.attempts == 2
        assert saved_job.locked_by == claim.locked_by


def test_postgres_maximum_attempt_failure_clears_lease(pg_case, monkeypatch):
    event_id = pg_case.create_events(1)[0]
    job_id = pg_case.create_jobs([event_id], max_attempts=1)[0]
    with pg_case.sessions() as db:
        claim = claim_next_detection_job(db, worker_id="max-attempt-integration-worker")
    assert claim is not None

    def fail_detection(_event, _db):
        raise RuntimeError("integration failure")

    monkeypatch.setattr(detection_worker, "evaluate_event", fail_detection)
    with pg_case.sessions() as db:
        assert process_detection_job(claim, db) is False

    with pg_case.sessions() as db:
        saved_job = db.get(DetectionJob, job_id)
        assert saved_job.status == "failed"
        assert saved_job.attempts == 1
        assert saved_job.locked_at is None
        assert saved_job.locked_by is None
        assert saved_job.last_error == "RuntimeError: integration failure"
