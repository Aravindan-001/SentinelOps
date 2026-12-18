import os
from datetime import datetime, timezone

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+pg8000://test:test@localhost/sentinelops_test",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.events import get_db
from app.main import app


class FakeSession:
    def __init__(self):
        self.event = None
        self.closed = False
        self.commit_error = None
        self.rolled_back = False

    def add(self, event):
        self.event = event

    def flush(self):
        pass

    def commit(self):
        if self.commit_error:
            raise self.commit_error

    def refresh(self, event):
        event.id = 1
        event.created_at = datetime.now(timezone.utc)

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


@pytest.fixture
def client(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr("app.api.events.evaluate_event", lambda _event, _db: [])

    def override_get_db():
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, session
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_create_event(client):
    test_client, session = client
    response = test_client.post(
        "/api/v1/events",
        json={
            "source": "aws-cloudtrail",
            "event_type": "ConsoleLogin",
            "severity": "high",
            "message": "Unexpected console login",
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == 1
    assert response.json()["source"] == "aws-cloudtrail"
    assert session.event.message == "Unexpected console login"
    assert session.closed


def test_create_event_rolls_back_on_database_error(client):
    test_client, session = client
    session.commit_error = SQLAlchemyError("database credentials must not be exposed")

    response = test_client.post(
        "/api/v1/events",
        json={
            "source": "aws-cloudtrail",
            "event_type": "ConsoleLogin",
            "severity": "high",
            "message": "Unexpected console login",
        },
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to save event."
    assert "credentials" not in response.text
    assert session.rolled_back
    assert session.closed


def test_unexpected_detection_error_rolls_back_event(client, monkeypatch):
    test_client, session = client

    def fail_detection(_event, _db):
        raise RuntimeError("unexpected internal failure")

    monkeypatch.setattr("app.api.events.evaluate_event", fail_detection)
    response = test_client.post(
        "/api/v1/events",
        json={
            "source": "aws-cloudtrail",
            "event_type": "ConsoleLogin",
            "severity": "high",
            "message": "Unexpected console login",
        },
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to save event."
    assert "unexpected internal failure" not in response.text
    assert session.rolled_back
    assert session.closed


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