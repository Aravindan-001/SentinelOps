import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+pg8000://test:test@localhost/sentinelops_test",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.core import detection_engine
from app.core.detection_engine import DetectionRule
from app.main import app
from app.models import Base, Event


@pytest.fixture
def detection_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, test_session_local
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        Base.metadata.drop_all(engine)
        engine.dispose()


def post_failed_login(client, source="identity-provider", **overrides):
    event = {
        "source": source,
        "event_type": "authentication_event",
        "event_category": "authentication",
        "event_action": "login",
        "event_outcome": "failure",
        "severity": "medium",
        "message": "Login attempt failed",
    }
    event.update(overrides)
    return client.post("/api/v1/events", json=event)


def list_incidents(client):
    response = client.get("/api/v1/incidents")
    assert response.status_code == 200
    return response.json()


def test_one_failed_login_does_not_create_incident(detection_client):
    client, _ = detection_client

    response = post_failed_login(client)

    assert response.status_code == 201
    assert list_incidents(client) == []


def test_nine_failed_logins_do_not_create_incident(detection_client):
    client, _ = detection_client

    responses = [post_failed_login(client) for _ in range(9)]

    assert all(response.status_code == 201 for response in responses)
    assert list_incidents(client) == []


def test_ten_failed_logins_create_high_severity_incident_with_all_events(
    detection_client,
):
    client, _ = detection_client
    event_ids = [post_failed_login(client).json()["id"] for _ in range(10)]

    incidents = list_incidents(client)
    assert len(incidents) == 1
    incident = incidents[0]
    assert incident["severity"] == "high"
    assert incident["detection_rule_id"] == "failed_login_threshold"

    events_response = client.get(f"/api/v1/incidents/{incident['id']}/events")
    assert events_response.status_code == 200
    assert {event["id"] for event in events_response.json()} == set(event_ids)


def test_failed_logins_from_different_sources_do_not_combine(detection_client):
    client, _ = detection_client

    for _ in range(5):
        post_failed_login(client, source="identity-provider-a")
        post_failed_login(client, source="identity-provider-b")

    assert list_incidents(client) == []


def test_each_source_gets_its_own_incident(detection_client):
    client, session_local = detection_client
    for source in ("identity-provider-a", "identity-provider-b"):
        for _ in range(10):
            post_failed_login(client, source=source)

    incidents = list_incidents(client)
    assert len(incidents) == 2
    with session_local() as db:
        stored_incidents = db.query(detection_engine.Incident).all()
        assert {incident.deduplication_key for incident in stored_incidents} == {
            "identity-provider-a",
            "identity-provider-b",
        }
        for incident in stored_incidents:
            assert {event.source for event in incident.events} == {
                incident.deduplication_key
            }


def test_same_source_events_are_correlated(detection_client):
    client, _ = detection_client
    source = "identity-provider-a"
    for _ in range(10):
        post_failed_login(client, source=source)

    incident = list_incidents(client)[0]
    response = client.get(f"/api/v1/incidents/{incident['id']}/events")

    assert response.status_code == 200
    assert len(response.json()) == 10
    assert {event["source"] for event in response.json()} == {source}


def test_additional_failed_logins_extend_one_active_incident(detection_client):
    client, _ = detection_client
    for _ in range(10):
        assert post_failed_login(client).status_code == 201

    for _ in range(3):
        assert post_failed_login(client).status_code == 201

    incidents = list_incidents(client)
    assert len(incidents) == 1
    events_response = client.get(f"/api/v1/incidents/{incidents[0]['id']}/events")
    assert len(events_response.json()) == 13


def test_active_incident_only_receives_events_from_its_source(detection_client):
    client, _ = detection_client
    source_a = "identity-provider-a"
    source_b = "identity-provider-b"
    for _ in range(10):
        post_failed_login(client, source=source_a)

    post_failed_login(client, source=source_b)
    post_failed_login(client, source=source_a)

    incidents = list_incidents(client)
    assert len(incidents) == 1
    events_response = client.get(f"/api/v1/incidents/{incidents[0]['id']}/events")
    assert len(events_response.json()) == 11
    assert {event["source"] for event in events_response.json()} == {source_a}


def test_events_outside_time_window_do_not_count(detection_client):
    client, session_local = detection_client
    old_timestamp = datetime.now(timezone.utc) - timedelta(seconds=301)
    with session_local() as db:
        db.add_all(
            [
                Event(
                    source="identity-provider",
                    event_type="authentication_event",
                    event_category="authentication",
                    event_action="login",
                    event_outcome="failure",
                    severity="medium",
                    message="Old failed login",
                    created_at=old_timestamp,
                )
                for _ in range(9)
            ]
        )
        db.commit()

    response = post_failed_login(client)

    assert response.status_code == 201
    assert list_incidents(client) == []


def test_disabled_rule_is_not_evaluated(detection_client, monkeypatch):
    client, _ = detection_client
    disabled_rule = DetectionRule(
        rule_id="failed_login_threshold",
        name="Failed Login Threshold Rule",
        description="Disabled for this test.",
        event_category="authentication",
        event_action="login",
        event_outcome="failure",
        threshold=10,
        time_window_seconds=300,
        severity="high",
        enabled=False,
    )
    monkeypatch.setattr(detection_engine, "DETECTION_RULES", (disabled_rule,))

    for _ in range(10):
        post_failed_login(client)

    assert list_incidents(client) == []


def test_detection_rules_create_independent_incidents(detection_client, monkeypatch):
    client, _ = detection_client
    primary_rule = detection_engine.FAILED_LOGIN_THRESHOLD_RULE
    secondary_rule = DetectionRule(
        rule_id="two_failed_logins",
        name="Two Failed Logins",
        description="Two failed logins were detected.",
        event_category="authentication",
        event_action="login",
        event_outcome="failure",
        threshold=2,
        time_window_seconds=300,
        severity="medium",
    )
    monkeypatch.setattr(
        detection_engine,
        "DETECTION_RULES",
        (primary_rule, secondary_rule),
    )

    for _ in range(10):
        post_failed_login(client)

    incidents = list_incidents(client)
    assert {incident["detection_rule_id"] for incident in incidents} == {
        "failed_login_threshold",
        "two_failed_logins",
    }
    assert len(incidents) == 2


def test_resolved_incident_does_not_block_future_detection(
    detection_client,
):
    client, session_local = detection_client
    first_window_event_ids = [
        post_failed_login(client).json()["id"] for _ in range(10)
    ]

    first_incidents = list_incidents(client)
    assert len(first_incidents) == 1
    first_incident = first_incidents[0]
    update_response = client.patch(
        f"/api/v1/incidents/{first_incident['id']}",
        json={"status": "resolved"},
    )
    assert update_response.status_code == 200

    second_window_start = datetime.now(timezone.utc)
    with session_local() as db:
        db.query(Event).filter(Event.id.in_(first_window_event_ids)).update(
            {Event.created_at: second_window_start - timedelta(minutes=10)},
            synchronize_session=False,
        )
        db.commit()

    second_window_event_ids = [
        post_failed_login(client).json()["id"] for _ in range(10)
    ]

    incidents = list_incidents(client)
    assert len(incidents) == 2
    assert {incident["status"] for incident in incidents} == {"open", "resolved"}
    second_incident = next(
        incident for incident in incidents if incident["status"] == "open"
    )
    assert second_incident["id"] != first_incident["id"]

    response = client.get(f"/api/v1/incidents/{second_incident['id']}/events")
    assert response.status_code == 200
    assert {event["id"] for event in response.json()} == set(second_window_event_ids)
    assert not set(first_window_event_ids) & {
        event["id"] for event in response.json()
    }

    with session_local() as db:
        second_window_events = (
            db.query(Event).filter(Event.id.in_(second_window_event_ids)).all()
        )
        assert all(
            event.created_at.replace(tzinfo=timezone.utc) >= second_window_start
            for event in second_window_events
        )


def test_invalid_structured_event_does_not_trigger_detection(detection_client):
    client, session_local = detection_client

    response = post_failed_login(client, event_outcome=None)

    assert response.status_code == 422
    assert list_incidents(client) == []
    with session_local() as db:
        assert db.query(Event).count() == 0


@pytest.mark.parametrize("field_name", ["event_category", "event_action"])
def test_whitespace_only_structured_fields_are_rejected(detection_client, field_name):
    client, _ = detection_client

    response = post_failed_login(client, **{field_name: "   "})

    assert response.status_code == 422


def test_legacy_event_without_detection_fields_is_still_accepted(detection_client):
    client, _ = detection_client

    response = client.post(
        "/api/v1/events",
        json={
            "source": "legacy-source",
            "event_type": "legacy_event",
            "severity": "low",
            "message": "Legacy event without structured detection fields",
        },
    )

    assert response.status_code == 201
    assert response.json()["event_category"] is None
    assert list_incidents(client) == []


def test_database_failure_rolls_back_event_and_hides_details(
    detection_client,
    monkeypatch,
):
    client, session_local = detection_client

    def fail_evaluation(_event, _db):
        raise SQLAlchemyError("database credentials must not be exposed")

    monkeypatch.setattr("app.api.events.evaluate_event", fail_evaluation)

    response = post_failed_login(client)

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to save event."
    assert "credentials" not in response.text
    with session_local() as db:
        assert db.query(Event).count() == 0
        assert db.query(detection_engine.Incident).count() == 0
