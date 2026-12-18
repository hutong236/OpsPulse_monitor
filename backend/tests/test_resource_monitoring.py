"""资源监控：真实 PostgreSQL，外加一条真实 Prometheus 查询。"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.test_identity_security import ORIGIN, PASSWORD, reset_identity
from tests.test_prometheus_integration import (
    EXPORTER_PORT,
    PROM_PORT,
    SHA_FILE,
    TEST_IP,
    _binaries,
    _create_cluster,
    _ensure_alias,
    _headers,
    _make_cert,
    _spawn,
    _tail,
    _wait_https,
    _wait_tcp,
)

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.service import bootstrap_admin
from app.domains.integration.policy import authorize_endpoint, parse_allowlist, parse_cidrs
from app.domains.integration.probe import ProbeResponse, RealTlsProbe
from app.domains.resource.health import MetricPoint, TargetObservation, project
from app.domains.resource.query import authorize_query
from app.domains.resource.repository import commit_projection, schedule, supersede_projection
from app.domains.resource.templates import (
    closed_point_count,
    escape_label,
    render_expr,
    validate_window,
)
from app.main import create_app

# 测试文件在 backend/tests/。parents[2] 才是仓库根。
# parents[1] 在 GitHub Actions 上是 checkout 的上一级，那里没有 deploy/。
REPO_ROOT = Path(__file__).resolve().parents[2]
INSTANCE = f"{TEST_IP}:{EXPORTER_PORT}"


def test_repository_root_matches_sha_file() -> None:
    assert REPO_ROOT == SHA_FILE.parents[2]
    assert (REPO_ROOT / "deploy" / "prometheus" / "SHA256SUMS").is_file()


def test_template_rejects_raw_promql_and_escapes_labels() -> None:
    expr = render_expr("up", "node", INSTANCE)
    assert expr == f'up{{job="node",instance="{INSTANCE}"}}'
    assert "stolen" not in expr
    escaped = escape_label('a"b\\c')
    assert escaped == 'a\\"b\\\\c'
    with pytest.raises(AppError) as rejected:
        render_expr('up{job="stolen"}', "node", INSTANCE)
    assert rejected.value.code == "TEMPLATE_REJECTED"


def test_closed_hour_range_stays_inside_budget() -> None:
    start = datetime(2026, 12, 17, tzinfo=UTC)
    window = validate_window("range", start, start + timedelta(seconds=3600), 15)
    assert window.step == 15
    assert closed_point_count(3600, 15) == 241
    with pytest.raises(AppError) as naive:
        validate_window(
            "range",
            datetime(2026, 12, 17),
            datetime(2026, 12, 17, 0, 15),
            15,
        )
    assert naive.value.code == "VALIDATION_ERROR"
    start = datetime(2026, 12, 17, tzinfo=UTC)
    with pytest.raises(AppError) as wide:
        validate_window("range", start, start + timedelta(hours=2), 15)
    assert wide.value.code == "QUERY_BUDGET"
    with pytest.raises(AppError) as tiny:
        validate_window("range", start, start + timedelta(minutes=15), 1)
    assert tiny.value.code == "QUERY_BUDGET"
    instant = validate_window("instant", None, None, None)
    assert instant.mode == "instant"


def test_empty_stale_and_down_are_not_normal() -> None:
    now = datetime(2026, 12, 17, tzinfo=UTC)
    down = _observation(up=_sample(0, "0", now, True), cpu=_sample(10, "10", now, True))
    empty = _observation()
    stale = _observation(
        up=_sample(1, "1", now, True),
        cpu=_sample(99, "99", now, False),
        memory=_sample(10, "10", now, True),
    )
    assert project(**_inputs([down], now)).status == "UNKNOWN"
    assert "up_down" in project(**_inputs([down], now)).reason["codes"]
    assert project(**_inputs([empty], now)).status == "UNKNOWN"
    stale_decision = project(**_inputs([stale], now, previous={"cpu": _good("3")}))
    assert stale_decision.status == "UNKNOWN"
    assert stale_decision.last_good_metrics["cpu"]["value"] == "3"
    assert stale_decision.metrics["cpu"]["fresh"] is False
    critical = _observation(
        up=_sample(1, "1", now, True),
        cpu=_sample(95, "95", now, True),
        memory=_sample(10, "10", now, True),
    )
    assert project(**_inputs([critical], now)).status == "CRITICAL"


def test_evidence_priority_and_manual_recovery() -> None:
    now = datetime(2026, 12, 17, tzinfo=UTC)
    healthy = _observation(
        up=_sample(1, "1", now, True),
        cpu=_sample(10, "10", now, True),
        memory=_sample(12, "12", now, True),
    )
    manual = [
        {
            "severity": "P1",
            "source_state": "ACTIVE",
            "source_type": "MANUAL",
            "lifecycle_status": "RECOVERED",
        }
    ]
    closed = [
        {
            "severity": "P1",
            "source_state": "ACTIVE",
            "source_type": "AUTO",
            "lifecycle_status": "CLOSED",
            "source_key": "prom",
            "identity_key": "k",
        }
    ]
    warning = [
        {
            "severity": "P4",
            "source_state": "ACTIVE",
            "source_type": "MANUAL",
            "lifecycle_status": "FIRING",
        }
    ]
    assert project(**_inputs([healthy], now, evidence=manual)).status == "NORMAL"
    assert project(**_inputs([healthy], now, evidence=closed)).status == "CRITICAL"
    assert project(**_inputs([healthy], now, evidence=warning)).status == "WARNING"
    failed = project(
        **_inputs(
            [_observation()],
            now,
            previous={"memory": _good("8")},
            error="UPSTREAM_ERROR",
        )
    )
    assert failed.status == "UNKNOWN"
    assert failed.last_good_metrics["memory"]["value"] == "8"
    assert failed.refresh_error_code == "UPSTREAM_ERROR"


def _sample(value: float, raw: str, observed: datetime, fresh: bool) -> MetricPoint:
    return MetricPoint(value, raw, observed, fresh)


def _observation(
    up: MetricPoint | None = None,
    cpu: MetricPoint | None = None,
    memory: MetricPoint | None = None,
) -> TargetObservation:
    return TargetObservation("node", INSTANCE, up, cpu, memory)


def _fresh_metrics() -> tuple[dict[str, dict[str, object]], datetime]:
    observed = datetime.now(UTC)
    stamp = observed.isoformat()
    metrics = {
        "cpu": {"value": "95", "observed_at": stamp, "fresh": True, "unit": "percent"},
        "memory": {"value": "10", "observed_at": stamp, "fresh": True, "unit": "percent"},
        "up": {"value": "1", "observed_at": stamp, "fresh": True, "unit": "up"},
    }
    return metrics, observed


def _good(value: str) -> dict[str, str]:
    return {"value": value, "observed_at": "2026-12-17T00:00:00+00:00", "unit": "percent"}


def _inputs(
    targets: list[TargetObservation],
    now: datetime,
    *,
    evidence: list[dict[str, str]] | None = None,
    previous: dict[str, dict[str, str]] | None = None,
    error: str | None = None,
) -> dict[str, object]:
    return {
        "enabled": True,
        "targets": targets,
        "evidence": evidence or [],
        "previous_last_good": previous or {},
        "refresh_error_code": error,
        "now": now,
    }


class RecordingProbe:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.query = _answers()
        self.gate: threading.Event | None = None
        self.release: threading.Event | None = None
        self.entered = threading.Event()

    def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
        del endpoint, method, ca_file, timeout
        self.calls.append(path)
        if path == "/-/healthy":
            return ProbeResponse(200, b"ok", None, False)
        if self.gate is not None and not self.entered.is_set():
            self.entered.set()
            assert self.release is not None
            assert self.release.wait(5)
        if path.startswith("/api/v1/query"):
            return self.query(path)
        return ProbeResponse(500, b"", "UPSTREAM_ERROR", False)


def _answers(
    *,
    up: str | None = "1",
    cpu: str | None = "10",
    memory: str | None = "20",
    stamp: float | None = None,
    extra_instance: str | None = None,
):
    def query(path: str) -> ProbeResponse:
        expr = unquote(parse_qs(urlsplit(path).query)["query"][0])
        job_match = re.search(r'job="([^"]*)"', expr)
        job = job_match.group(1) if job_match else "node"
        if expr.startswith("up{"):
            raw = up
        elif "node_cpu_seconds_total" in expr:
            raw = cpu
        elif "node_memory_" in expr:
            raw = memory
        else:
            return ProbeResponse(200, _empty(), None, False)
        result = []
        if raw is not None:
            result.append(_series(INSTANCE, raw, stamp, job))
        if extra_instance is not None:
            result.append(_series(extra_instance, "99", stamp, job))
        body = {"status": "success", "data": {"resultType": "vector", "result": result}}
        return ProbeResponse(200, json.dumps(body).encode(), None, False)

    return query


def _series(instance: str, raw: str, stamp: float | None, job: str = "node") -> dict[str, object]:
    return {
        "metric": {"job": job, "instance": instance},
        "value": [stamp if stamp is not None else time.time(), raw],
    }


def _empty() -> bytes:
    payload = {"status": "success", "data": {"resultType": "vector", "result": []}}
    return json.dumps(payload).encode()


def _settings(url: str, root: Path, *, concurrency: int = 4) -> Settings:
    return Settings(
        app_env="test",
        database_url=url,
        expose_docs=False,
        log_level="WARNING",
        prom_config_root=str(root),
        prom_allowlist=f"{TEST_IP}:{PROM_PORT}",
        prom_allow_cidrs=f"{TEST_IP}/32",
        prom_http_timeout_seconds=2,
        prom_query_timeout_seconds=2,
        prom_query_concurrency=concurrency,
        prom_verify_attempts=1,
        prom_verify_interval_seconds=0,
    )


@pytest.fixture()
def resources(migrated_database_url: str, tmp_path: Path):
    _reset(migrated_database_url)
    settings = _settings(migrated_database_url, tmp_path)
    application = create_app(settings)
    probe = RecordingProbe()
    application.state.probe = probe
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, settings, probe
    engine.dispose()


def _reset(url: str) -> None:
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    rule_targets, rule_versions, rules,
                    resource_health, resource_targets, resources,
                    config_fence_events, prom_target_health, prom_target_mappings,
                    prom_targets, integration_checks, cluster_config_state,
                    config_artifacts, integration_scopes, prom_clusters
                RESTART IDENTITY CASCADE
                """
            )
        )
    engine.dispose()
    reset_identity(url)


def _operator(client: TestClient, engine) -> tuple[dict[str, object], str]:
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=UUID("00000000-0000-4000-8000-000000000031"),
    )
    admin = _login(client, "root.admin")
    scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": "lab", "name": "实验室"},
        headers=_headers(str(admin["csrf_token"])),
    )
    assert scope.status_code == 201, scope.text
    scope_id = scope.json()["id"]
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "res.ops",
            "name": "资源管理",
            "permission_codes": [
                "integration.manage",
                "release.manage",
                "resource.read",
                "resource.manage",
            ],
            "scope_ids": [scope_id],
        },
        headers=_headers(str(admin["csrf_token"])),
    )
    assert role.status_code == 201, role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "res.admin",
            "display_name": "资源管理员",
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(str(admin["csrf_token"])),
    )
    assert created.status_code == 201, created.text
    client.post("/api/v1/auth/logout", headers=_headers(str(admin["csrf_token"])))
    return _login(client, "res.admin"), scope_id


def _reader(client: TestClient, admin_csrf: str, scope_id: str) -> dict[str, object]:
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "res.read",
            "name": "资源只读",
            "permission_codes": ["resource.read"],
            "scope_ids": [scope_id],
        },
        headers=_headers(admin_csrf),
    )
    assert role.status_code == 201, role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "res.reader",
            "display_name": "值班甲",
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(admin_csrf),
    )
    assert created.status_code == 201, created.text
    return created.json()


def _login(client: TestClient, username: str) -> dict[str, object]:
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    assert csrf.status_code == 200, csrf.text
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _cluster(
    client: TestClient,
    csrf: str,
    scope_id: str,
    *,
    source: str = "lab.prom",
    interval: int = 15,
) -> str:
    created = client.post(
        "/api/v1/integrations/prometheus",
        json={
            "scope_id": scope_id,
            "logical_source_id": source,
            "name": "实验室集群",
            "query_endpoint": f"https://{TEST_IP}:{PROM_PORT}",
            "credential_ref": "secret://prom/lab",
            "scrape_interval_seconds": interval,
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def _bind(client: TestClient, csrf: str, scope_id: str, prom_id: str, job: str) -> str:
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": job, "instance": INSTANCE},
        headers=_headers(csrf),
    )
    assert target.status_code == 201, target.text
    mapping = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
        json={"map_label": "node"},
        headers=_headers(csrf),
    )
    assert mapping.status_code == 201, mapping.text
    return str(target.json()["id"])


def _resource(
    client: TestClient,
    csrf: str,
    scope_id: str,
    target_id: str,
    *,
    name: str = "web-1",
    owner_id: str | None = None,
    environment: str = "lab",
    resource_type: str = "node",
    ip: str | None = "10.12.0.20",
) -> dict[str, object]:
    response = client.post(
        "/api/v1/resources",
        json={
            "scope_id": scope_id,
            "name": name,
            "type": resource_type,
            "ip": ip,
            "owner_id": owner_id,
            "environment": environment,
            "enabled": True,
            "target_id": target_id,
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_list_search_or_status_and_and_pagination(resources) -> None:
    client, engine, _settings_obj, _probe = resources
    user, scope_id = _operator(client, engine)
    client.post("/api/v1/auth/logout", headers=_headers(str(user["csrf_token"])))
    admin = _login(client, "root.admin")
    reader = _reader(client, str(admin["csrf_token"]), scope_id)
    other = client.post(
        "/api/v1/admin/users",
        json={
            "username": "owner.b",
            "display_name": "值班乙",
            "password": PASSWORD,
            "role_ids": [],
        },
        headers=_headers(str(admin["csrf_token"])),
    )
    assert other.status_code == 201, other.text
    client.post("/api/v1/auth/logout", headers=_headers(str(admin["csrf_token"])))
    user = _login(client, "res.admin")
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    first_target = _bind(client, csrf, scope_id, prom_id, "node")
    second_target = _bind(client, csrf, scope_id, prom_id, "db")
    web = _resource(
        client,
        csrf,
        scope_id,
        first_target,
        name="web-edge",
        owner_id=str(reader["id"]),
        ip="10.12.0.21",
    )
    db = _resource(
        client,
        csrf,
        scope_id,
        second_target,
        name="db-main",
        owner_id=str(other.json()["id"]),
        resource_type="database",
        ip="10.12.0.22",
    )
    with engine.begin() as conn:
        metrics, observed = _fresh_metrics()
        conn.execute(
            text(
                """
                UPDATE resource_health
                SET status = 'CRITICAL',
                    freshness = 'FRESH',
                    metrics_observed_at = :observed,
                    metrics = CAST(:metrics AS jsonb)
                WHERE resource_id = :id
                """
            ),
            {"id": db["id"], "observed": observed, "metrics": json.dumps(metrics)},
        )
        conn.execute(
            text("UPDATE resource_health SET status = 'UNKNOWN' WHERE resource_id = :id"),
            {"id": web["id"]},
        )
    by_owner = client.get("/api/v1/resources", params={"search": "值班甲", "sort": "name"})
    assert by_owner.status_code == 200, by_owner.text
    assert [item["name"] for item in by_owner.json()["items"]] == ["web-edge"]
    both = client.get("/api/v1/resources", params={"search": "值班", "sort": "name"})
    assert [item["name"] for item in both.json()["items"]] == ["db-main", "web-edge"]
    narrowed = client.get(
        "/api/v1/resources",
        params={"search": "值班", "status": "CRITICAL", "environment": "lab"},
    )
    assert [item["name"] for item in narrowed.json()["items"]] == ["db-main"]
    assert narrowed.json()["items"][0]["health"]["status"] == "CRITICAL"
    for index in range(25):
        target = _bind(client, csrf, scope_id, prom_id, f"job{index}")
        _resource(
            client,
            csrf,
            scope_id,
            target,
            name=f"page-{index:02d}",
            ip=None,
            owner_id=None,
        )
    page = client.get(
        "/api/v1/resources",
        params={"search": "page-", "page": 2, "page_size": 20, "sort": "name"},
    )
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["total"] == 25
    assert body["page"] == 2
    names = [item["name"] for item in body["items"]]
    assert names == [f"page-{index:02d}" for index in range(20, 25)]


def test_refresh_keeps_last_good_and_blocks_bad_samples(resources) -> None:
    client, _engine, settings_obj, probe = resources
    user, scope_id = _operator(client, _engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id)
    resource_id = created["id"]
    probe.query = _answers()
    refreshed = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["health"]["status"] == "NORMAL", refreshed.text
    assert refreshed.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    probe.query = _answers(up="0", cpu="10", memory="20")
    down = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert down.json()["health"]["status"] == "UNKNOWN"
    assert "up_down" in down.json()["health"]["reason"]["codes"]
    probe.query = _answers(cpu=None, memory=None, up=None)
    empty = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert empty.json()["health"]["status"] == "UNKNOWN"
    assert empty.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    probe.query = _answers(cpu="99", memory="10", up="1", stamp=time.time() - 10_000)
    stale = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert stale.json()["health"]["status"] == "UNKNOWN"
    assert stale.json()["health"]["metrics"]["cpu"]["fresh"] is False
    assert stale.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    probe.calls.clear()
    probe.query = lambda path: ProbeResponse(None, b"", "UPSTREAM_ERROR", True)
    failed = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert failed.status_code == 200, failed.text
    assert failed.json()["health"]["status"] == "UNKNOWN"
    assert failed.json()["health"]["refresh_error_code"] == "UPSTREAM_ERROR"
    assert failed.json()["health"]["last_good_metrics"]["memory"]["value"] == "20"
    listed = client.get("/api/v1/resources")
    assert listed.json()["items"][0]["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    settings_obj.prom_allowlist = ""
    client.app.state.settings = settings_obj
    probe.calls.clear()
    denied = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
    assert denied.status_code == 422, denied.text
    assert denied.json()["code"] == "ENDPOINT_REJECTED"
    assert all(not path.startswith("/api/v1/query") for path in probe.calls)
    again = client.get(f"/api/v1/resources/{resource_id}")
    assert again.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    assert again.json()["health"]["status"] == "UNKNOWN"


def test_promql_budget_and_cross_scope_are_rejected(resources) -> None:
    client, engine, _settings_obj, probe = resources
    user, scope_id = _operator(client, engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id)
    resource_id = created["id"]
    probe.calls.clear()
    injected = client.get(
        f"/api/v1/resources/{resource_id}/metrics",
        params={"metric": 'up{job="stolen"}', "expr": 'up{job="stolen"}'},
    )
    assert injected.status_code == 422, injected.text
    assert injected.json()["code"] == "TEMPLATE_REJECTED"
    assert probe.calls == []
    start = "2026-12-17T00:00:00Z"
    end = "2026-12-17T02:00:00Z"
    budget = client.get(
        f"/api/v1/resources/{resource_id}/metrics",
        params={"metric": "cpu", "mode": "range", "start": start, "end": end, "step": 15},
    )
    assert budget.status_code == 422, budget.text
    assert budget.json()["code"] == "QUERY_BUDGET"
    probe.query = _answers(extra_instance="10.12.0.12:1")
    series = client.get(f"/api/v1/resources/{resource_id}/metrics", params={"metric": "up"})
    assert series.status_code == 200, series.text
    labels = [item["labels"]["instance"] for item in series.json()["series"]]
    assert labels == [INSTANCE]
    assert "stolen" not in probe.calls[-1]
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    admin = _login(client, "root.admin")
    other_scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": "other", "name": "其他"},
        headers=_headers(str(admin["csrf_token"])),
    )
    assert other_scope.status_code == 201, other_scope.text
    other_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "other.ops",
            "name": "其他范围",
            "permission_codes": ["integration.manage", "resource.read", "resource.manage"],
            "scope_ids": [other_scope.json()["id"]],
        },
        headers=_headers(str(admin["csrf_token"])),
    )
    assert other_role.status_code == 201, other_role.text
    other_user = client.post(
        "/api/v1/admin/users",
        json={
            "username": "other.admin",
            "display_name": "其他管理员",
            "password": PASSWORD,
            "role_ids": [other_role.json()["id"]],
        },
        headers=_headers(str(admin["csrf_token"])),
    )
    assert other_user.status_code == 201, other_user.text
    client.post("/api/v1/auth/logout", headers=_headers(str(admin["csrf_token"])))
    outsider = _login(client, "other.admin")
    hidden = client.get(f"/api/v1/resources/{resource_id}")
    assert hidden.status_code == 404, hidden.text
    listed = client.get("/api/v1/resources")
    assert listed.json()["items"] == []
    forbidden = client.get("/api/v1/resources", params={"scope_id": scope_id})
    assert forbidden.status_code == 403, forbidden.text
    assert outsider["display_name"] == "其他管理员"


def test_projection_cas_does_not_regress(resources) -> None:
    client, engine, _settings_obj, _probe = resources
    user, scope_id = _operator(client, engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id)
    resource_id = UUID(created["id"])
    with engine.begin() as conn:
        first = schedule(conn, resource_id)
        second = schedule(conn, resource_id)
    assert first is not None and second is not None
    assert int(second["token"]) == int(first["token"]) + 1
    with engine.begin() as conn:
        older = commit_projection(
            conn,
            resource_id=resource_id,
            token=int(first["token"]),
            status="NORMAL",
            freshness="FRESH",
            reason={"codes": []},
            metrics={},
            last_good_metrics={"cpu": _good("1")},
            metrics_observed_at=None,
            refresh_error_code=None,
        )
        metrics, observed = _fresh_metrics()
        newer = commit_projection(
            conn,
            resource_id=resource_id,
            token=int(second["token"]),
            status="CRITICAL",
            freshness="FRESH",
            reason={"codes": ["threshold_critical"]},
            metrics=metrics,
            last_good_metrics={"cpu": _good("9")},
            metrics_observed_at=observed,
            refresh_error_code=None,
        )
        repeat = commit_projection(
            conn,
            resource_id=resource_id,
            token=int(second["token"]),
            status="NORMAL",
            freshness="FRESH",
            reason={"codes": []},
            metrics={},
            last_good_metrics={"cpu": _good("0")},
            metrics_observed_at=None,
            refresh_error_code=None,
        )
    assert older is False
    assert newer is True
    assert repeat is False
    current = client.get(f"/api/v1/resources/{resource_id}")
    assert current.json()["health"]["status"] == "CRITICAL"
    assert current.json()["health"]["last_good_metrics"]["cpu"]["value"] == "9"
    assert current.json()["health"]["projection_version"] == int(second["token"])


def test_query_concurrency_budget(resources) -> None:
    client, _engine, settings_obj, probe = resources
    settings_obj.prom_query_concurrency = 1
    client.app.state.settings = settings_obj
    user, scope_id = _operator(client, _engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id)
    probe.release = threading.Event()
    probe.gate = threading.Event()
    result: dict[str, object] = {}

    def first() -> None:
        response = client.post(
            f"/api/v1/resources/{created['id']}/refresh",
            headers=_headers(csrf),
        )
        result["status"] = response.status_code
        result["body"] = response.json()

    worker = threading.Thread(target=first)
    worker.start()
    assert probe.entered.wait(5)
    second = client.post(f"/api/v1/resources/{created['id']}/refresh", headers=_headers(csrf))
    assert second.status_code == 422, second.text
    assert second.json()["code"] == "QUERY_BUDGET"
    probe.release.set()
    worker.join(5)
    assert result["status"] == 200


def test_delete_rejects_active_evidence_and_patch_keeps_scope(resources) -> None:
    client, engine, _settings_obj, _probe = resources
    user, scope_id = _operator(client, engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id, name="before")
    patched = client.patch(
        f"/api/v1/resources/{created['id']}",
        json={"name": "after", "enabled": False},
        headers=_headers(csrf, int(created["version"])),
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "after"
    assert patched.json()["enabled"] is False
    assert patched.json()["scope_id"] == scope_id
    conflict = client.patch(
        f"/api/v1/resources/{created['id']}",
        json={"name": "stale"},
        headers=_headers(csrf, int(created["version"])),
    )
    assert conflict.status_code == 409, conflict.text
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE resource_health
                SET active_source_evidence = CAST(:evidence AS jsonb)
                WHERE resource_id = :id
                """
            ),
            {
                "id": created["id"],
                "evidence": json.dumps(
                    [{"source_state": "ACTIVE", "severity": "P2", "source_type": "AUTO"}]
                ),
            },
        )
    blocked = client.delete(
        f"/api/v1/resources/{created['id']}",
        headers=_headers(csrf, int(patched.json()["version"])),
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "ACTIVE_REFERENCE"
    detail = client.get(f"/api/v1/resources/{created['id']}")
    assert detail.json()["health"]["active_source_evidence"][0]["source_state"] == "ACTIVE"
    assert detail.json()["health"]["active_source_evidence"] == [{"source_state": "ACTIVE"}]


def test_read_path_ages_normal_into_unknown(resources) -> None:
    client, engine, _settings_obj, probe = resources
    user, scope_id = _operator(client, engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id, name="fresh-node")
    probe.query = _answers()
    refreshed = client.post(f"/api/v1/resources/{created['id']}/refresh", headers=_headers(csrf))
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["health"]["status"] == "NORMAL"
    old = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    with engine.begin() as conn:
        metrics = dict(
            conn.execute(
                text("SELECT metrics FROM resource_health WHERE resource_id = :id"),
                {"id": created["id"]},
            ).scalar_one()
        )
        for name in ("cpu", "memory", "up"):
            metrics[name]["observed_at"] = old
            metrics[name]["fresh"] = True
        conn.execute(
            text(
                """
                UPDATE resource_health
                SET metrics_observed_at = CAST(:old AS timestamptz),
                    metrics = CAST(:metrics AS jsonb)
                WHERE resource_id = :id
                """
            ),
            {"id": created["id"], "old": old, "metrics": json.dumps(metrics)},
        )
    detail = client.get(f"/api/v1/resources/{created['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["health"]["status"] == "UNKNOWN"
    assert detail.json()["health"]["freshness"] == "STALE"
    assert detail.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    assert detail.json()["health"]["metrics"]["cpu"]["fresh"] is False
    normal = client.get("/api/v1/resources", params={"status": "NORMAL", "search": "fresh-node"})
    assert normal.json()["items"] == []
    unknown = client.get("/api/v1/resources", params={"status": "UNKNOWN", "search": "fresh-node"})
    assert [item["id"] for item in unknown.json()["items"]] == [created["id"]]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE resource_health
                SET active_source_evidence = CAST(:evidence AS jsonb)
                WHERE resource_id = :id
                """
            ),
            {
                "id": created["id"],
                "evidence": json.dumps(
                    [
                        {
                            "severity": "P1",
                            "source_state": "ACTIVE",
                            "source_type": "AUTO",
                            "lifecycle_status": "CLOSED",
                            "source_key": "lab.prom",
                            "identity_key": "k",
                        }
                    ]
                ),
            },
        )
    kept = client.get(f"/api/v1/resources/{created['id']}")
    assert kept.json()["health"]["status"] == "CRITICAL"
    assert kept.json()["health"]["freshness"] == "STALE"


def test_inflight_refresh_loses_to_patch_and_delete(resources) -> None:
    client, _engine, _settings_obj, probe = resources
    user, scope_id = _operator(client, _engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    first = _bind(client, csrf, scope_id, prom_id, "node")
    second = _bind(client, csrf, scope_id, prom_id, "db")
    kept = _resource(client, csrf, scope_id, first, name="kept")
    removed = _resource(client, csrf, scope_id, second, name="removed")
    probe.query = _answers()
    for resource_id in (kept["id"], removed["id"]):
        warmed = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
        assert warmed.json()["health"]["status"] == "NORMAL", warmed.text
    probe.release = threading.Event()
    probe.entered = threading.Event()
    probe.gate = threading.Event()
    result: dict[str, object] = {}

    def refresh_kept() -> None:
        response = client.post(f"/api/v1/resources/{kept['id']}/refresh", headers=_headers(csrf))
        result["status"] = response.status_code
        result["body"] = response.json()

    worker = threading.Thread(target=refresh_kept)
    worker.start()
    assert probe.entered.wait(5)
    patched = client.patch(
        f"/api/v1/resources/{kept['id']}",
        json={"enabled": False},
        headers=_headers(csrf, int(kept["version"])),
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["health"]["status"] == "UNKNOWN"
    probe.release.set()
    worker.join(5)
    assert result["status"] == 200
    assert result["body"]["health"]["status"] == "UNKNOWN"
    current = client.get(f"/api/v1/resources/{kept['id']}")
    assert current.json()["enabled"] is False
    assert current.json()["health"]["status"] == "UNKNOWN"
    assert (
        current.json()["health"]["projection_version"]
        == (patched.json()["health"]["projection_version"])
    )
    assert current.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"

    probe.release = threading.Event()
    probe.entered = threading.Event()
    deleted_result: dict[str, object] = {}

    def refresh_removed() -> None:
        response = client.post(
            f"/api/v1/resources/{removed['id']}/refresh",
            headers=_headers(csrf),
        )
        deleted_result["status"] = response.status_code
        deleted_result["body"] = response.json()

    worker = threading.Thread(target=refresh_removed)
    worker.start()
    assert probe.entered.wait(5)
    with _engine.begin() as conn:
        before = conn.execute(
            text("SELECT projection_version FROM resource_health WHERE resource_id = :id"),
            {"id": removed["id"]},
        ).scalar_one()
    gone = client.delete(
        f"/api/v1/resources/{removed['id']}",
        headers=_headers(csrf, int(removed["version"])),
    )
    assert gone.status_code == 204, gone.text
    with _engine.begin() as conn:
        during = conn.execute(
            text("SELECT status, projection_version FROM resource_health WHERE resource_id = :id"),
            {"id": removed["id"]},
        ).one()
    probe.release.set()
    worker.join(5)
    with _engine.begin() as conn:
        after = conn.execute(
            text("SELECT status, projection_version FROM resource_health WHERE resource_id = :id"),
            {"id": removed["id"]},
        ).one()
    assert int(during[1]) > int(before)
    assert during[0] == "UNKNOWN"
    assert after[0] == "UNKNOWN"
    assert int(after[1]) == int(during[1])
    assert deleted_result["status"] == 404


def test_hour_range_returns_closed_interval(resources) -> None:
    client, _engine, _settings_obj, probe = resources
    user, scope_id = _operator(client, _engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    target_id = _bind(client, csrf, scope_id, prom_id, "node")
    created = _resource(client, csrf, scope_id, target_id)
    start = datetime(2026, 12, 17, tzinfo=UTC)
    points = [[(start + timedelta(seconds=15 * index)).timestamp(), "11"] for index in range(241)]

    def query(path: str) -> ProbeResponse:
        del path
        body = {
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [
                    {
                        "metric": {"job": "node", "instance": INSTANCE},
                        "values": points,
                    }
                ],
            },
        }
        return ProbeResponse(200, json.dumps(body).encode(), None, False)

    probe.query = query
    series = client.get(
        f"/api/v1/resources/{created['id']}/metrics",
        params={
            "metric": "cpu",
            "mode": "range",
            "start": "2026-12-17T00:00:00Z",
            "end": "2026-12-17T01:00:00Z",
            "step": 15,
        },
    )
    assert series.status_code == 200, series.text
    assert series.json()["error_code"] is None
    assert len(series.json()["series"][0]["points"]) == 241
    naive = client.get(
        f"/api/v1/resources/{created['id']}/metrics",
        params={
            "metric": "cpu",
            "mode": "range",
            "start": "2026-12-17T00:00:00",
            "end": "2026-12-17T00:15:00",
            "step": 15,
        },
    )
    assert naive.status_code == 422, naive.text
    assert naive.json()["code"] == "VALIDATION_ERROR"


def _wait_for_health_lock(url: str) -> None:
    deadline = time.time() + 2
    watcher = create_engine(url, poolclass=NullPool)
    last = ""
    try:
        while time.time() < deadline:
            with watcher.connect() as conn:
                waiting = conn.execute(
                    text(
                        """
                        SELECT count(*)
                        FROM pg_locks
                        WHERE NOT granted
                        """
                    )
                ).scalar_one()
                if int(waiting) > 0:
                    return
                last = str(
                    conn.execute(
                        text(
                            """
                            SELECT pid, wait_event_type, wait_event, left(query, 120)
                            FROM pg_stat_activity
                            WHERE datname = current_database()
                              AND pid <> pg_backend_pid()
                            """
                        )
                    ).all()
                )
            time.sleep(0.02)
    finally:
        watcher.dispose()
    raise AssertionError(last)


def _hold_health_lock(url: str, resource_id: str):
    held = create_engine(url, poolclass=NullPool)
    holder = held.connect()
    transaction = holder.begin()
    holder.execute(
        text(
            """
            SELECT r.id
            FROM resources r
            JOIN resource_health h ON h.resource_id = r.id
            WHERE r.id = :id
            FOR UPDATE OF r, h
            """
        ),
        {"id": resource_id},
    )
    return held, holder, transaction


def test_schedule_reads_snapshot_only_after_lock(resources) -> None:
    client, engine, settings_obj, probe = resources
    user, scope_id = _operator(client, engine)
    csrf = str(user["csrf_token"])
    prom_id = _cluster(client, csrf, scope_id)
    kept_target = _bind(client, csrf, scope_id, prom_id, "node")
    removed_target = _bind(client, csrf, scope_id, prom_id, "db")
    kept = _resource(client, csrf, scope_id, kept_target, name="kept-lock")
    removed = _resource(client, csrf, scope_id, removed_target, name="removed-lock")
    probe.query = _answers()
    for resource_id in (kept["id"], removed["id"]):
        warmed = client.post(f"/api/v1/resources/{resource_id}/refresh", headers=_headers(csrf))
        assert warmed.status_code == 200, warmed.text
        assert warmed.json()["health"]["status"] == "NORMAL"
    database_url = settings_obj.database_url or ""

    held, holder, transaction = _hold_health_lock(database_url, kept["id"])
    disabled: dict[str, object] = {}

    def refresh_kept() -> None:
        response = client.post(f"/api/v1/resources/{kept['id']}/refresh", headers=_headers(csrf))
        disabled["status"] = response.status_code
        disabled["body"] = response.json()

    worker = threading.Thread(target=refresh_kept)
    worker.start()
    try:
        _wait_for_health_lock(database_url)
        holder.execute(
            text("UPDATE resources SET enabled = false, updated_at = now() WHERE id = :id"),
            {"id": kept["id"]},
        )
        superseded = supersede_projection(holder, UUID(kept["id"]), code="disabled")
        assert superseded is not None
        transaction.commit()
    finally:
        holder.close()
        held.dispose()
    worker.join(5)
    assert disabled["status"] == 200
    body = disabled["body"]
    assert isinstance(body, dict)
    assert body["health"]["status"] == "UNKNOWN"
    assert body["enabled"] is False
    current = client.get(f"/api/v1/resources/{kept['id']}")
    assert current.json()["health"]["status"] == "UNKNOWN"
    assert current.json()["health"]["last_good_metrics"]["cpu"]["value"] == "10"
    assert current.json()["health"]["projection_version"] == superseded + 1

    held, holder, transaction = _hold_health_lock(database_url, removed["id"])
    deleted: dict[str, object] = {}

    def refresh_removed() -> None:
        response = client.post(
            f"/api/v1/resources/{removed['id']}/refresh",
            headers=_headers(csrf),
        )
        deleted["status"] = response.status_code

    worker = threading.Thread(target=refresh_removed)
    worker.start()
    try:
        _wait_for_health_lock(database_url)
        holder.execute(
            text(
                """
                UPDATE resources
                SET enabled = false, deleted_at = now(), updated_at = now()
                WHERE id = :id
                """
            ),
            {"id": removed["id"]},
        )
        deleted_version = supersede_projection(holder, UUID(removed["id"]), code="disabled")
        assert deleted_version is not None
        transaction.commit()
    finally:
        holder.close()
        held.dispose()
    worker.join(5)
    assert deleted["status"] == 404
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT status, projection_version
                FROM resource_health
                WHERE resource_id = :id
                """
            ),
            {"id": removed["id"]},
        ).one()
        audits = conn.execute(
            text(
                """
                SELECT count(*)
                FROM audit_logs
                WHERE object_id = :id
                  AND action = 'resource.refresh'
                  AND result = 'SUCCESS'
                  AND after->>'status' = 'NORMAL'
                  AND occurred_at > now() - interval '1 minute'
                """
            ),
            {"id": removed["id"]},
        ).scalar_one()
    assert row[0] == "UNKNOWN"
    assert int(row[1]) == deleted_version
    assert int(audits) == 1


def test_ssrf_helper_reuses_integration_policy() -> None:
    url = "postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432/opspulse"
    settings = _settings(url, Path("/tmp"))
    allowed = authorize_query(settings, f"https://{TEST_IP}:{PROM_PORT}")
    assert allowed.pinned_ip == TEST_IP
    with pytest.raises(AppError) as rejected:
        authorize_endpoint(
            "https://169.254.169.254/",
            allowlist=parse_allowlist("169.254.169.254:443"),
            cidrs=parse_cidrs("169.254.169.254/32"),
        )
    assert rejected.value.code == "ENDPOINT_REJECTED"


def test_e2e09_and_e2e07_real_prometheus_projection(resources, tmp_path: Path) -> None:
    client, _engine, settings_obj, _probe = resources
    assert SHA_FILE == REPO_ROOT / "deploy" / "prometheus" / "SHA256SUMS"
    _ensure_alias()
    ca_dir = tmp_path / "tls"
    _make_cert(ca_dir, TEST_IP)
    prom_bin, exporter_bin = _binaries()
    data = tmp_path / "tsdb"
    data.mkdir()
    bootstrap = tmp_path / "bootstrap.yml"
    bootstrap.write_text("global:\n  scrape_interval: 1s\nscrape_configs: []\n", encoding="utf-8")
    web = tmp_path / "web.yml"
    web.write_text(
        "tls_server_config:\n"
        f"  cert_file: {ca_dir / 'server.pem'}\n"
        f"  key_file: {ca_dir / 'server.key'}\n",
        encoding="utf-8",
    )
    exporter = _spawn(
        [str(exporter_bin), f"--web.listen-address={TEST_IP}:{EXPORTER_PORT}"],
        tmp_path / "exporter.log",
    )
    prometheus = _spawn(
        [
            str(prom_bin),
            f"--config.file={bootstrap}",
            f"--web.config.file={web}",
            "--web.enable-lifecycle",
            f"--web.listen-address={TEST_IP}:{PROM_PORT}",
            f"--storage.tsdb.path={data}",
        ],
        tmp_path / "prometheus.log",
    )
    settings = _settings(settings_obj.database_url or "", tmp_path, concurrency=2)
    settings.prom_ca_file = str(ca_dir / "ca.pem")
    settings.prom_query_timeout_seconds = 3
    settings.prom_http_timeout_seconds = 3
    settings.prom_verify_attempts = 40
    settings.prom_verify_interval_seconds = 0.5
    client.app.state.settings = settings
    client.app.state.probe = RealTlsProbe()
    try:
        _wait_tcp(TEST_IP, EXPORTER_PORT)
        _wait_https(TEST_IP, PROM_PORT, ca_dir / "ca.pem", "/-/healthy")
        user, scope_id = _operator(client, _engine)
        csrf = str(user["csrf_token"])
        created = _create_cluster(client, csrf, scope_id, interval=1)
        assert created.status_code == 201, created.text
        prom_id = created.json()["id"]
        prometheus.terminate()
        prometheus.wait(timeout=10)
        live = tmp_path / "clusters" / prom_id / "live"
        live.mkdir(parents=True)
        text_value = bootstrap.read_text(encoding="utf-8")
        (live / "prometheus.yml").write_text(text_value, encoding="utf-8")
        (tmp_path / "tsdb-live").mkdir()
        prometheus = _spawn(
            [
                str(prom_bin),
                f"--config.file={live / 'prometheus.yml'}",
                f"--web.config.file={web}",
                "--web.enable-lifecycle",
                f"--web.listen-address={TEST_IP}:{PROM_PORT}",
                f"--storage.tsdb.path={tmp_path / 'tsdb-live'}",
            ],
            tmp_path / "prometheus-live.log",
        )
        _wait_https(TEST_IP, PROM_PORT, ca_dir / "ca.pem", "/-/healthy")
        target = client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/targets",
            json={"scope_id": scope_id, "job": "node", "instance": INSTANCE},
            headers=_headers(csrf),
        )
        assert target.status_code == 201, target.text
        mapping = client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
            json={"map_label": "node"},
            headers=_headers(csrf),
        )
        assert mapping.status_code == 201, mapping.text
        epoch = mapping.json()["config_epoch"]
        checked = client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/check",
            json={"expected_epoch": epoch, "step": "connectivity"},
            headers=_headers(csrf),
        )
        assert checked.status_code == 200, checked.text
        view = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
        published = client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/publish",
            json={"expected_epoch": epoch, "expected_revision": 0},
            headers=_headers(csrf, view.json()["version"]),
        )
        assert published.status_code == 200, (
            published.text + "\n" + _tail(tmp_path / "prometheus-live.log")
        )
        resource = _resource(client, csrf, scope_id, target.json()["id"], name="node-a", ip=TEST_IP)
        sample = _wait_metric(client, resource["id"], "memory")
        direct = _direct_instant(
            settings,
            render_expr("memory", "node", INSTANCE),
            sample["points"][0]["timestamp"],
        )
        assert direct == sample["points"][0]["value"]
        up = _wait_metric(client, resource["id"], "up")
        assert up["points"][0]["value"] == "1"
        direct_up = _direct_instant(
            settings,
            render_expr("up", "node", INSTANCE),
            up["points"][0]["timestamp"],
        )
        assert direct_up == "1"
        refreshed = None
        deadline = time.time() + 40
        while time.time() < deadline:
            refreshed = client.post(
                f"/api/v1/resources/{resource['id']}/refresh",
                headers=_headers(csrf),
            )
            assert refreshed.status_code == 200, refreshed.text
            if refreshed.json()["health"]["status"] != "UNKNOWN":
                break
            time.sleep(1)
        assert refreshed is not None
        assert refreshed.json()["health"]["status"] in {"NORMAL", "WARNING", "CRITICAL"}
        listed = client.get("/api/v1/resources", params={"search": "node-a"})
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["id"] == resource["id"]
        assert listed.json()["items"][0]["health"]["status"] == refreshed.json()["health"]["status"]
        listed_version = listed.json()["items"][0]["health"]["projection_version"]
        refreshed_version = refreshed.json()["health"]["projection_version"]
        assert listed_version == refreshed_version
    finally:
        for proc in (exporter, prometheus):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except Exception:
                    proc.kill()
        client.app.state.probe = _probe
        client.app.state.settings = settings_obj


def _wait_metric(client: TestClient, resource_id: str, metric: str) -> dict[str, object]:
    deadline = time.time() + 40
    last = ""
    while time.time() < deadline:
        response = client.get(
            f"/api/v1/resources/{resource_id}/metrics",
            params={"metric": metric, "mode": "instant"},
        )
        last = response.text
        if response.status_code == 200 and response.json()["series"]:
            points = response.json()["series"][0]["points"]
            if points and points[0]["value"] not in {None, "NaN"}:
                return response.json()["series"][0]
        time.sleep(1)
    raise AssertionError(last)


def _direct_instant(settings: Settings, expr: str, timestamp: str) -> str:
    endpoint = authorize_query(settings, f"https://{TEST_IP}:{PROM_PORT}")
    path = "/api/v1/query?" + urlencode({"query": expr, "time": timestamp})
    response = RealTlsProbe().request(
        endpoint,
        "GET",
        path,
        ca_file=settings.prom_ca_file or None,
        timeout=3,
    )
    assert response.status == 200, response.error_code
    payload = json.loads(response.body)
    return str(payload["data"]["result"][0]["value"][1])
