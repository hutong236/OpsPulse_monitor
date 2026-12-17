"""Alertmanager 纳管、Webhook inbox 与真实 Alertmanager。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool
from tests.conftest import run_alembic
from tests.test_identity_security import ORIGIN, PASSWORD, reset_identity

from app.api.v1.alertmanager import read_capped_body
from app.core.config import Settings
from app.core.failures import AppError
from app.core.logging import JsonFormatter
from app.domains.identity.catalog import QUARANTINE_SCOPE_ID
from app.domains.identity.service import bootstrap_admin
from app.domains.integration.alertmanager_service import claim_raw, render_template
from app.domains.integration.probe import ProbeResponse
from app.domains.integration.webhook_validate import parse_webhook
from app.main import create_app

# 测试文件在 backend/tests。parents[2] 才是仓库根。
# GitHub Actions ubuntu-24.04 的 checkout 目录名多一层，不能用 parents[1]。
REPO_ROOT = Path(__file__).resolve().parents[2]
SHA_FILE = REPO_ROOT / "deploy" / "alertmanager" / "SHA256SUMS"
BIN_ROOT = Path("/tmp/opspulse-bin")
TEST_IP = "10.14.0.14"
PROM_PORT = 19090
AM_PORT = 19093
CANARY = "synthetic-marker-not-for-logs-9f3c"


def _headers(csrf: str, version: int | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    return headers


def _settings(url: str) -> Settings:
    return Settings(
        app_env="test",
        database_url=url,
        expose_docs=False,
        log_level="INFO",
        prom_config_root="/tmp/opspulse-am-config",
        prom_allowlist=f"{TEST_IP}:{PROM_PORT},{TEST_IP}:{AM_PORT}",
        prom_allow_cidrs=f"{TEST_IP}/32",
        prom_http_timeout_seconds=2,
    )


class ScriptedProbe:
    def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
        del endpoint, method, path, ca_file, timeout
        return ProbeResponse(200, b"ok", None, False)


@pytest.fixture()
def am(migrated_database_url: str):
    reset_identity(migrated_database_url)
    settings = _settings(migrated_database_url)
    application = create_app(settings)
    application.state.probe = ScriptedProbe()
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, migrated_database_url
    engine.dispose()


def _bootstrap(engine) -> None:
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=UUID("00000000-0000-4000-8000-000000000041"),
    )


def _login(client: TestClient, username: str) -> dict:
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    assert csrf.status_code == 200, csrf.text
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _operator(client: TestClient, engine) -> tuple[dict, str]:
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": "lab", "name": "实验室"},
        headers=_headers(admin["csrf_token"]),
    )
    assert scope.status_code == 201, scope.text
    scope_id = scope.json()["id"]
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "am.ops",
            "name": "告警接入",
            "permission_codes": ["integration.manage", "settings.manage", "job.replay"],
            "scope_ids": [scope_id],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert role.status_code == 201, role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "am.admin",
            "display_name": "告警接入管理员",
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert created.status_code == 201, created.text
    client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
    user = _login(client, "am.admin")
    return user, scope_id


def _prom(client: TestClient, csrf: str, scope_id: str, source: str = "lab.prom") -> dict:
    response = client.post(
        "/api/v1/integrations/prometheus",
        json={
            "scope_id": scope_id,
            "logical_source_id": source,
            "name": source,
            "query_endpoint": f"https://{TEST_IP}:{PROM_PORT}",
            "scrape_interval_seconds": 15,
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _am(client: TestClient, csrf: str, scope_id: str, name: str = "实验室 AM") -> dict:
    response = client.post(
        "/api/v1/integrations/alertmanager",
        json={
            "scope_id": scope_id,
            "name": name,
            "api_endpoint": f"https://{TEST_IP}:{AM_PORT}",
            "credential_ref": "secret://alertmanager/api",
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["token_once"]
    assert "webhook_token_hash" not in body
    return body


def _bind(client: TestClient, csrf: str, am: dict, prom_id: str) -> dict:
    response = client.put(
        f"/api/v1/integrations/alertmanager/{am['id']}/prometheus",
        json={"prom_ids": [prom_id]},
        headers=_headers(csrf, am["version"]),
    )
    assert response.status_code == 200, response.text
    return response.json()


def _alert(
    name: str,
    *,
    status: str = "firing",
    source: str | None = "lab.prom",
    starts: str = "2026-12-17T00:00:00Z",
    ends: str | None = None,
    labels: dict[str, str] | None = None,
    annotations: dict[str, str] | None = None,
    fingerprint: str | None = None,
) -> dict:
    merged = {"alertname": name}
    if source is not None:
        merged["platform_source_id"] = source
    if labels:
        merged.update(labels)
    body = {
        "status": status,
        "labels": merged,
        "annotations": annotations or {"summary": "disk"},
        "startsAt": starts,
    }
    if ends is not None:
        body["endsAt"] = ends
    elif status == "firing":
        body["endsAt"] = "0001-01-01T00:00:00Z"
    else:
        body["endsAt"] = "2026-12-17T00:10:00Z"
    if fingerprint is not None:
        body["fingerprint"] = fingerprint
    return body


def _post_webhook(client: TestClient, am_id: str, token: str | None, payload: dict | bytes):
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    content = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return client.post(
        f"/api/v1/integrations/alertmanager/{am_id}/webhook",
        content=content,
        headers={**headers, "Content-Type": "application/json"},
    )


def _counts(engine) -> tuple[int, int]:
    with engine.connect() as conn:
        batches = int(conn.execute(text("SELECT count(*) FROM webhook_batches")).scalar_one())
        raws = int(conn.execute(text("SELECT count(*) FROM raw_alerts")).scalar_one())
    return batches, raws


def test_checksum_file_resolves_at_repository_root() -> None:
    assert SHA_FILE.is_file()
    assert SHA_FILE.relative_to(REPO_ROOT) == Path("deploy/alertmanager/SHA256SUMS")
    template = (REPO_ROOT / "deploy" / "alertmanager" / "alertmanager.yml").read_text(
        encoding="utf-8"
    )
    assert "send_resolved: true" in template
    assert "max_alerts: 0" in template
    assert "secret://alertmanager/webhook-token" in template
    assert "Bearer " not in template or "credentials: secret://" in template


def test_illegal_precision_is_rejected_before_storage() -> None:
    with pytest.raises(AppError) as caught:
        parse_webhook(
            json.dumps(
                {
                    "version": "4",
                    "alerts": [_alert("Disk", starts="2026-12-17T00:00:00.1234567890Z")],
                }
            ).encode(),
            max_bytes=2 * 1024 * 1024,
            max_alerts=500,
        )
    assert caught.value.status_code == 422
    assert caught.value.details["errors"][0]["reason"] == "precision"


def test_render_template_points_at_opspulse_base() -> None:
    am_id = UUID("00000000-0000-4000-8000-0000000000aa")
    rendered = render_template(am_id=am_id, public_base_url="https://opspulse.example.invalid")
    webhook = f"https://opspulse.example.invalid/api/v1/integrations/alertmanager/{am_id}/webhook"
    assert webhook in rendered
    assert "10.14.0.14" not in rendered
    assert "api_endpoint" not in rendered


class _Chunks:
    def __init__(self, headers: dict[str, str], chunks: list[bytes]) -> None:
        self.headers = headers
        self._chunks = chunks
        self.pulled = 0

    async def stream(self):
        for chunk in self._chunks:
            self.pulled += 1
            yield chunk


def test_content_length_rejects_before_reading_body() -> None:
    request = _Chunks({"content-length": "999999"}, [b"x" * 32, b"y" * 32])
    with pytest.raises(AppError) as caught:
        asyncio.run(read_capped_body(request, 100))
    assert caught.value.status_code == 413
    assert request.pulled == 0


def test_stream_stops_once_cap_is_exceeded() -> None:
    request = _Chunks({}, [b"a" * 80, b"b" * 80, b"c" * 80])
    with pytest.raises(AppError) as caught:
        asyncio.run(read_capped_body(request, 100))
    assert caught.value.status_code == 413
    assert request.pulled == 2


def test_repository_claims_with_skip_locked() -> None:
    source = (
        REPO_ROOT / "backend" / "app" / "domains" / "integration" / "alertmanager_repository.py"
    ).read_text(encoding="utf-8")
    assert "FOR UPDATE SKIP LOCKED" in source


def test_token_rotation_rejection_and_template(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    prom = _prom(client, csrf, scope_id)
    created = _am(client, csrf, scope_id)
    token = created["token_once"]
    bound = _bind(client, csrf, created, prom["id"])
    template = client.get(
        f"/api/v1/integrations/alertmanager/{created['id']}/config-template",
        headers=_headers(csrf),
    )
    assert template.status_code == 200, template.text
    yaml_text = template.json()["yaml_template"]
    assert "send_resolved: true" in yaml_text
    assert "max_alerts: 0" in yaml_text
    assert token not in yaml_text
    assert "secret://alertmanager/webhook-token" in yaml_text
    webhook = (
        f"https://opspulse.example.invalid/api/v1/integrations/alertmanager/{created['id']}/webhook"
    )
    assert webhook in yaml_text
    assert created["api_endpoint"] not in yaml_text

    missing = _post_webhook(client, created["id"], None, {"version": "4", "alerts": []})
    assert missing.status_code == 401, missing.text
    assert token not in missing.text
    wrong = _post_webhook(client, created["id"], "not-the-token", _batch([_alert("Disk")]))
    assert wrong.status_code == 403, wrong.text
    assert token not in wrong.text
    unknown = _post_webhook(client, str(uuid4()), token, _batch([_alert("Disk")]))
    assert unknown.status_code == 403, unknown.text
    assert _counts(engine) == (0, 0)

    accepted = _post_webhook(client, created["id"], token, _batch([_alert("Disk")]))
    assert accepted.status_code == 202, accepted.text
    assert set(accepted.json()) == {"batch_id", "accepted_count", "truncated_count"}
    assert accepted.json()["accepted_count"] == 1
    _assert_token_stored(engine, created["id"], token)

    rotated = client.post(
        f"/api/v1/integrations/alertmanager/{created['id']}/rotate-token",
        json={"overlap_seconds": 120, "reason": "交接"},
        headers=_headers(csrf, bound["version"]),
    )
    assert rotated.status_code == 200, rotated.text
    new_token = rotated.json()["token_once"]
    assert new_token != token
    assert rotated.json()["expires_old_at"] is not None
    still = _post_webhook(client, created["id"], token, _batch([_alert("Old")]))
    assert still.status_code == 202, still.text
    fresh = _post_webhook(client, created["id"], new_token, _batch([_alert("New")]))
    assert fresh.status_code == 202, fresh.text

    revoked = client.post(
        f"/api/v1/integrations/alertmanager/{created['id']}/rotate-token",
        json={"overlap_seconds": 0, "reason": "作废"},
        headers=_headers(csrf, rotated.json()["version"]),
    )
    assert revoked.status_code == 200, revoked.text
    final_token = revoked.json()["token_once"]
    assert revoked.json()["expires_old_at"] is None
    rejected = _post_webhook(client, created["id"], new_token, _batch([_alert("Gone")]))
    assert rejected.status_code == 403, rejected.text
    current = _post_webhook(client, created["id"], final_token, _batch([_alert("Current")]))
    assert current.status_code == 202, current.text
    _assert_secret_absent(engine, token, new_token, final_token)


def test_invalid_batch_size_and_precision_store_nothing(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    created = _am(client, user["csrf_token"], scope_id)
    token = created["token_once"]
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    illegal = _post_webhook(
        client,
        created["id"],
        token,
        _batch([_alert("Good"), _alert("Bad", starts="2026-12-17T00:00:00")]),
    )
    assert illegal.status_code == 422, illegal.text
    assert CANARY not in illegal.text
    assert _counts(engine) == (0, 0)

    precise = _post_webhook(
        client,
        created["id"],
        token,
        _batch([_alert("Nano", starts="2026-12-17T00:00:00.1234567890Z")]),
    )
    assert precise.status_code == 422, precise.text
    assert _counts(engine) == (0, 0)

    huge = b'{"version":"4","alerts":[]}' + b"x" * (2 * 1024 * 1024)
    oversized = _post_webhook(client, created["id"], token, huge)
    assert oversized.status_code == 413, oversized.text
    many = _batch([_alert(f"N{index}", fingerprint=f"fp{index}") for index in range(501)])
    too_many = _post_webhook(client, created["id"], token, many)
    assert too_many.status_code == 413, too_many.text
    long_value = _alert("Wide", labels={"note": "v" * 4097})
    too_wide = _post_webhook(client, created["id"], token, _batch([long_value]))
    assert too_wide.status_code == 413, too_wide.text
    assert _counts(engine) == (0, 0)


def test_submicro_truncation_marker_keeps_exact_text(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    created = _am(client, user["csrf_token"], scope_id)
    token = created["token_once"]
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    starts = "2026-12-17T01:02:03.123456789Z"
    generator = "https://prom.example/" + ("a" * 3000)
    severity = "critical-" + ("b" * 200)
    payload = _batch(
        [
            _alert(
                "Nano",
                starts=starts,
                labels={"severity": severity},
                annotations={"summary": CANARY},
            )
        ]
    )
    payload["alerts"][0]["generatorURL"] = generator
    payload["truncatedAlerts"] = 2
    accepted = _post_webhook(client, created["id"], token, payload)
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["truncated_count"] == 2
    with engine.connect() as conn:
        raw = (
            conn.execute(
                text(
                    """
                SELECT starts_at_exact, truncation_flags, original_severity, severity,
                       generator_url, labels->>'severity' AS full_severity,
                       field_truncations, resource_id
                FROM raw_alerts
                """
                )
            )
            .mappings()
            .one()
        )
        marker = conn.execute(text("SELECT truncation_marker FROM webhook_batches")).scalar_one()
    assert raw["starts_at_exact"] == starts
    assert "STARTS_AT_SUB_MICRO" in raw["truncation_flags"]
    assert "GENERATOR_URL" in raw["truncation_flags"]
    assert "ORIGINAL_SEVERITY" in raw["truncation_flags"]
    assert raw["full_severity"] == severity
    assert raw["original_severity"] != severity
    assert raw["severity"] == "P2"
    assert raw["generator_url"] != generator
    assert raw["generator_url"].startswith("https://prom.example/")
    assert raw["resource_id"] is None
    assert marker == "TRUNCATED_ALERTS"
    stored = json.loads(json.dumps(raw["field_truncations"]))
    assert {item["field"] for item in stored} >= {"generator_url", "original_severity"}


def test_database_failure_returns_503_without_rows(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    created = _am(client, user["csrf_token"], scope_id)
    token = created["token_once"]
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    app_engine = client.app.state.engine

    def fail_commit(_conn) -> None:
        raise OperationalError("COMMIT", {}, Exception("forced"))

    event.listen(app_engine, "commit", fail_commit)
    try:
        response = _post_webhook(client, created["id"], token, _batch([_alert("Disk")]))
    finally:
        event.remove(app_engine, "commit", fail_commit)
    assert response.status_code == 503, response.text
    assert response.json()["code"] == "SERVICE_UNAVAILABLE"
    assert _counts(engine) == (0, 0)


def test_replay_lease_isolation_and_receipt(am) -> None:
    client, engine, url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _am(client, csrf, scope_id)
    token = created["token_once"]
    prom = _prom_and_bind(client, csrf, scope_id, created)
    first = _post_webhook(
        client,
        created["id"],
        token,
        _batch(
            [
                _alert("One", fingerprint="fp-one"),
                _alert("Two", fingerprint="fp-two"),
            ]
        ),
    )
    assert first.status_code == 202, first.text
    with engine.connect() as conn:
        raws = (
            conn.execute(
                text("SELECT id, received_at, labels, batch_id FROM raw_alerts ORDER BY item_index")
            )
            .mappings()
            .all()
        )
    assert len(raws) == 2
    before = _counts(engine)
    replay = client.post(
        f"/api/v1/integrations/alertmanager/raw/{raws[0]['id']}/replay",
        headers=_headers(csrf),
    )
    assert replay.status_code == 200, replay.text
    again = client.post(
        f"/api/v1/integrations/alertmanager/raw/{raws[0]['id']}/replay",
        headers=_headers(csrf),
    )
    assert again.status_code == 200, again.text
    assert _counts(engine) == before
    with engine.connect() as conn:
        kept = (
            conn.execute(
                text("SELECT received_at, labels, batch_id FROM raw_alerts WHERE id = :id"),
                {"id": raws[0]["id"]},
            )
            .mappings()
            .one()
        )
    assert kept["received_at"] == raws[0]["received_at"]
    assert kept["batch_id"] == raws[0]["batch_id"]
    assert kept["labels"]["alertname"] == "One"

    found: list[str] = []

    def once() -> None:
        local = create_engine(url, poolclass=NullPool)
        try:
            rows = claim_raw(local, limit=1, lease_seconds=30)
            if rows:
                found.append(str(rows[0]["id"]))
        finally:
            local.dispose()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _item: once(), (1, 2)))
    assert len(found) == 2
    assert len(set(found)) == 2
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE raw_alerts
                SET lease_until = clock_timestamp() - interval '1 second'
                WHERE id = :id
                """
            ),
            {"id": raws[0]["id"]},
        )
    reclaimed = claim_raw(engine, limit=1, lease_seconds=30)
    assert reclaimed
    assert {str(item["id"]) for item in reclaimed} <= {str(raws[0]["id"]), str(raws[1]["id"])}

    unknown = _post_webhook(
        client,
        created["id"],
        token,
        _batch(
            [
                _alert(
                    "Foreign",
                    source="other.prom",
                    labels={"platform_resource_id": "missing"},
                )
            ]
        ),
    )
    assert unknown.status_code == 202, unknown.text
    with engine.connect() as conn:
        quarantined = (
            conn.execute(
                text(
                    """
                SELECT bucket, receipt_scope_id, resource_id, isolation_reason
                FROM raw_alerts
                WHERE labels->>'alertname' = 'Foreign'
                """
                )
            )
            .mappings()
            .one()
        )
    assert quarantined["bucket"] == "QUARANTINE"
    assert quarantined["receipt_scope_id"] == QUARANTINE_SCOPE_ID
    assert quarantined["resource_id"] is None
    assert quarantined["isolation_reason"] == "unknown_source"

    disabled = client.patch(
        f"/api/v1/integrations/alertmanager/{created['id']}",
        json={"status": "DISABLED"},
        headers=_headers(csrf, _version(engine, created["id"])),
    )
    assert disabled.status_code == 200, disabled.text
    stopped = _post_webhook(client, created["id"], token, _batch([_alert("Stopped")]))
    assert stopped.status_code == 202, stopped.text
    with engine.connect() as conn:
        reason = conn.execute(
            text(
                """
                SELECT isolation_reason FROM raw_alerts
                WHERE labels->>'alertname' = 'Stopped'
                """
            )
        ).scalar_one()
    assert reason == "disabled"

    enabled = client.patch(
        f"/api/v1/integrations/alertmanager/{created['id']}",
        json={"status": "ACTIVE"},
        headers=_headers(csrf, disabled.json()["version"]),
    )
    assert enabled.status_code == 200, enabled.text
    receipt = client.post(
        f"/api/v1/integrations/alertmanager/{created['id']}/test",
        json={"expected_epoch": enabled.json()["config_epoch"], "prom_id": prom["id"]},
        headers=_headers(csrf),
    )
    assert receipt.status_code == 202, receipt.text
    marker = receipt.json()["marker_once"]
    tested = _post_webhook(
        client,
        created["id"],
        token,
        _batch([_alert("Probe", labels={"platform_test_receipt": marker})]),
    )
    assert tested.status_code == 202, tested.text
    listed = client.get(
        f"/api/v1/integrations/alertmanager/{created['id']}/test-receipts",
        headers=_headers(csrf),
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["status"] == "RECEIVED"
    claimed = claim_raw(engine, limit=10, lease_seconds=30)
    assert all(str(item["id"]) != _raw_id(engine, "Probe") for item in claimed)
    with engine.begin() as conn:
        with pytest.raises(Exception):
            conn.execute(
                text(
                    "UPDATE raw_alerts SET receipt_scope_id = :scope "
                    "WHERE labels->>'alertname' = 'One'"
                ),
                {"scope": QUARANTINE_SCOPE_ID},
            )


def test_logs_omit_token_and_payload(am) -> None:
    client, _engine, _url = am
    user, scope_id = _operator(client, _engine)
    created = _am(client, user["csrf_token"], scope_id)
    token = created["token_once"]
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        bad = _post_webhook(
            client,
            created["id"],
            token,
            _batch([_alert("Bad", starts="not-a-time", annotations={"summary": CANARY})]),
        )
        good = _post_webhook(
            client,
            created["id"],
            token,
            _batch([_alert("Good", annotations={"summary": CANARY})]),
        )
    finally:
        root.removeHandler(handler)
    logged = stream.getvalue()
    assert bad.status_code == 422
    assert good.status_code == 202
    assert token not in logged
    assert CANARY not in logged
    assert token not in bad.text
    assert CANARY not in bad.text


def test_e2e01_stage_accepts_firing_without_event(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    created = _am(client, user["csrf_token"], scope_id)
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    response = _post_webhook(
        client, created["id"], created["token_once"], _batch([_alert("CpuHigh")])
    )
    assert response.status_code == 202, response.text
    assert "event_id" not in response.json()
    with engine.connect() as conn:
        status = conn.execute(text("SELECT source_status FROM raw_alerts")).scalar_one()
        events = conn.execute(text("SELECT to_regclass('alert_events')")).scalar_one()
    assert status == "FIRING"
    assert events is None


def test_e2e03_stage_replay_does_not_duplicate_batch(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _am(client, csrf, scope_id)
    _prom_and_bind(client, csrf, scope_id, created)
    _post_webhook(client, created["id"], created["token_once"], _batch([_alert("Repeat")]))
    raw_id = _raw_id(engine, "Repeat")
    before = _counts(engine)
    for _ in range(2):
        replay = client.post(
            f"/api/v1/integrations/alertmanager/raw/{raw_id}/replay",
            headers=_headers(csrf),
        )
        assert replay.status_code == 200, replay.text
    assert _counts(engine) == before


def test_e2e09_stage_binding_template_and_receipt(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _am(client, csrf, scope_id)
    prom = _prom_and_bind(client, csrf, scope_id, created)
    template = client.get(
        f"/api/v1/integrations/alertmanager/{created['id']}/config-template",
        headers=_headers(csrf),
    )
    assert "send_resolved: true" in template.json()["yaml_template"]
    with engine.connect() as conn:
        epoch = int(
            conn.execute(
                text("SELECT config_epoch FROM prom_clusters WHERE id = :id"),
                {"id": prom["id"]},
            ).scalar_one()
        )
    assert epoch == 2
    version = _version(engine, created["id"])
    receipt = client.post(
        f"/api/v1/integrations/alertmanager/{created['id']}/test",
        json={"expected_epoch": version and _epoch(engine, created["id"]), "prom_id": prom["id"]},
        headers=_headers(csrf),
    )
    assert receipt.status_code == 202, receipt.text
    assert receipt.json()["status"] == "PENDING"


def test_t18_unknown_source_and_resource_stay_unbound(am) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    created = _am(client, user["csrf_token"], scope_id)
    _prom_and_bind(client, user["csrf_token"], scope_id, created)
    response = _post_webhook(
        client,
        created["id"],
        created["token_once"],
        _batch(
            [
                _alert(
                    "Unbound",
                    source="missing.source",
                    labels={"platform_resource_id": "not-a-resource"},
                )
            ]
        ),
    )
    assert response.status_code == 202, response.text
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    """
                SELECT bucket, resource_id, labels->>'platform_resource_id' AS resource_label
                FROM raw_alerts
                """
                )
            )
            .mappings()
            .one()
        )
    assert row["bucket"] == "QUARANTINE"
    assert row["resource_id"] is None
    assert row["resource_label"] == "not-a-resource"


def test_prom_rebind_rejects_stale_version_without_dropping_binding(am) -> None:
    client, engine, url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    prom = _prom(client, csrf, scope_id)
    first = _am(client, csrf, scope_id, "AM-A")
    second = _am(client, csrf, scope_id, "AM-B")
    _bind(client, csrf, first, prom["id"])
    current = client.get(
        f"/api/v1/integrations/prometheus/{prom['id']}",
        headers=_headers(csrf),
    )
    assert current.status_code == 200, current.text
    version = int(current.json()["version"])
    stale = client.put(
        f"/api/v1/integrations/prometheus/{prom['id']}/alertmanagers",
        json={"am_ids": [second["id"]]},
        headers=_headers(csrf, max(version - 1, 0)),
    )
    assert stale.status_code == 409, stale.text
    assert _bound_am(engine, prom["id"]) == first["id"]

    missing = client.put(
        f"/api/v1/integrations/prometheus/{prom['id']}/alertmanagers",
        json={"am_ids": [str(uuid4())]},
        headers=_headers(csrf, version),
    )
    assert missing.status_code == 404, missing.text
    assert _bound_am(engine, prom["id"]) == first["id"]

    started = threading.Event()
    release = threading.Event()

    def hold() -> None:
        local = create_engine(url, poolclass=NullPool)
        try:
            with local.begin() as conn:
                conn.execute(
                    text("SELECT id FROM prom_clusters WHERE id = :id FOR UPDATE"),
                    {"id": prom["id"]},
                )
                started.set()
                assert release.wait(5)
                conn.execute(
                    text(
                        """
                        UPDATE prom_clusters
                        SET version = version + 1, updated_at = clock_timestamp()
                        WHERE id = :id
                        """
                    ),
                    {"id": prom["id"]},
                )
        finally:
            local.dispose()

    worker = threading.Thread(target=hold)
    worker.start()
    assert started.wait(5)
    threading.Thread(target=lambda: (time.sleep(0.2), release.set()), daemon=True).start()
    raced = client.put(
        f"/api/v1/integrations/prometheus/{prom['id']}/alertmanagers",
        json={"am_ids": [second["id"]]},
        headers=_headers(csrf, version),
    )
    worker.join(timeout=5)
    assert raced.status_code == 409, raced.text
    assert _bound_am(engine, prom["id"]) == first["id"]

    fresh = client.get(
        f"/api/v1/integrations/prometheus/{prom['id']}",
        headers=_headers(csrf),
    )
    moved = client.put(
        f"/api/v1/integrations/prometheus/{prom['id']}/alertmanagers",
        json={"am_ids": [second["id"]]},
        headers=_headers(csrf, int(fresh.json()["version"])),
    )
    assert moved.status_code == 200, moved.text
    assert _bound_am(engine, prom["id"]) == second["id"]


def _bound_am(engine, prom_id: str) -> str | None:
    with engine.connect() as conn:
        found = conn.execute(
            text("SELECT am_id FROM prom_am_bindings WHERE prom_id = :id"),
            {"id": prom_id},
        ).scalar_one_or_none()
    return None if found is None else str(found)


def test_migration_downgrade_removes_only_alertmanager_tables(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    run_alembic(migrate_database_url, "downgrade", "0004_resources")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        am_table = conn.execute(text("SELECT to_regclass('am_clusters')")).scalar_one()
        prom_table = conn.execute(text("SELECT to_regclass('prom_clusters')")).scalar_one()
        raw_table = conn.execute(text("SELECT to_regclass('raw_alerts')")).scalar_one()
    engine.dispose()
    assert version == "0004_resources"
    assert am_table is None
    assert raw_table is None
    assert prom_table == "prom_clusters"
    run_alembic(migrate_database_url, "upgrade", "head")


def test_real_alertmanager_mixed_batch_omits_inhibited(am, tmp_path: Path) -> None:
    client, engine, _url = am
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _am(client, csrf, scope_id)
    token = created["token_once"]
    _prom_and_bind(client, csrf, scope_id, created)
    port = _free_port()
    server_app = create_app(_settings(_url))
    server = uvicorn.Server(
        uvicorn.Config(server_app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    process: subprocess.Popen[bytes] | None = None
    log_path = tmp_path / "alertmanager.log"
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    try:
        thread.start()
        deadline = time.time() + 15
        while not server.started:
            if time.time() > deadline:
                raise RuntimeError("webhook 服务没有启动")
            time.sleep(0.05)
        _ensure_alias()
        binary = _alertmanager_binary()
        _make_cert(tmp_path / "certs", TEST_IP)
        _write_am_config(tmp_path, port, created["id"], token)
        process = _spawn(
            [
                str(binary),
                f"--config.file={tmp_path / 'alertmanager.yml'}",
                f"--web.config.file={tmp_path / 'web.yml'}",
                f"--web.listen-address={TEST_IP}:{AM_PORT}",
                f"--storage.path={tmp_path / 'data'}",
                "--cluster.listen-address=",
                "--log.level=info",
            ],
            log_path,
        )
        _wait_https(TEST_IP, AM_PORT, tmp_path / "certs" / "ca.pem", "/-/healthy")
        root = logging.getLogger()
        root.addHandler(handler)
        _post_alerts(
            tmp_path / "certs" / "ca.pem",
            [
                _am_alert("SourceAlert", "db-1", firing=True),
                _am_alert("InhibitedAlert", "db-1", firing=True),
                _am_alert("DiskFull", "db-2", firing=True),
            ],
        )
        _wait_names(engine, {"SourceAlert", "DiskFull"})
        _post_alerts(
            tmp_path / "certs" / "ca.pem",
            [_am_alert("DiskFull", "db-2", firing=False)],
        )
        _wait_mixed(engine)
    finally:
        root = logging.getLogger()
        root.removeHandler(handler)
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        server.should_exit = True
        thread.join(timeout=5)
    logged = stream.getvalue() + _tail(log_path).replace(token, "[redacted]")
    assert token not in stream.getvalue()
    assert CANARY not in stream.getvalue()
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT batch_id::text AS batch_id, source_status,
                       labels->>'alertname' AS alertname
                FROM raw_alerts
                """
                )
            )
            .mappings()
            .all()
        )
    names = {row["alertname"] for row in rows}
    assert "InhibitedAlert" not in names, logged
    assert "SourceAlert" in names
    mixed: dict[str, set[str]] = {}
    for row in rows:
        if row["alertname"] in {"SourceAlert", "DiskFull"}:
            mixed.setdefault(row["batch_id"], set()).add(row["source_status"])
    assert any(statuses == {"FIRING", "RESOLVED"} for statuses in mixed.values()), logged


def _batch(alerts: list[dict]) -> dict:
    return {"version": "4", "status": "firing", "truncatedAlerts": 0, "alerts": alerts}


def _prom_and_bind(client: TestClient, csrf: str, scope_id: str, created: dict) -> dict:
    prom = _prom(client, csrf, scope_id)
    _bind(client, csrf, created, prom["id"])
    return prom


def _assert_token_stored(engine, am_id: str, token: str) -> None:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    with engine.connect() as conn:
        stored = conn.execute(
            text("SELECT webhook_token_hash FROM am_clusters WHERE id = :id"),
            {"id": am_id},
        ).scalar_one()
    assert bytes(stored) == digest
    assert token.encode() not in bytes(stored)


def _assert_secret_absent(engine, *tokens: str) -> None:
    with engine.connect() as conn:
        audit = conn.execute(
            text("SELECT coalesce(string_agg(after::text, ''), '') FROM audit_logs")
        ).scalar_one()
        payload = conn.execute(
            text("SELECT coalesce(string_agg(payload::text, ''), '') FROM webhook_batches")
        ).scalar_one()
    for token in tokens:
        assert token not in audit
        assert token not in payload


def _version(engine, am_id: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT version FROM am_clusters WHERE id = :id"),
                {"id": am_id},
            ).scalar_one()
        )


def _epoch(engine, am_id: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT config_epoch FROM am_clusters WHERE id = :id"),
                {"id": am_id},
            ).scalar_one()
        )


def _raw_id(engine, name: str) -> str:
    with engine.connect() as conn:
        return str(
            conn.execute(
                text("SELECT id FROM raw_alerts WHERE labels->>'alertname' = :name"),
                {"name": name},
            ).scalar_one()
        )


def _settings_url(engine) -> str:
    return str(engine.url)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _ensure_alias() -> None:
    ip_bin = shutil.which("ip") or "/usr/sbin/ip"
    shown = subprocess.run(
        [ip_bin, "-4", "addr", "show", "dev", "lo"],
        capture_output=True,
        text=True,
    )
    if TEST_IP in shown.stdout:
        return
    for command in (
        [ip_bin, "addr", "add", f"{TEST_IP}/32", "dev", "lo"],
        ["sudo", "-n", ip_bin, "addr", "add", f"{TEST_IP}/32", "dev", "lo"],
    ):
        subprocess.run(command, check=False)
    shown = subprocess.run(
        [ip_bin, "-4", "addr", "show", "dev", "lo"],
        capture_output=True,
        text=True,
    )
    if TEST_IP not in shown.stdout:
        raise RuntimeError("无法配置测试地址 10.14.0.14")


def _make_cert(directory: Path, ip: str) -> None:
    directory.mkdir(parents=True)
    san = directory / "san.cnf"
    san.write_text(f"subjectAltName=IP:{ip}\n", encoding="utf-8")
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(directory / "ca.key"),
            "-out",
            str(directory / "ca.pem"),
            "-days",
            "2",
            "-subj",
            "/CN=opspulse-test-ca",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "openssl",
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(directory / "server.key"),
            "-out",
            str(directory / "server.csr"),
            "-subj",
            f"/CN={ip}",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "openssl",
            "x509",
            "-req",
            "-in",
            str(directory / "server.csr"),
            "-CA",
            str(directory / "ca.pem"),
            "-CAkey",
            str(directory / "ca.key"),
            "-CAcreateserial",
            "-out",
            str(directory / "server.pem"),
            "-days",
            "2",
            "-extfile",
            str(san),
        ],
        check=True,
        capture_output=True,
    )


def _write_am_config(directory: Path, port: int, am_id: str, token: str) -> None:
    (directory / "web.yml").write_text(
        "tls_server_config:\n"
        f"  cert_file: {directory / 'certs' / 'server.pem'}\n"
        f"  key_file: {directory / 'certs' / 'server.key'}\n",
        encoding="utf-8",
    )
    (directory / "alertmanager.yml").write_text(
        "route:\n"
        "  receiver: opspulse\n"
        "  group_by: ['job']\n"
        "  group_wait: 0s\n"
        "  group_interval: 1s\n"
        "  repeat_interval: 1h\n"
        "receivers:\n"
        "  - name: opspulse\n"
        "    webhook_configs:\n"
        "      - url: "
        f"'http://127.0.0.1:{port}/api/v1/integrations/alertmanager/{am_id}/webhook'\n"
        "        send_resolved: true\n"
        "        max_alerts: 0\n"
        "        http_config:\n"
        "          authorization:\n"
        "            type: Bearer\n"
        f"            credentials: '{token}'\n"
        "inhibit_rules:\n"
        "  - source_matchers:\n"
        "      - 'alertname = SourceAlert'\n"
        "    target_matchers:\n"
        "      - 'alertname = InhibitedAlert'\n"
        "    equal:\n"
        "      - instance\n",
        encoding="utf-8",
    )


def _am_alert(name: str, instance: str, *, firing: bool) -> dict:
    ends = "0001-01-01T00:00:00Z" if firing else datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "labels": {
            "alertname": name,
            "instance": instance,
            "job": "batch",
            "severity": "critical" if name == "SourceAlert" else "warning",
            "platform_source_id": "lab.prom",
        },
        "annotations": {"summary": CANARY},
        "startsAt": "2026-12-17T00:00:00Z",
        "endsAt": ends,
    }


def _post_alerts(ca_file: Path, alerts: list[dict]) -> None:
    payload = json.dumps(alerts).encode()
    subprocess.run(
        [
            "curl",
            "--cacert",
            str(ca_file),
            "--fail-with-body",
            "-sS",
            "-X",
            "POST",
            f"https://{TEST_IP}:{AM_PORT}/api/v2/alerts",
            "-H",
            "Content-Type: application/json",
            "--data-binary",
            "@-",
        ],
        input=payload,
        check=True,
    )


def _wait_names(engine, names: set[str]) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        with engine.connect() as conn:
            found = {
                str(item)
                for item in conn.execute(
                    text("SELECT labels->>'alertname' FROM raw_alerts")
                ).scalars()
            }
        if names <= found and "InhibitedAlert" not in found:
            return
        time.sleep(0.2)
    raise AssertionError(f"没有等到告警 {names}")


def _wait_mixed(engine) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT batch_id::text, source_status, labels->>'alertname' AS name
                    FROM raw_alerts
                    """
                )
            ).all()
        grouped: dict[str, set[str]] = {}
        for batch_id, status, name in rows:
            if name in {"SourceAlert", "DiskFull"}:
                grouped.setdefault(str(batch_id), set()).add(str(status))
        if any(statuses == {"FIRING", "RESOLVED"} for statuses in grouped.values()):
            return
        time.sleep(0.2)
    raise AssertionError("没有等到同一批次里的 firing 与 resolved")


def _alertmanager_binary() -> Path:
    binary = BIN_ROOT / "alertmanager-0.28.1.linux-amd64" / "alertmanager"
    if binary.is_file():
        return binary
    if not SHA_FILE.is_file():
        raise FileNotFoundError(f"校验文件不在仓库根目录: {SHA_FILE}")
    sums = {
        line.split()[1]: line.split()[0]
        for line in SHA_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    name = "alertmanager-0.28.1.linux-amd64.tar.gz"
    target = BIN_ROOT / name
    BIN_ROOT.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "-o",
                str(target),
                "https://github.com/prometheus/alertmanager/releases/download/v0.28.1/" + name,
            ],
            check=True,
        )
    check = subprocess.run(["sha256sum", str(target)], check=True, capture_output=True, text=True)
    if check.stdout.split()[0] != sums[name]:
        raise RuntimeError("alertmanager 校验失败")
    subprocess.run(["tar", "-xzf", str(target), "-C", str(BIN_ROOT)], check=True)
    return binary


def _spawn(command: list[str], log_path: Path) -> subprocess.Popen[bytes]:
    handle = log_path.open("wb")
    return subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT)


def _wait_https(host: str, port: int, ca_file: Path, path: str) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        result = subprocess.run(
            ["curl", "--cacert", str(ca_file), "-fsS", f"https://{host}:{port}{path}"],
            check=False,
            capture_output=True,
        )
        if result.returncode == 0:
            return
        time.sleep(0.2)
    raise RuntimeError("Alertmanager 没有就绪")


def _tail(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-4000:]
