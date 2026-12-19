import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+pg8000://test:test@localhost/sentinelops_test",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.main import app
from app.models import Base, Event, Incident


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


def test_dashboard_summary_counts_and_recent_event_activity(client):
    test_client, session_local = client
    now = datetime.now(timezone.utc)
    event_timestamps = [
        now - timedelta(minutes=2),
        now - timedelta(minutes=1),
        now - timedelta(days=1, minutes=1),
        now - timedelta(days=8),
        now + timedelta(minutes=1),
    ]
    incident_values = [
        ("high", "open"),
        ("high", "acknowledged"),
        ("medium", "in_progress"),
        ("low", "resolved"),
    ]

    with session_local() as db:
        db.add_all(
            [
                Event(
                    source=f"source-{index}",
                    event_type="test_event",
                    severity="medium",
                    message=f"Dashboard event {index}",
                    created_at=timestamp,
                )
                for index, timestamp in enumerate(event_timestamps)
            ]
        )
        db.add_all(
            [
                Incident(
                    title=f"Incident {index}",
                    description="Dashboard summary test",
                    severity=severity,
                    status=incident_status,
                    source="dashboard-test",
                    rule_name="dashboard_test_rule",
                )
                for index, (severity, incident_status) in enumerate(incident_values)
            ]
        )
        db.commit()

    response = test_client.get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["total_events"] == 5
    assert body["total_incidents"] == 4
    assert body["active_incidents"] == 3
    assert body["incidents_by_severity"] == {
        "high": 2,
        "medium": 1,
        "low": 1,
    }
    assert body["incidents_by_status"] == {
        "open": 1,
        "acknowledged": 1,
        "in_progress": 1,
        "resolved": 1,
    }

    activity = body["recent_event_activity"]
    assert len(activity) == 7
    assert [point["date"] for point in activity] == sorted(
        point["date"] for point in activity
    )
    activity_by_date = {point["date"]: point["count"] for point in activity}
    today = now.date()
    yesterday = today - timedelta(days=1)
    assert activity_by_date[today.isoformat()] == 2
    assert activity_by_date[yesterday.isoformat()] == 1
    assert sum(activity_by_date.values()) == 3


def test_dashboard_summary_returns_zero_counts_for_empty_database(client):
    test_client, _ = client

    response = test_client.get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["total_events"] == 0
    assert body["total_incidents"] == 0
    assert body["active_incidents"] == 0
    assert body["incidents_by_severity"] == {}
    assert body["incidents_by_status"] == {}
    assert len(body["recent_event_activity"]) == 7
    assert all(point["count"] == 0 for point in body["recent_event_activity"])
