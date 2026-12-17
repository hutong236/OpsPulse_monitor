from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _settings(url: str | None, timeout: float = 1) -> Settings:
    return Settings(
        app_env="test",
        expose_docs=False,
        database_url=url,
        db_connect_timeout_seconds=timeout,
        log_level="INFO",
    )


def test_live_does_not_require_database() -> None:
    app = create_app(_settings(None))
    with TestClient(app) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_503_when_database_url_missing() -> None:
    app = create_app(_settings(None))
    with TestClient(app) as client:
        response = client.get("/health/ready")
    body = response.json()
    assert response.status_code == 503
    assert body["status"] == "unavailable"
    assert body["checks"]["database"] == "down"
    assert body["checks"]["schema_state"] == "unknown"


def test_ready_503_when_database_unreachable(capsys) -> None:
    url = "postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:59999/opspulse"
    app = create_app(_settings(url))
    with TestClient(app) as client:
        response = client.get("/health/ready")
    captured = capsys.readouterr()
    combined = captured.out + captured.err + response.text
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "down"
    assert "opspulse_dev_only" not in combined


def test_ready_200_on_migrated_postgres(migrated_database_url: str) -> None:
    app = create_app(_settings(migrated_database_url))
    with TestClient(app) as client:
        live = client.get("/health/live")
        ready = client.get("/health/ready")
    assert live.status_code == 200
    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ok",
        "checks": {"database": "ok", "schema_state": "ok"},
    }


def test_ready_503_when_schema_missing(migrate_database_url: str) -> None:
    app = create_app(_settings(migrate_database_url))
    with TestClient(app) as client:
        response = client.get("/health/ready")
    body = response.json()
    assert response.status_code == 503
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["schema_state"] == "incompatible"
    assert "Traceback" not in response.text


def test_docs_hidden_unless_enabled() -> None:
    closed = create_app(_settings(None))
    opened = create_app(Settings(database_url=None, expose_docs=True, app_env="test"))
    with TestClient(closed) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
    with TestClient(opened) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200
