from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_generates_request_id_when_missing() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="test"))
    with TestClient(app) as client:
        first = client.get("/health/live")
        second = client.get("/health/live")
    assert first.status_code == 200
    left = UUID(first.headers["x-request-id"])
    right = UUID(second.headers["x-request-id"])
    assert left.version == 4
    assert right.version == 4
    assert left != right


def test_passes_through_uuid_request_id() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="test"))
    incoming = "6D83A650-FAC2-4B73-A069-AD74FE3D0A99"
    with TestClient(app) as client:
        response = client.get("/health/live", headers={"X-Request-ID": incoming})
    assert response.headers["x-request-id"] == incoming.lower()


def test_replaces_unsafe_request_id_on_errors() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="test"))
    with TestClient(app) as client:
        response = client.get("/missing", headers={"X-Request-ID": "bad\r\ninjected"})
    request_id = response.headers["x-request-id"]
    assert response.status_code == 404
    assert request_id != "bad\r\ninjected"
    assert "\n" not in request_id
    assert response.json()["request_id"] == request_id
    UUID(request_id)


def test_supplied_request_id_is_kept_on_success() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="test"))
    incoming = str(uuid4())
    with TestClient(app) as client:
        response = client.get("/health/live", headers={"X-Request-ID": incoming})
    assert response.headers["x-request-id"] == incoming
