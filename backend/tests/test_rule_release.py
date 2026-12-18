"""规则发布：真实 PostgreSQL，受控文件适配器，以及一条真实 Alertmanager 投递。"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from io import StringIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from tests.test_alert_eventization import (
    _free_port,
    _post_am,
    _server_settings,
    _wait_raw,
    _write_config,
)
from tests.test_alertmanager_webhook import (
    AM_PORT,
    TEST_IP,
    _alertmanager_binary,
    _am,
    _bind,
    _ensure_alias,
    _make_cert,
    _spawn,
    _wait_https,
)
from tests.test_identity_security import ORIGIN, reset_identity
from tests.test_prometheus_integration import _binaries
from tests.test_rules import INSTANCE, _draft, _user

from app.core.config import Settings
from app.core.failures import AppError
from app.core.logging import JsonFormatter
from app.domains.alert.service import process_available
from app.domains.integration.adapter import FileAdapter
from app.domains.integration.probe import ProbeResponse
from app.domains.rule import release_service
from app.domains.rule.artifact import (
    EMPTY_HASH,
    ManagedRule,
    prometheus_rules_body,
    render_rules,
    rules_match,
)
from app.main import create_app

PROM_A = "https://10.12.0.12:19090"
PROM_B = "https://10.12.0.12:19091"


class RulesProbe:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.mode = "match"
        self.fail_urls: set[str] = set()
        self.urls: dict[str, UUID] = {}
        self.mismatch_reads = 0

    def bind(self, endpoint: str, prom_id: UUID) -> None:
        self.urls[endpoint.rstrip("/")] = prom_id

    def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
        del ca_file, timeout
        if method == "POST" and path == "/-/reload":
            if self.mode == "timeout":
                return ProbeResponse(None, b"", "UPSTREAM_TIMEOUT", True)
            return ProbeResponse(200, b"", None, False)
        if path.startswith("/api/v1/rules"):
            if self.mode == "timeout":
                return ProbeResponse(None, b"", "UPSTREAM_TIMEOUT", True)
            if self.mode == "crash":
                raise RuntimeError("rules read crashed")
            if endpoint.url in self.fail_urls:
                body = json.dumps({"status": "success", "data": {"groups": []}}).encode()
                return ProbeResponse(200, body, None, False)
            if self.mode == "mismatch":
                self.mismatch_reads += 1
                if self.mismatch_reads == 1:
                    body = json.dumps({"status": "success", "data": {"groups": []}}).encode()
                    return ProbeResponse(200, body, None, False)
            prom_id = self.urls.get(endpoint.url.rstrip("/"))
            if prom_id is None:
                return ProbeResponse(404, b"", "UPSTREAM_ERROR", False)
            raw = self.root / f"clusters/{prom_id}/rules/live/opspulse.rules.yml"
            text_value = "" if not raw.exists() else raw.read_text(encoding="utf-8")
            if text_value == "":
                body = json.dumps({"status": "success", "data": {"groups": []}}).encode()
            else:
                body = prometheus_rules_body(text_value)
            return ProbeResponse(200, body, None, False)
        return ProbeResponse(200, b"ok", None, False)


def test_rendered_rules_round_trip_and_promtool() -> None:
    prom, _exporter = _binaries()
    rule = ManagedRule(
        alertname="op_" + "ab" * 16,
        expr="up == 1",
        for_seconds=0,
        labels={"team": "lab"},
        annotations={"summary": "CPU 高"},
        rule_id="00000000-0000-4000-8000-0000000000c1",
        version_id="00000000-0000-4000-8000-0000000000d1",
        number=1,
        severity="P1",
        name="cpu-high",
    )
    artifact = render_rules([rule])
    assert rules_match(prometheus_rules_body(artifact.yaml_text), artifact) is True
    assert "for: 0s" in artifact.yaml_text
    from app.domains.rule.artifact import check_rules

    check_rules(artifact.yaml_text, str(prom.parent / "promtool"))


def test_stale_fence_and_hash_cannot_overwrite(tmp_path: Path) -> None:
    adapter = FileAdapter(tmp_path)
    cluster = uuid4()
    first = b"groups:\n- name: opspulse_managed\n  rules:\n    []\n"
    with adapter.rules_writer(cluster):
        fence = adapter.cas_rules(cluster, first, 0, EMPTY_HASH)
    assert fence == 1
    current = adapter.rules_hash(cluster)
    with pytest.raises(AppError) as stale:
        with adapter.rules_writer(cluster):
            adapter.cas_rules(cluster, b"newer\n", 0, current)
    assert stale.value.code == "FENCE_REJECTED"
    assert adapter.read_rules_bytes(cluster) == first
    with pytest.raises(AppError) as cas:
        with adapter.rules_writer(cluster):
            adapter.cas_rules(cluster, b"newer\n", 1, EMPTY_HASH)
    assert cas.value.code == "CAS_REJECTED"
    assert adapter.read_rules_bytes(cluster) == first
    with pytest.raises(AppError):
        adapter.resolve("clusters/../../etc/passwd")


@pytest.fixture()
def publish(migrated_database_url: str, tmp_path: Path):
    reset_identity(migrated_database_url)
    prom, _exporter = _binaries()
    settings = Settings(
        app_env="test",
        database_url=migrated_database_url,
        expose_docs=False,
        log_level="WARNING",
        prom_config_root=str(tmp_path),
        prom_allowlist=f"10.12.0.12:19090,10.12.0.12:19091,{TEST_IP}:{AM_PORT}",
        prom_allow_cidrs=f"10.12.0.12/32,{TEST_IP}/32",
        promtool_path=str(prom.parent / "promtool"),
        prom_http_timeout_seconds=2,
    )
    application = create_app(settings)
    probe = RulesProbe(tmp_path)
    application.state.probe = probe
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, settings, probe, tmp_path
    engine.dispose()


def _headers(csrf: str, version: int | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    return headers


def _seed(engine, scope_id: str, endpoints: list[str]) -> tuple[list[str], str]:
    resource_id = uuid4()
    prom_ids: list[str] = []
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO resources (id, scope_id, name, type, environment)
                VALUES (:id, :scope, 'web', 'node', 'lab')
                """
            ),
            {"id": resource_id, "scope": scope_id},
        )
        for index, endpoint in enumerate(endpoints):
            prom_id = uuid4()
            target_id = uuid4()
            prom_ids.append(str(prom_id))
            conn.execute(
                text(
                    """
                    INSERT INTO prom_clusters (
                        id, logical_source_id, name, query_endpoint, adapter_type,
                        config_locator_ref, status, scrape_interval_seconds
                    ) VALUES (
                        :id, :source, :name, :endpoint, 'file',
                        'clusters/lab', 'REGISTERED', 60
                    )
                    """
                ),
                {
                    "id": prom_id,
                    "source": "lab.source" if index == 0 else f"lab.source.{index}",
                    "name": f"lab-{index}",
                    "endpoint": endpoint,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO integration_scopes (id, kind, scope_id, prom_id)
                    VALUES (:id, 'prometheus', :scope, :prom)
                    """
                ),
                {"id": uuid4(), "scope": scope_id, "prom": prom_id},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO prom_targets (id, prom_id, scope_id, job, instance)
                    VALUES (:id, :prom, :scope, 'node', :instance)
                    """
                ),
                {"id": target_id, "prom": prom_id, "scope": scope_id, "instance": INSTANCE},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO resource_targets (
                        id, scope_id, resource_id, prom_id, target_id, job, instance,
                        scrape_interval_seconds
                    ) VALUES (
                        :id, :scope, :resource, :prom, :target, 'node', :instance, 60
                    )
                    """
                ),
                {
                    "id": uuid4(),
                    "scope": scope_id,
                    "resource": resource_id,
                    "prom": prom_id,
                    "target": target_id,
                    "instance": INSTANCE,
                },
            )
    return prom_ids, str(resource_id)


def _operator(client, engine):
    user, scope_id = _user(
        client,
        engine,
        username="rule.publisher",
        role_code="rule.publisher",
        permissions=[
            "rule.manage",
            "rule.promql",
            "release.manage",
            "integration.manage",
            "alert.read",
        ],
        scope_code="lab",
    )
    return user, scope_id


def _create(client, csrf: str, scope_id: str, prom_ids: list[str], resource_id: str, **extra):
    created = client.post(
        "/api/v1/rules",
        json=_draft(scope_id, prom_ids[0], resource_id, target_prom_ids=prom_ids, **extra),
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    return created.json()


def _publish(client, csrf: str, rule: dict, *, targets: list[dict] | None = None):
    body: dict = {
        "version_id": rule["draft_version_id"],
        "preview_hash": rule["preview_hash"],
    }
    if targets is not None:
        body["targets"] = targets
    return client.post(
        f"/api/v1/rules/{rule['id']}/publish",
        json=body,
        headers=_headers(csrf, int(rule["version"])),
    )


def _reload_rule(client, csrf: str, rule_id: str) -> dict:
    current = client.get(f"/api/v1/rules/{rule_id}", headers=_headers(csrf))
    assert current.status_code == 200, current.text
    return current.json()


def _file(root: Path, prom_id: str) -> bytes:
    path = root / "clusters" / prom_id / "rules" / "live" / "opspulse.rules.yml"
    if not path.exists():
        return b""
    return path.read_bytes()


def test_reload_200_mismatch_is_not_applied(publish) -> None:
    client, engine, _settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    probe.mode = "mismatch"
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0)
    response = _publish(client, csrf, rule)
    assert response.status_code == 502, response.text
    release_id = response.json()["details"]["release_id"]
    viewed = client.get(f"/api/v1/releases/{release_id}", headers=_headers(csrf))
    assert viewed.status_code == 200, viewed.text
    body = viewed.json()
    assert body["status"] == "FAILED"
    assert body["targets"][0]["status"] == "FAILED"
    assert body["targets"][0]["error_code"] == "VERIFY_FAILED"
    fresh = _reload_rule(client, csrf, rule["id"])
    assert fresh["applied_version_id"] is None
    assert fresh["applied_versions"][0]["version_id"] is None
    assert _file(root, prom_ids[0]) == b""


def test_partial_clusters_keep_exact_outcomes(publish) -> None:
    client, engine, _settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A, PROM_B])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    probe.bind(PROM_B, UUID(prom_ids[1]))
    probe.fail_urls.add(PROM_B)
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0)
    response = _publish(client, csrf, rule)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "PARTIAL"
    by_prom = {item["prom_id"]: item["status"] for item in body["targets"]}
    assert by_prom[prom_ids[0]] == "APPLIED"
    assert by_prom[prom_ids[1]] == "FAILED"
    assert _file(root, prom_ids[0]) != b""
    assert _file(root, prom_ids[1]) == b""
    fresh = _reload_rule(client, csrf, rule["id"])
    applied = {item["prom_id"]: item["version_id"] for item in fresh["applied_versions"]}
    assert applied[prom_ids[0]] == rule["draft_version_id"]
    assert applied[prom_ids[1]] is None
    assert fresh["applied_version_id"] is None
    assert fresh["desired_version_id"] == rule["draft_version_id"]


def test_unknown_blocks_until_reconcile_and_crash_recovers(publish) -> None:
    client, engine, _settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0)
    first = _publish(client, csrf, rule)
    assert first.status_code == 200, first.text
    current = _reload_rule(client, csrf, rule["id"])
    probe.mode = "crash"
    crashed = _publish(client, csrf, current)
    assert crashed.status_code == 409, crashed.text
    assert crashed.json()["code"] == "UNKNOWN_BLOCKED"
    release_id = crashed.json()["details"]["release_id"]
    written = _file(root, prom_ids[0])
    assert written != b""
    current = _reload_rule(client, csrf, rule["id"])
    blocked = _publish(client, csrf, current)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "UNKNOWN_BLOCKED"
    assert _file(root, prom_ids[0]) == written
    rolled = client.post(
        f"/api/v1/rules/{rule['id']}/rollback",
        json={"version_id": rule["draft_version_id"]},
        headers=_headers(csrf, int(current["version"])),
    )
    assert rolled.status_code == 409, rolled.text
    assert rolled.json()["code"] == "UNKNOWN_BLOCKED"
    probe.mode = "match"
    reconciled = client.post(
        f"/api/v1/releases/{release_id}/reconcile",
        json={},
        headers=_headers(csrf),
    )
    assert reconciled.status_code == 200, reconciled.text
    assert reconciled.json()["status"] == "APPLIED"
    assert reconciled.json()["targets"][0]["status"] == "APPLIED"
    fresh = _reload_rule(client, csrf, rule["id"])
    assert fresh["applied_version_id"] == rule["draft_version_id"]
    stale = _publish(
        client,
        csrf,
        fresh,
        targets=[
            {
                "prom_id": prom_ids[0],
                "expected_fence": 0,
                "expected_hash": hashlib.sha256(written).hexdigest(),
            }
        ],
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "FENCE_REJECTED"
    assert _file(root, prom_ids[0]) == written


def test_rollback_is_a_new_release_and_failure_keeps_history(publish) -> None:
    client, engine, _settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0, threshold="90")
    first = _publish(client, csrf, rule)
    assert first.status_code == 200, first.text
    first_id = first.json()["id"]
    first_bytes = _file(root, prom_ids[0])
    patched = client.patch(
        f"/api/v1/rules/{rule['id']}",
        json={"threshold": "80"},
        headers=_headers(csrf, int(first.json()["rule_version"])),
    )
    assert patched.status_code == 200, patched.text
    second = _publish(client, csrf, patched.json())
    assert second.status_code == 200, second.text
    assert second.json()["id"] != first_id
    assert b"80" in _file(root, prom_ids[0]) or "80" in _file(root, prom_ids[0]).decode()
    probe.mode = "mismatch"
    current = _reload_rule(client, csrf, rule["id"])
    failed = client.post(
        f"/api/v1/rules/{rule['id']}/rollback",
        json={"version_id": rule["draft_version_id"]},
        headers=_headers(csrf, int(current["version"])),
    )
    assert failed.status_code == 502, failed.text
    failed_id = failed.json()["details"]["release_id"]
    viewed = client.get(f"/api/v1/releases/{failed_id}", headers=_headers(csrf))
    assert viewed.json()["release_type"] == "rollback"
    assert viewed.json()["status"] == "FAILED"
    assert viewed.json()["target_version_id"] == rule["draft_version_id"]
    original = client.get(f"/api/v1/releases/{first_id}", headers=_headers(csrf))
    assert original.json()["status"] == "APPLIED"
    assert original.json()["target_version_id"] == rule["draft_version_id"]
    fresh = _reload_rule(client, csrf, rule["id"])
    assert fresh["applied_version_id"] == patched.json()["draft_version_id"]
    probe.mode = "match"
    again = client.post(
        f"/api/v1/rules/{rule['id']}/rollback",
        json={"version_id": rule["draft_version_id"]},
        headers=_headers(csrf, int(fresh["version"])),
    )
    assert again.status_code == 200, again.text
    assert again.json()["release_type"] == "rollback"
    assert again.json()["previous_release_id"] == failed_id
    assert again.json()["id"] != first_id
    restored = _reload_rule(client, csrf, rule["id"])
    assert restored["applied_version_id"] == rule["draft_version_id"]
    assert first_bytes == _file(root, prom_ids[0]) or b"90" in _file(root, prom_ids[0])
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(text("UPDATE rule_releases SET release_type = 'publish'"))
    with engine.connect() as conn:
        audits = conn.execute(
            text(
                """
                SELECT action FROM audit_logs
                WHERE action LIKE 'rule.%'
                ORDER BY occurred_at
                """
            )
        ).scalars()
        actions = list(audits)
    assert "rule.publish" in actions
    assert "rule.rollback" in actions
    assert "rule.publish.result" in actions
    assert "rule.rollback.result" in actions


def test_e2e_alert_keeps_historical_expr_after_later_edit(publish, tmp_path: Path) -> None:
    client, engine, settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0, threshold="90")
    published = _publish(client, csrf, rule)
    assert published.status_code == 200, published.text
    marker = published.json()["targets"][0]["marker"]
    original_expr = rule["expr"]
    assert b"for: 0s" in _file(root, prom_ids[0])
    am = _am(client, csrf, scope_id, "规则 AM")
    _bind(client, csrf, am, prom_ids[0])
    token = am["token_once"]
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(_server_settings(settings.database_url)),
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
        certs = tmp_path / "certs"
        _make_cert(certs, TEST_IP)
        _write_config(tmp_path, port, am["id"], token)
        logging.getLogger().addHandler(handler)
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
        _wait_https(TEST_IP, AM_PORT, certs / "ca.pem", "/-/healthy")
        _post_am(
            certs / "ca.pem",
            [
                {
                    "labels": {
                        "alertname": rule["stable_alertname"],
                        "severity": "P1",
                        "platform_source_id": "lab.source",
                        "platform_rule_id": rule["id"],
                        "job": "node",
                        "instance": INSTANCE,
                    },
                    "annotations": {
                        "summary": "cpu",
                        "platform_rule_version": "1",
                        "opspulse_release_hash": marker,
                    },
                    "startsAt": "2026-12-18T00:00:00Z",
                    "endsAt": "0001-01-01T00:00:00Z",
                }
            ],
        )
        _wait_raw(engine, 1)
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
    assert process_available(engine, limit=10) >= 1
    with engine.connect() as conn:
        event_id = conn.execute(text("SELECT id FROM alert_events")).scalar_one()
        stored = conn.execute(
            text("SELECT expr, rule_version_id FROM alert_rule_snapshots WHERE event_id = :id"),
            {"id": event_id},
        ).one()
        raw_link = conn.execute(
            text("SELECT rule_version_id, rule_release_id FROM raw_alerts")
        ).one()
    assert stored[0] == original_expr
    assert raw_link[0] == stored[1]
    assert raw_link[1] == UUID(published.json()["id"])
    detail = client.get(f"/api/v1/alerts/{event_id}", headers=_headers(csrf))
    assert detail.status_code == 200, detail.text
    assert detail.json()["expr_status"] == "VERIFIED"
    assert detail.json()["expr"] == original_expr
    assert detail.json()["rule_snapshot"]["rule_id"] == rule["id"]
    assert detail.json()["rule_snapshot"]["for_seconds"] == 0
    assert detail.json()["rule_snapshot"]["severity"] == "P1"
    edited = client.patch(
        f"/api/v1/rules/{rule['id']}",
        json={"threshold": "10"},
        headers=_headers(csrf, int(published.json()["rule_version"])),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["expr"] != original_expr
    again = client.get(f"/api/v1/alerts/{event_id}", headers=_headers(csrf))
    assert again.json()["expr"] == original_expr
    notes = client.get(f"/api/v1/alerts/{event_id}/annotations", headers=_headers(csrf))
    assert notes.json()["expr"] == original_expr
    with engine.connect() as conn:
        frozen = conn.execute(
            text("SELECT expr FROM alert_rule_snapshots WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
        version_expr = conn.execute(
            text("SELECT expr FROM rule_versions WHERE id = :id"),
            {"id": rule["draft_version_id"]},
        ).scalar_one()
    assert frozen == original_expr
    assert version_expr == original_expr


class _Cut(Exception):
    pass


def test_reconcile_while_pending_keeps_disk_and_db_together(publish) -> None:
    client, engine, settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A, PROM_B])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    probe.bind(PROM_B, UUID(prom_ids[1]))
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0)
    seen: dict[str, list[str]] = {}

    def hook(release_id: UUID, prom_id: UUID) -> None:
        del prom_id
        if seen:
            return
        release_service.reconcile_pending(engine, settings, probe)
        explicit = client.post(
            f"/api/v1/releases/{release_id}/reconcile",
            json={},
            headers=_headers(csrf),
        )
        assert explicit.status_code == 200, explicit.text
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT status
                    FROM rule_release_targets
                    WHERE release_id = :id
                    ORDER BY prom_id
                    """
                ),
                {"id": release_id},
            ).scalars()
        seen["status"] = [str(item) for item in rows]

    release_service.before_apply = hook
    try:
        response = _publish(client, csrf, rule)
    finally:
        release_service.before_apply = None
    assert response.status_code == 200, response.text
    assert seen["status"] == ["PENDING", "PENDING"]
    body = response.json()
    assert body["status"] == "APPLIED"
    for target in body["targets"]:
        raw = _file(root, target["prom_id"])
        assert hashlib.sha256(raw).hexdigest() == target["artifact_sha256"]
        assert target["status"] == "APPLIED"
        assert raw != b""


def test_pending_crash_before_expectation_reconciles_nonempty_cluster(publish) -> None:
    client, engine, settings, probe, root = publish
    user, scope_id = _operator(client, engine)
    prom_ids, resource_id = _seed(engine, scope_id, [PROM_A])
    probe.bind(PROM_A, UUID(prom_ids[0]))
    csrf = str(user["csrf_token"])
    rule = _create(client, csrf, scope_id, prom_ids, resource_id, for_seconds=0, threshold="90")
    first = _publish(client, csrf, rule)
    assert first.status_code == 200, first.text
    first_sha = first.json()["targets"][0]["artifact_sha256"]
    assert first_sha != EMPTY_HASH
    kept = _file(root, prom_ids[0])
    assert hashlib.sha256(kept).hexdigest() == first_sha
    patched = client.patch(
        f"/api/v1/rules/{rule['id']}",
        json={"threshold": "80"},
        headers=_headers(csrf, int(first.json()["rule_version"])),
    )
    assert patched.status_code == 200, patched.text

    def hook(release_id: UUID, prom_id: UUID) -> None:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT status, previous_sha256
                    FROM rule_release_targets
                    WHERE release_id = :release_id AND prom_id = :prom_id
                    """
                ),
                {"release_id": release_id, "prom_id": prom_id},
            ).one()
        assert row.status == "PENDING"
        assert row.previous_sha256 == first_sha
        raise _Cut()

    release_service.before_apply = hook
    try:
        crashed = _publish(client, csrf, patched.json())
    finally:
        release_service.before_apply = None
    assert crashed.status_code == 500, crashed.text
    assert _file(root, prom_ids[0]) == kept
    assert release_service.reconcile_pending(engine, settings, probe) == 1
    with engine.connect() as conn:
        statuses = list(
            conn.execute(
                text(
                    """
                    SELECT status
                    FROM rule_release_targets t
                    JOIN rule_releases r ON r.id = t.release_id
                    WHERE r.rule_id = :rule_id
                    ORDER BY r.created_at
                    """
                ),
                {"rule_id": rule["id"]},
            ).scalars()
        )
    assert statuses == ["APPLIED", "FAILED"]
    assert _file(root, prom_ids[0]) == kept
    current = _reload_rule(client, csrf, rule["id"])
    assert current["applied_version_id"] == rule["draft_version_id"]
    again = _publish(client, csrf, current)
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "APPLIED"
    assert (
        hashlib.sha256(_file(root, prom_ids[0])).hexdigest()
        == again.json()["targets"][0]["artifact_sha256"]
    )
