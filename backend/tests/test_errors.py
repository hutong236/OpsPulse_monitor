from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.models import ApiModel
from app.core.config import Settings
from app.main import create_app


class EchoBody(ApiModel):
    name: str


def _client() -> TestClient:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="test"))

    @app.post("/api/v1/_contract/echo")
    def echo(body: EchoBody) -> dict[str, str]:
        return {"name": body.name}

    @app.get("/api/v1/_contract/boom")
    def boom() -> dict[str, str]:
        raise RuntimeError("super-secret-db-password")

    return TestClient(app)


def test_not_found_uses_error_contract() -> None:
    with _client() as client:
        response = client.get("/api/v1/missing")
    body = response.json()
    assert response.status_code == 404
    assert body["code"] == "NOT_FOUND"
    assert body["message"]
    assert body["details"] == {}
    assert body["request_id"] == response.headers["x-request-id"]


def test_method_not_allowed_uses_error_contract() -> None:
    with _client() as client:
        response = client.post("/health/live")
    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_validation_error_lists_fields() -> None:
    with _client() as client:
        response = client.post("/api/v1/_contract/echo", json={"name": "a", "extra": 1})
    body = response.json()
    assert response.status_code == 422
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["errors"]
    assert body["request_id"] == response.headers["x-request-id"]
    assert "extra" in response.text


def test_malformed_json_is_distinct() -> None:
    with _client() as client:
        response = client.post(
            "/api/v1/_contract/echo",
            content=b"{",
            headers={"content-type": "application/json"},
        )
    body = response.json()
    assert response.status_code == 400
    assert body["code"] == "MALFORMED_JSON"
    assert body["request_id"] == response.headers["x-request-id"]


def test_internal_error_hides_exception_text() -> None:
    with _client() as client:
        response = client.get("/api/v1/_contract/boom")
    body = response.json()
    assert response.status_code == 500
    assert body["code"] == "INTERNAL_ERROR"
    assert body["details"] == {}
    assert "super-secret-db-password" not in response.text
    assert "Traceback" not in response.text
    assert body["request_id"] == response.headers["x-request-id"]
