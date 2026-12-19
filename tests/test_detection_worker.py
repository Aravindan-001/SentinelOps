import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+pg8000://test:test@localhost/sentinelops_test",
)

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import detection_engine
from app.models import Base, DetectionJob, Event, Incident
from app.services import detection_worker
from app.services.detection_worker import (
    claim_next_detection_job,
    process_detection_job,
    process_pending_detection_jobs,
)


@pytest.fixture
def worker_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    with session_local() as db:
        yield db
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_event(db, source="identity-provider", created_at=None):
    event = Event(
        source=source,
        event_type="authentication_event",
        event_category="authentication",
        event_action="login",
        event_outcome="failure",
        severity="medium",
        message="Login attempt failed",
        created_at=created_at or datetime.now(timezone.utc),
    )
    db.add(event)
    db.flush()
    return event


def add_job(db, event, **options):
    job = DetectionJob(event_id=event.id, **options)
    db.add(job)
    db.commit()
    return job


def test_worker_claims_and_processes_a_job(worker_session):
    event = add_event(worker_session)
    job = add_job(worker_session, event)

    claim = claim_next_detection_job(worker_session, worker_id="worker-a")

    assert claim is not None
    assert claim.id == job.id
    assert claim.attempts == 1
    assert claim.locked_by.startswith("worker-a:")
    with worker_session.bind.connect() as connection:
        saved = connection.execute(
            DetectionJob.__table__.select().where(DetectionJob.id == job.id)
        ).one()
    assert saved.status == "processing"
    assert saved.attempts == 1

    assert process_detection_job(claim, worker_session) is True
    worker_session.expire_all()
    completed = worker_session.get(DetectionJob, job.id)
    assert completed.status == "completed"
    assert completed.locked_at is None
    assert completed.locked_by is None


def test_ten_matching_failed_logins_create_high_severity_incident(worker_session):
    for _ in range(10):
        event = add_event(worker_session)
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()

    assert process_pending_detection_jobs(worker_session, limit=10) == 10
    incident = worker_session.query(Incident).one()
    assert incident.severity == "high"
    assert len(incident.events) == 10


def test_below_threshold_does_not_create_incident(worker_session):
    for _ in range(9):
        event = add_event(worker_session)
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()

    assert process_pending_detection_jobs(worker_session, limit=10) == 9
    assert worker_session.query(Incident).count() == 0


def test_events_outside_correlation_window_do_not_count(worker_session):
    timestamp = datetime.now(timezone.utc)
    for _ in range(9):
        event = add_event(
            worker_session,
            created_at=timestamp - timedelta(seconds=301),
        )
        worker_session.add(DetectionJob(event_id=event.id))
    event = add_event(worker_session, created_at=timestamp)
    worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()

    assert process_pending_detection_jobs(worker_session, limit=10) == 10
    assert worker_session.query(Incident).count() == 0


def test_delayed_worker_uses_event_timestamp_for_correlation(worker_session):
    reference = datetime.now(timezone.utc) - timedelta(minutes=20)
    for index in range(10):
        event = add_event(
            worker_session,
            created_at=reference + timedelta(seconds=index * 10),
        )
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()

    assert process_pending_detection_jobs(worker_session, limit=10) == 10
    incident = worker_session.query(Incident).one()
    assert incident.severity == "high"
    assert len(incident.events) == 10


def test_out_of_order_jobs_use_each_triggers_own_window(worker_session):
    start = datetime.now(timezone.utc) - timedelta(minutes=10)
    events = []
    jobs = []
    for index in range(10):
        event = add_event(
            worker_session,
            created_at=start + timedelta(seconds=index * 10),
        )
        job = DetectionJob(event_id=event.id)
        worker_session.add(job)
        events.append(event)
        jobs.append(job)
    worker_session.commit()

    jobs[-1].available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    for job in jobs[:-1]:
        job.available_at = datetime.now(timezone.utc) + timedelta(hours=1)
    worker_session.commit()

    latest_claim = claim_next_detection_job(worker_session)
    assert latest_claim is not None
    assert latest_claim.id == jobs[-1].id
    assert process_detection_job(latest_claim, worker_session) is True
    assert worker_session.query(Incident).count() == 1

    for job in jobs[:-1]:
        job.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    worker_session.commit()
    assert process_pending_detection_jobs(worker_session, limit=9) == 9

    incident = worker_session.query(Incident).one()
    assert {event.id for event in incident.events} == {event.id for event in events}
    assert len(incident.events) == 10


def test_active_incident_receives_new_events_without_duplicate_associations(
    worker_session,
):
    for _ in range(10):
        event = add_event(worker_session)
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()
    assert process_pending_detection_jobs(worker_session, limit=10) == 10

    for _ in range(2):
        event = add_event(worker_session)
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()
    assert process_pending_detection_jobs(worker_session, limit=2) == 2

    incident = worker_session.query(Incident).one()
    assert len(incident.events) == 12
    associations = worker_session.execute(
        Incident.events.property.secondary.select()
    ).all()
    assert len(associations) == 12


def test_retry_is_scheduled_with_exponential_backoff(worker_session, monkeypatch):
    fixed_now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(detection_worker, "utc_now", lambda: fixed_now)
    monkeypatch.setattr(detection_worker, "DETECTION_JOB_RETRY_BASE_SECONDS", 7)
    monkeypatch.setattr(detection_worker, "DETECTION_JOB_RETRY_MAX_SECONDS", 60)
    event = add_event(worker_session)
    job = add_job(
        worker_session,
        event,
        max_attempts=4,
        available_at=fixed_now,
    )
    claim = claim_next_detection_job(worker_session)
    assert claim is not None

    def fail(_event, _db):
        raise RuntimeError("detector unavailable")

    monkeypatch.setattr(detection_worker, "evaluate_event", fail)

    assert process_detection_job(claim, worker_session) is False
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.status == "pending"
    assert saved.attempts == 1
    assert saved.available_at.replace(tzinfo=timezone.utc) == fixed_now + timedelta(
        seconds=7
    )
    assert saved.last_error == "RuntimeError: detector unavailable"
    assert saved.locked_at is None
    assert saved.locked_by is None

    saved.available_at = fixed_now
    worker_session.commit()
    second_claim = claim_next_detection_job(worker_session)
    assert second_claim is not None
    assert second_claim.attempts == 2
    assert process_detection_job(second_claim, worker_session) is False
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.available_at.replace(tzinfo=timezone.utc) == fixed_now + timedelta(
        seconds=14
    )


def test_worker_rejects_and_preserves_a_caller_owned_transaction(worker_session):
    worker_session.execute(text("SELECT 1"))
    assert worker_session.in_transaction()

    with pytest.raises(RuntimeError, match="without an active transaction"):
        claim_next_detection_job(worker_session)

    assert worker_session.in_transaction()
    worker_session.rollback()


def test_error_details_are_bounded(worker_session, monkeypatch):
    event = add_event(worker_session)
    job = add_job(worker_session, event, max_attempts=2)
    claim = claim_next_detection_job(worker_session)
    assert claim is not None
    monkeypatch.setattr(
        detection_worker,
        "evaluate_event",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("x" * 3000)),
    )

    assert process_detection_job(claim, worker_session) is False
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert len(saved.last_error) == detection_worker.MAX_ERROR_LENGTH


def test_maximum_attempts_marks_job_failed(worker_session, monkeypatch):
    event = add_event(worker_session)
    job = add_job(worker_session, event, max_attempts=1)
    claim = claim_next_detection_job(worker_session)
    assert claim is not None
    monkeypatch.setattr(
        detection_worker,
        "evaluate_event",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("failure")),
    )

    assert process_detection_job(claim, worker_session) is False
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.status == "failed"
    assert saved.attempts == 1
    assert saved.locked_at is None
    assert saved.locked_by is None
    assert saved.last_error == "RuntimeError: failure"


def test_stale_processing_job_is_reclaimed(worker_session, monkeypatch):
    monkeypatch.setattr(detection_worker, "DETECTION_JOB_LEASE_TIMEOUT_SECONDS", 30)
    now = datetime.now(timezone.utc)
    event = add_event(worker_session)
    job = add_job(
        worker_session,
        event,
        status="processing",
        attempts=1,
        locked_at=now - timedelta(seconds=31),
        locked_by="dead-worker",
    )

    claim = claim_next_detection_job(worker_session, worker_id="new-worker")

    assert claim is not None
    assert claim.id == job.id
    assert claim.attempts == 2
    assert claim.locked_by.startswith("new-worker:")


def test_active_processing_lease_is_not_reclaimed(worker_session, monkeypatch):
    monkeypatch.setattr(detection_worker, "DETECTION_JOB_LEASE_TIMEOUT_SECONDS", 60)
    event = add_event(worker_session)
    job = add_job(
        worker_session,
        event,
        status="processing",
        attempts=1,
        locked_at=datetime.now(timezone.utc),
        locked_by="active-worker",
    )

    assert claim_next_detection_job(worker_session, worker_id="other-worker") is None
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.status == "processing"
    assert saved.locked_by == "active-worker"


def test_stale_job_at_attempt_limit_is_permanently_failed(worker_session, monkeypatch):
    monkeypatch.setattr(detection_worker, "DETECTION_JOB_LEASE_TIMEOUT_SECONDS", 30)
    event = add_event(worker_session)
    job = add_job(
        worker_session,
        event,
        status="processing",
        attempts=2,
        max_attempts=2,
        locked_at=datetime.now(timezone.utc) - timedelta(seconds=31),
        locked_by="dead-worker",
    )

    assert claim_next_detection_job(worker_session) is None
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.status == "failed"
    assert saved.locked_at is None
    assert saved.locked_by is None
    assert "maximum attempts" in saved.last_error


def test_missing_event_failure_is_recorded_and_retried(worker_session):
    worker_session.add(DetectionJob(event_id=999, max_attempts=2))
    worker_session.commit()
    claim = claim_next_detection_job(worker_session)
    assert claim is not None

    assert process_detection_job(claim, worker_session) is False
    worker_session.expire_all()
    saved = worker_session.get(DetectionJob, claim.id)
    assert saved.status == "pending"
    assert "event was not found" in saved.last_error
    assert saved.locked_at is None
    assert saved.locked_by is None


def test_detection_changes_roll_back_before_retry_state_is_saved(
    worker_session,
    monkeypatch,
):
    event = add_event(worker_session)
    job = add_job(worker_session, event, max_attempts=2)
    claim = claim_next_detection_job(worker_session)
    assert claim is not None

    def partially_create_then_fail(trigger, db):
        db.add(
            Incident(
                title="Partial detection",
                description="Must roll back",
                severity="high",
                status="open",
                source="detection_engine",
                rule_name="failed_login",
                detection_rule_id="failed_login_threshold",
                deduplication_key=trigger.source,
                events=[trigger],
            )
        )
        db.flush()
        raise RuntimeError("detection failed after changes")

    monkeypatch.setattr(detection_worker, "evaluate_event", partially_create_then_fail)

    assert process_detection_job(claim, worker_session) is False
    worker_session.expire_all()
    assert worker_session.query(Incident).count() == 0
    saved = worker_session.get(DetectionJob, job.id)
    assert saved.status == "pending"
    assert saved.last_error == "RuntimeError: detection failed after changes"
    assert saved.locked_at is None
    assert saved.locked_by is None


def test_repeated_claim_for_completed_job_does_not_duplicate_incident(
    worker_session,
):
    events = [add_event(worker_session) for _ in range(10)]
    for event in events:
        worker_session.add(DetectionJob(event_id=event.id))
    worker_session.commit()
    process_pending_detection_jobs(worker_session, limit=10)
    assert claim_next_detection_job(worker_session) is None

    with worker_session.begin():
        trigger = worker_session.get(Event, events[-1].id)
        detection_engine.evaluate_event(trigger, worker_session)
        detection_engine.evaluate_event(trigger, worker_session)
    worker_session.expire_all()
    incident = worker_session.query(Incident).one()
    associated_ids = {event.id for event in incident.events}
    assert {event.id for event in incident.events} == associated_ids
    assert len(associated_ids) == 10
