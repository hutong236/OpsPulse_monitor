"""告警身份、水位、重放与详情。真实 PostgreSQL，不使用 SQLite。"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path
from uuid import uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from tests.test_alertmanager_webhook import (
    AM_PORT,
    TEST_IP,
    ScriptedProbe,
    _alert,
    _alertmanager_binary,
    _am,
    _batch,
    _bind,
    _ensure_alias,
    _headers,
    _login,
    _make_cert,
    _operator,
    _post_webhook,
    _prom,
    _settings,
    _spawn,
    _version,
    _wait_https,
)
from tests.test_identity_security import PASSWORD, reset_identity

from app.core.logging import JsonFormatter
from app.domains.alert.identity import backoff_seconds, compare_generation
from app.domains.alert.service import process_available
from app.main import create_app

START = "2026-12-18T00:00:00Z"
NEWER = "2026-12-18T01:00:00Z"


def test_backoff_schedule() -> None:
    assert [backoff_seconds(item) for item in range(1, 6)] == [1, 5, 30, 120, 600]
    assert backoff_seconds(6) is None


def test_generation_order_keeps_sub_microseconds() -> None:
    assert (
        compare_generation("2026-12-18T00:00:00.000001000Z", "2026-12-18T00:00:00.000001001Z") < 0
    )
    assert compare_generation("2026-12-18T08:00:00+08:00", "2026-12-18T00:00:00Z") == 0


def test_downgrade_returns_to_inbox(migrate_database_url: str) -> None:
    from tests.conftest import run_alembic

    run_alembic(migrate_database_url, "upgrade", "head")
    run_alembic(migrate_database_url, "downgrade", "0005_alertmanager_webhook_inbox")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        events = conn.execute(text("SELECT to_regclass('alert_events')")).scalar_one()
        check = conn.execute(
            text(
                """
                SELECT pg_get_constraintdef(oid)
                FROM pg_constraint
                WHERE conname = 'ck_raw_alerts_no_fabricated_binding'
                """
            )
        ).scalar_one()
    engine.dispose()
    assert version == "0005_alertmanager_webhook_inbox"
    assert events is None
    assert "resource_id IS NULL" in check


@pytest.fixture()
def am(migrated_database_url: str):
    reset_identity(migrated_database_url)
    application = create_app(_settings(migrated_database_url))
    application.state.probe = ScriptedProbe()
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, migrated_database_url
    engine.dispose()


@pytest.fixture()
def stack(am):
    client, engine, url = am
    ops, scope_id = _operator(client, engine)
    created = _am(client, ops["csrf_token"], scope_id)
    prom = _prom_and_keep(client, ops["csrf_token"], scope_id, created)
    client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))
    admin = _login(client, "root.admin")
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "alert.reader",
            "name": "告警只读",
            "permission_codes": ["alert.read"],
            "scope_ids": [scope_id],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert role.status_code == 201, role.text
    other_scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": "other", "name": "其他系统"},
        headers=_headers(admin["csrf_token"]),
    )
    assert other_scope.status_code == 201, other_scope.text
    other_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "alert.other",
            "name": "其他告警",
            "permission_codes": ["alert.read"],
            "scope_ids": [other_scope.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert other_role.status_code == 201, other_role.text
    duty = client.post(
        "/api/v1/admin/users",
        json={
            "username": "duty.one",
            "display_name": "值班甲",
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert duty.status_code == 201, duty.text
    outsider = client.post(
        "/api/v1/admin/users",
        json={
            "username": "duty.other",
            "display_name": "其他值班",
            "password": PASSWORD,
            "role_ids": [other_role.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert outsider.status_code == 201, outsider.text
    client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
    return {
        "client": client,
        "engine": engine,
        "url": url,
        "scope_id": scope_id,
        "am": created,
        "prom": prom,
        "token": created["token_once"],
    }


def test_three_firings_one_event_and_replay_is_idempotent(stack) -> None:
    _post_many(stack, "Repeat", "fp-repeat", START, "P1", 3)
    assert process_available(stack["engine"], limit=10) == 3
    event = _only_event(stack["engine"])
    assert event["repeat_count"] == 2
    assert event["created_severity"] == "P1"
    assert event["current_severity"] == "P1"
    assert event["lifecycle_status"] == "FIRING"
    assert _counts(stack["engine"]) == (1, 1)
    _replay_all(stack)
    assert process_available(stack["engine"], limit=10) == 3
    assert _counts(stack["engine"]) == (1, 1)
    assert _only_event(stack["engine"])["repeat_count"] == 2


def test_concurrent_same_k_creates_one_event(stack) -> None:
    _post_many(stack, "Race", "fp-race", START, "P2", 2)
    barrier = threading.Barrier(2)

    def once() -> int:
        barrier.wait(timeout=5)
        return process_available(stack["engine"], limit=1, lease_seconds=30)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _item: once(), (1, 2)))
    assert sum(results) == 2
    assert _counts(stack["engine"]) == (1, 1)
    assert _only_event(stack["engine"])["repeat_count"] == 1


def test_newer_resolved_arrives_before_firing_and_stale_does_not_regress(stack) -> None:
    _post_one(stack, "Order", "fp-order", START, "P1", "firing")
    _post_one(stack, "Order", "fp-order", NEWER, "P1", "resolved")
    _hold(stack["engine"], NEWER)
    assert process_available(stack["engine"], limit=10) == 1
    assert _only_event(stack["engine"])["lifecycle_status"] == "FIRING"
    _release(stack["engine"], NEWER)
    assert process_available(stack["engine"], limit=10) == 1
    recovered = _only_event(stack["engine"])
    assert recovered["lifecycle_status"] == "RECOVERED"
    assert recovered["repeat_count"] == 0
    _post_one(stack, "Order", "fp-order", NEWER, "P1", "firing")
    _post_one(stack, "Order", "fp-order", "2026-12-17T23:00:00Z", "P1", "firing")
    assert process_available(stack["engine"], limit=10) == 2
    assert _only_event(stack["engine"])["lifecycle_status"] == "RECOVERED"
    buckets = _buckets(stack["engine"])
    assert buckets.count("STALE") == 2
    assert buckets.count("RESOLVED") == 1
    assert buckets.count("NEW_EVENT") == 1


def test_same_k_severity_conflict_is_quarantined(stack) -> None:
    _post_one(stack, "Level", "fp-level", START, "P1", "firing")
    assert process_available(stack["engine"]) == 1
    _post_one(stack, "Level", "fp-level", START, "P3", "firing")
    assert process_available(stack["engine"]) == 1
    event = _only_event(stack["engine"])
    assert event["created_severity"] == "P1"
    assert event["current_severity"] == "P1"
    with stack["engine"].connect() as conn:
        reason = conn.execute(
            text(
                """
                SELECT isolation_reason FROM raw_alerts
                WHERE labels->>'severity' = 'P3'
                """
            )
        ).scalar_one()
    assert reason == "severity_conflict"
    with pytest.raises(DBAPIError, match="created_severity is immutable"):
        with stack["engine"].begin() as conn:
            conn.execute(text("UPDATE alert_events SET created_severity = 'P4'"))


def test_unknown_severity_falls_back_without_dropping_original(stack) -> None:
    _post_one(stack, "Odd", "fp-odd", START, "critical", "firing")
    assert process_available(stack["engine"]) == 1
    event = _only_event(stack["engine"])
    assert event["created_severity"] == "P2"
    assert event["severity_anomaly"] is True
    with stack["engine"].connect() as conn:
        original = conn.execute(
            text("SELECT original_severity FROM alert_event_members")
        ).scalar_one()
    assert original == "critical"


def test_unknown_source_and_resource_conflict_do_not_guess(stack) -> None:
    unknown = _post_webhook(
        stack["client"],
        stack["am"]["id"],
        stack["token"],
        _batch([_alert("Ghost", fingerprint="fp-ghost", source="not-a-prom")]),
    )
    assert unknown.status_code == 202, unknown.text
    conflict = _post_one(
        stack,
        "Conflict",
        "fp-conflict",
        START,
        "P2",
        "firing",
        extra={"platform_resource_id": str(uuid4())},
    )
    assert conflict.status_code == 202
    pending = _post_one(stack, "Unbound", "fp-unbound", START, "P2", "firing")
    assert pending.status_code == 202
    process_available(stack["engine"], limit=10)
    with stack["engine"].connect() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT labels->>'alertname' AS name, bucket, isolation_reason
                FROM raw_alerts
                ORDER BY labels->>'alertname'
                """
                )
            )
            .mappings()
            .all()
        )
        events = (
            conn.execute(text("SELECT mapping_state, title FROM alert_events ORDER BY title"))
            .mappings()
            .all()
        )
    by_name = {row["name"]: row for row in rows}
    assert by_name["Ghost"]["bucket"] == "QUARANTINE"
    assert by_name["Ghost"]["isolation_reason"] == "unknown_source"
    assert by_name["Conflict"]["bucket"] == "QUARANTINE"
    assert by_name["Conflict"]["isolation_reason"] == "resource_conflict"
    assert by_name["Unbound"]["bucket"] == "NEW_EVENT"
    assert [dict(row) for row in events] == [{"mapping_state": "PENDING_BIND", "title": "Unbound"}]


def test_display_name_does_not_change_identity(stack) -> None:
    first = _alert("Same", starts=START, labels={"severity": "P2", "display_name": "甲"})
    second = _alert("Same", starts=START, labels={"severity": "P2", "display_name": "乙"})
    response = _post_webhook(
        stack["client"], stack["am"]["id"], stack["token"], _batch([first, second])
    )
    assert response.status_code == 202, response.text
    assert process_available(stack["engine"], limit=10) == 2
    assert _counts(stack["engine"]) == (1, 1)


def test_cross_source_same_fingerprint_creates_two_events(stack) -> None:
    client = stack["client"]
    ops = _login(client, "am.admin")
    other = _prom(client, ops["csrf_token"], stack["scope_id"], "other.prom")
    version = _version(stack["engine"], stack["am"]["id"])
    bound = client.put(
        f"/api/v1/integrations/alertmanager/{stack['am']['id']}/prometheus",
        json={"prom_ids": [stack["prom"]["id"], other["id"]]},
        headers=_headers(ops["csrf_token"], version),
    )
    assert bound.status_code == 200, bound.text
    client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))
    _post_one(stack, "Cross", "fp-cross", START, "P1", "firing", source="lab.prom")
    _post_one(stack, "Cross", "fp-cross", START, "P1", "firing", source="other.prom")
    assert process_available(stack["engine"], limit=10) == 2
    with stack["engine"].connect() as conn:
        sources = conn.execute(
            text("SELECT source_key FROM alert_events ORDER BY source_key")
        ).scalars()
    assert list(sources) == ["lab.prom", "other.prom"]


def test_closed_event_same_generation_does_not_increment_repeat(stack) -> None:
    _post_one(stack, "Closed", "fp-closed", START, "P1", "firing")
    assert process_available(stack["engine"]) == 1
    with stack["engine"].begin() as conn:
        conn.execute(
            text(
                """
                UPDATE alert_events
                SET lifecycle_status = 'CLOSED',
                    closed_at = clock_timestamp(),
                    version = version + 1
                """
            )
        )
    _post_one(stack, "Closed", "fp-closed", START, "P1", "firing")
    assert process_available(stack["engine"]) == 1
    event = _only_event(stack["engine"])
    assert event["lifecycle_status"] == "CLOSED"
    assert event["repeat_count"] == 0
    assert _buckets(stack["engine"]).count("CLOSED_ACTIVE") == 1


def test_dead_letter_replay_processes_once(stack, monkeypatch: pytest.MonkeyPatch) -> None:
    _post_one(stack, "Dead", "fp-dead", START, "P4", "firing")

    def fail(conn, raw_id, lease_token) -> None:
        del conn, raw_id, lease_token
        raise RuntimeError("forced")

    monkeypatch.setattr("app.domains.alert.service.apply_claimed", fail)
    for _ in range(6):
        with stack["engine"].begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE raw_alerts
                    SET available_at = clock_timestamp(),
                        lease_until = NULL,
                        lease_token = NULL
                    WHERE bucket = 'PENDING'
                    """
                )
            )
        process_available(stack["engine"], limit=5, lease_seconds=30)
    with stack["engine"].connect() as conn:
        bucket = conn.execute(text("SELECT bucket FROM raw_alerts")).scalar_one()
        attempts = conn.execute(text("SELECT attempts FROM raw_alerts")).scalar_one()
    assert bucket == "DEAD_LETTER"
    assert attempts == 6
    monkeypatch.undo()
    _replay_all(stack)
    assert process_available(stack["engine"], limit=5) == 1
    assert _counts(stack["engine"]) == (1, 1)
    _replay_all(stack)
    assert process_available(stack["engine"], limit=5) == 1
    assert _counts(stack["engine"]) == (1, 1)


def test_detail_hides_unverified_expr_and_other_scope(stack) -> None:
    _post_one(
        stack,
        "CpuHigh",
        "fp-detail",
        START,
        "P1",
        "firing",
        annotations={"summary": "cpu high", "expr": "up == 0"},
    )
    assert process_available(stack["engine"]) == 1
    event_id = _only_event(stack["engine"])["id"]
    client = stack["client"]
    duty = _login(client, "duty.one")
    detail = client.get(f"/api/v1/alerts/{event_id}", headers=_headers(duty["csrf_token"]))
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["expr_status"] == "UNAVAILABLE"
    assert body["expr"] is None
    assert body["rule_snapshot"]["status"] == "UNAVAILABLE"
    assert body["rule_snapshot"]["reason"] == "HISTORICAL_EXPR_UNVERIFIED"
    assert body["rule_snapshot"]["expr"] is None
    assert body["annotations"]["summary"] == "cpu high"
    assert body["labels"]["alertname"] == "CpuHigh"
    notes = client.get(
        f"/api/v1/alerts/{event_id}/annotations",
        headers=_headers(duty["csrf_token"]),
    )
    assert notes.json()["expr_status"] == "UNAVAILABLE"
    members = client.get(
        f"/api/v1/alerts/{event_id}/members",
        headers=_headers(duty["csrf_token"]),
    )
    assert members.status_code == 200, members.text
    assert members.json()["items"][0]["source_state"] == "ACTIVE"
    timeline = client.get(
        f"/api/v1/alerts/{event_id}/timeline",
        headers=_headers(duty["csrf_token"]),
    )
    assert timeline.json()["items"][0]["action"] == "NEW_EVENT"
    listed = client.get(
        "/api/v1/alerts",
        params={"severity": "P1", "lifecycle": "FIRING", "search": "Cpu", "source": "lab.prom"},
        headers=_headers(duty["csrf_token"]),
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["mapping_state"] == "PENDING_BIND"
    client.post("/api/v1/auth/logout", headers=_headers(duty["csrf_token"]))
    outsider = _login(client, "duty.other")
    hidden = client.get(f"/api/v1/alerts/{event_id}", headers=_headers(outsider["csrf_token"]))
    assert hidden.status_code == 404
    empty = client.get("/api/v1/alerts", headers=_headers(outsider["csrf_token"]))
    assert empty.json()["total"] == 0
    client.post("/api/v1/auth/logout", headers=_headers(outsider["csrf_token"]))
    ops = _login(client, "am.admin")
    quarantine = client.get("/api/v1/alerts/quarantine", headers=_headers(ops["csrf_token"]))
    assert quarantine.status_code == 403


def test_real_alertmanager_delivery_becomes_one_event(stack, tmp_path: Path) -> None:
    client = stack["client"]
    ops = _login(client, "am.admin")
    token = stack["token"]
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(_server_settings(stack["url"])),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    process = None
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
        _make_cert(tmp_path / "certs", TEST_IP)
        _write_config(tmp_path, port, stack["am"]["id"], token)
        root = logging.getLogger()
        root.addHandler(handler)
        process = _spawn(
            [
                str(_alertmanager_binary()),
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
        _post_am(tmp_path / "certs" / "ca.pem", [_live_alert()])
        _wait_raw(stack["engine"], 1)
    finally:
        logging.getLogger().removeHandler(handler)
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except Exception:
                process.kill()
        server.should_exit = True
        thread.join(timeout=5)
    assert token not in stream.getvalue()
    with stack["engine"].connect() as conn:
        raw = (
            conn.execute(text("SELECT fingerprint, starts_at_exact FROM raw_alerts"))
            .mappings()
            .one()
        )
    for _ in range(2):
        sent = _post_webhook(
            client,
            stack["am"]["id"],
            token,
            _batch(
                [
                    _alert(
                        "Live",
                        fingerprint=raw["fingerprint"],
                        starts=raw["starts_at_exact"],
                        labels={"severity": "P1", "job": "batch"},
                    )
                ]
            ),
        )
        assert sent.status_code == 202, sent.text
    assert process_available(stack["engine"], limit=10) == 3
    event = _only_event(stack["engine"])
    assert event["repeat_count"] == 2
    assert _counts(stack["engine"]) == (1, 1)
    client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))


def _prom_and_keep(client, csrf: str, scope_id: str, created: dict) -> dict:
    prom = _prom(client, csrf, scope_id)
    _bind(client, csrf, created, prom["id"])
    return prom


def _post_one(
    stack,
    name: str,
    fingerprint: str,
    starts: str,
    severity: str,
    status: str,
    *,
    source: str = "lab.prom",
    extra: dict[str, str] | None = None,
    annotations: dict[str, str] | None = None,
):
    labels = {"severity": severity}
    if extra:
        labels.update(extra)
    return _post_webhook(
        stack["client"],
        stack["am"]["id"],
        stack["token"],
        _batch(
            [
                _alert(
                    name,
                    status=status,
                    source=source,
                    starts=starts,
                    fingerprint=fingerprint,
                    labels=labels,
                    annotations=annotations,
                )
            ]
        ),
    )


def _post_many(stack, name: str, fingerprint: str, starts: str, severity: str, count: int) -> None:
    for _ in range(count):
        response = _post_one(stack, name, fingerprint, starts, severity, "firing")
        assert response.status_code == 202, response.text


def _hold(engine, exact: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE raw_alerts
                SET available_at = clock_timestamp() + interval '1 day'
                WHERE starts_at_exact = :exact
                """
            ),
            {"exact": exact},
        )


def _release(engine, exact: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE raw_alerts
                SET available_at = clock_timestamp()
                WHERE starts_at_exact = :exact
                """
            ),
            {"exact": exact},
        )


def _replay_all(stack) -> None:
    client = stack["client"]
    ops = _login(client, "am.admin")
    with stack["engine"].connect() as conn:
        raw_ids = list(conn.execute(text("SELECT id FROM raw_alerts")).scalars())
    for raw_id in raw_ids:
        response = client.post(
            f"/api/v1/integrations/alertmanager/raw/{raw_id}/replay",
            headers=_headers(ops["csrf_token"]),
        )
        assert response.status_code == 200, response.text
    client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))


def _only_event(engine) -> dict:
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT id::text AS id, repeat_count, created_severity, current_severity,
                       lifecycle_status, severity_anomaly, mapping_state
                FROM alert_events
                """
                )
            )
            .mappings()
            .all()
        )
    assert len(rows) == 1
    return dict(rows[0])


def _counts(engine) -> tuple[int, int]:
    with engine.connect() as conn:
        events = int(conn.execute(text("SELECT count(*) FROM alert_events")).scalar_one())
        members = int(conn.execute(text("SELECT count(*) FROM alert_event_members")).scalar_one())
    return events, members


def _buckets(engine) -> list[str]:
    with engine.connect() as conn:
        return list(conn.execute(text("SELECT bucket FROM raw_alerts")).scalars())


def _server_settings(url: str):
    from app.core.config import Settings

    return Settings(
        app_env="test",
        database_url=url,
        expose_docs=False,
        log_level="INFO",
        prom_config_root="/tmp/opspulse-am-config",
        prom_allowlist=f"{TEST_IP}:19090,{TEST_IP}:{AM_PORT}",
        prom_allow_cidrs=f"{TEST_IP}/32",
        prom_http_timeout_seconds=2,
    )


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _write_config(directory: Path, port: int, am_id: str, token: str) -> None:
    (directory / "web.yml").write_text(
        "tls_server_config:\n"
        f"  cert_file: {directory / 'certs' / 'server.pem'}\n"
        f"  key_file: {directory / 'certs' / 'server.key'}\n",
        encoding="utf-8",
    )
    (directory / "alertmanager.yml").write_text(
        "route:\n"
        "  receiver: opspulse\n"
        "  group_by: ['alertname']\n"
        "  group_wait: 0s\n"
        "  group_interval: 1s\n"
        "  repeat_interval: 1h\n"
        "receivers:\n"
        "  - name: opspulse\n"
        "    webhook_configs:\n"
        "      - url: "
        f"'http://127.0.0.1:{port}/api/v1/integrations/alertmanager/{am_id}/webhook'\n"
        "        send_resolved: true\n"
        "        http_config:\n"
        "          authorization:\n"
        "            type: Bearer\n"
        f"            credentials: '{token}'\n",
        encoding="utf-8",
    )


def _live_alert() -> dict:
    return {
        "labels": {
            "alertname": "Live",
            "instance": "db-1",
            "job": "batch",
            "severity": "P1",
            "platform_source_id": "lab.prom",
        },
        "annotations": {"summary": "live"},
        "startsAt": START,
        "endsAt": "0001-01-01T00:00:00Z",
    }


def _post_am(ca_file: Path, alerts: list[dict]) -> None:
    import json
    import subprocess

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
        input=json.dumps(alerts).encode(),
        check=True,
    )


def _wait_raw(engine, count: int) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        with engine.connect() as conn:
            found = int(conn.execute(text("SELECT count(*) FROM raw_alerts")).scalar_one())
        if found >= count:
            return
        time.sleep(0.2)
    raise AssertionError("没有等到 Alertmanager 投递")
