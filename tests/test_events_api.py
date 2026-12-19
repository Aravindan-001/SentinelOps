import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+pg8000://test:test@localhost/sentinelops_test",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.core import detection_engine
from app.main import app
from app.models import Base, DetectionJob, Event


@pytest.fixture
def client():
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

    def override_get_db():
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, session_local
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        Base.metadata.drop_all(engine)
        engine.dispose()


def event_payload(**overrides):
    payload = {
        "source": "aws-cloudtrail",
        "event_type": "ConsoleLogin",
        "severity": "high",
        "message": "Unexpected console login",
    }
    payload.update(overrides)
    return payload


def test_create_event_and_pending_job_atomically(client):
    test_client, session_local = client

    response = test_client.post("/api/v1/events", json=event_payload())

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "source",
        "event_type",
        "event_category",
        "event_action",
        "event_outcome",
        "severity",
        "message",
        "id",
        "created_at",
    }
    with session_local() as db:
        saved_event = db.query(Event).one()
        job = db.query(DetectionJob).one()
        assert body["id"] == saved_event.id
        assert job.event_id == saved_event.id
        assert job.status == "pending"
        assert job.attempts == 0


def test_event_api_does_not_run_detection(client, monkeypatch):
    test_client, _ = client

    def unexpected_detection(*_args, **_kwargs):
        raise AssertionError("Detection must run in a worker.")

    monkeypatch.setattr(detection_engine, "evaluate_event", unexpected_detection)

    response = test_client.post("/api/v1/events", json=event_payload())

    assert response.status_code == 201


def test_event_creation_rolls_back_when_job_creation_fails(client):
    test_client, session_local = client

    def fail_job_flush(session, _flush_context, _instances):
        if any(isinstance(item, DetectionJob) for item in session.new):
            raise SQLAlchemyError("job table unavailable")

    sqlalchemy_event.listen(session_local.class_, "before_flush", fail_job_flush)
    try:
        response = test_client.post("/api/v1/events", json=event_payload())
    finally:
        sqlalchemy_event.remove(
            session_local.class_,
            "before_flush",
            fail_job_flush,
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to save event."
    with session_local() as db:
        assert db.query(Event).count() == 0
        assert db.query(DetectionJob).count() == 0


def test_legacy_event_without_detection_fields_is_accepted(client):
    test_client, session_local = client

    response = test_client.post(
        "/api/v1/events",
        json=event_payload(source="legacy-source"),
    )

    assert response.status_code == 201
    assert response.json()["event_category"] is None
    with session_local() as db:
        assert db.query(DetectionJob).one().status == "pending"


def test_health_checks_database(client, monkeypatch):
    test_client, _ = client
    monkeypatch.setattr("app.main.check_database_connection", lambda: 1)

    response = test_client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_health_hides_database_error(client, monkeypatch):
    test_client, _ = client

    def fail_database_check():
        raise SQLAlchemyError("database credentials must not be exposed")

    monkeypatch.setattr("app.main.check_database_connection", fail_database_check)

    response = test_client.get("/health")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "status": "unhealthy",
        "database": "unavailable",
    }
    assert "credentials" not in response.text


def test_list_events_paginates_newest_first_with_deterministic_ties(client):
    test_client, session_local = client
    timestamp = datetime.now(timezone.utc) - timedelta(minutes=5)
    tied_events = [
        Event(
            source=f"source-{index}",
            event_type="login",
            severity="medium",
            message=f"Tied event {index}",
            created_at=timestamp,
        )
        for index in range(2)
    ]
    newest_event = Event(
        source="newest-source",
        event_type="login",
        severity="high",
        message="Newest event",
        created_at=timestamp + timedelta(minutes=1),
    )
    with session_local() as db:
        db.add_all([*tied_events, newest_event])
        db.commit()
        tied_ids = [event.id for event in tied_events]
        newest_id = newest_event.id

    response = test_client.get("/api/v1/events?skip=1&limit=2")

    assert response.status_code == 200
    body = response.json()
    assert [event["id"] for event in body] == [
        max(tied_ids),
        min(tied_ids),
    ]
    assert set(body[0]) == {
        "id",
        "source",
        "event_type",
        "event_category",
        "event_action",
        "event_outcome",
        "severity",
        "message",
        "created_at",
    }
    assert newest_id not in {event["id"] for event in body}


def test_list_events_rejects_invalid_pagination(client):
    test_client, _ = client

    assert test_client.get("/api/v1/events?skip=-1").status_code == 422
    assert test_client.get("/api/v1/events?limit=0").status_code == 422
    assert test_client.get("/api/v1/events?limit=101").status_code == 422


def test_list_events_applies_optional_filters(client):
    test_client, session_local = client
    timestamp = datetime.now(timezone.utc)
    event_values = [
        ("service-a", "login", "high", "failure"),
        ("service-a", "logout", "low", "success"),
        ("service-b", "login", "high", "success"),
        ("service-b", "logout", "medium", "failure"),
    ]
    with session_local() as db:
        events = [
            Event(
                source=source,
                event_type=event_type,
                event_category="authentication",
                event_action=event_type,
                event_outcome=outcome,
                severity=severity,
                message=f"{source} {event_type}",
                created_at=timestamp,
            )
            for source, event_type, severity, outcome in event_values
        ]
        db.add_all(events)
        db.commit()
        event_ids = [event.id for event in events]

    filters = [
        ("severity", "high", {event_ids[0], event_ids[2]}),
        ("source", "service-a", {event_ids[0], event_ids[1]}),
        ("event_type", "logout", {event_ids[1], event_ids[3]}),
        ("event_outcome", "failure", {event_ids[0], event_ids[3]}),
    ]
    for name, value, expected_ids in filters:
        response = test_client.get("/api/v1/events", params={name: value})
        assert response.status_code == 200
        assert {event["id"] for event in response.json()} == expected_ids

    combined = test_client.get(
        "/api/v1/events",
        params={
            "severity": "high",
            "source": "service-a",
            "event_type": "login",
            "event_outcome": "failure",
        },
    )
    assert combined.status_code == 200
    assert [event["id"] for event in combined.json()] == [event_ids[0]]
