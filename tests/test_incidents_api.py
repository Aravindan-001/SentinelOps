import os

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
from app.main import app
from app.models import Base


@pytest.fixture
def client():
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
            yield test_client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        Base.metadata.drop_all(engine)
        engine.dispose()


def incident_payload(**overrides):
    payload = {
        "title": "Suspicious console login",
        "description": "A login was detected from an unusual location.",
        "severity": "high",
        "source": "aws-cloudtrail",
        "rule_name": "unusual_console_login",
    }
    payload.update(overrides)
    return payload


def create_event(client, message="Unexpected login"):
    response = client.post(
        "/api/v1/events",
        json={
            "source": "aws-cloudtrail",
            "event_type": "ConsoleLogin",
            "severity": "high",
            "message": message,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_create_incident_defaults_open_status(client):
    response = client.post("/api/v1/incidents", json=incident_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Suspicious console login"
    assert body["severity"] == "high"
    assert body["status"] == "open"
    assert body["id"] > 0
    assert body["created_at"]
    assert body["updated_at"]


def test_create_incident_associates_events(client):
    event = create_event(client)

    response = client.post(
        "/api/v1/incidents",
        json=incident_payload(event_ids=[event["id"], event["id"]]),
    )

    assert response.status_code == 201
    incident_id = response.json()["id"]
    events_response = client.get(f"/api/v1/incidents/{incident_id}/events")

    assert events_response.status_code == 200
    assert [item["id"] for item in events_response.json()] == [event["id"]]


def test_create_incident_rejects_missing_event(client):
    response = client.post(
        "/api/v1/incidents",
        json=incident_payload(event_ids=[999]),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "One or more events were not found."


@pytest.mark.parametrize(
    "overrides",
    [
        {"severity": "urgent"},
        {"status": "investigating"},
    ],
)
def test_create_incident_rejects_invalid_values(client, overrides):
    response = client.post(
        "/api/v1/incidents",
        json=incident_payload(**overrides),
    )

    assert response.status_code == 422


def test_list_incidents_supports_pagination(client):
    created = [
        client.post("/api/v1/incidents", json=incident_payload(title=f"Incident {index}"))
        for index in range(3)
    ]
    assert all(response.status_code == 201 for response in created)

    response = client.get("/api/v1/incidents?skip=1&limit=1")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created[1].json()["id"]


def test_list_incidents_rejects_invalid_pagination(client):
    assert client.get("/api/v1/incidents?skip=-1").status_code == 422
    assert client.get("/api/v1/incidents?limit=101").status_code == 422


def test_get_incident_returns_details(client):
    created = client.post("/api/v1/incidents", json=incident_payload())

    response = client.get(f"/api/v1/incidents/{created.json()['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == created.json()["id"]
    assert response.json()["description"] == incident_payload()["description"]


def test_get_missing_incident_and_events_return_404(client):
    assert client.get("/api/v1/incidents/999").status_code == 404
    assert client.get("/api/v1/incidents/999/events").status_code == 404
    assert client.patch(
        "/api/v1/incidents/999",
        json={"status": "resolved"},
    ).status_code == 404


def test_patch_incident_status_and_severity(client):
    created = client.post("/api/v1/incidents", json=incident_payload())
    incident_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"status": "acknowledged", "severity": "critical"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"
    assert response.json()["severity"] == "critical"


def test_patch_rejects_empty_null_and_invalid_updates(client):
    created = client.post("/api/v1/incidents", json=incident_payload())
    incident_url = f"/api/v1/incidents/{created.json()['id']}"

    assert client.patch(incident_url, json={}).status_code == 422
    assert client.patch(incident_url, json={"status": None}).status_code == 422
    assert client.patch(incident_url, json={"severity": "urgent"}).status_code == 422


def test_list_incident_events_is_empty_without_associations(client):
    created = client.post("/api/v1/incidents", json=incident_payload())

    response = client.get(f"/api/v1/incidents/{created.json()['id']}/events")

    assert response.status_code == 200
    assert response.json() == []


def test_database_errors_are_generic_and_rolled_back(client):
    class BrokenSession:
        rolled_back = False
        closed = False

        def add(self, _instance):
            pass

        def commit(self):
            raise SQLAlchemyError("database credentials must not be exposed")

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    session = BrokenSession()

    def override_broken_db():
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_broken_db
    try:
        with TestClient(app) as test_client:
            response = test_client.post(
                "/api/v1/incidents",
                json=incident_payload(),
            )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to process incident request."
    assert "credentials" not in response.text
    assert session.rolled_back
    assert session.closed
