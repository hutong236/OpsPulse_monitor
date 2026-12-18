"""Prometheus 接入：真实 PostgreSQL，外加一条真实 scrape。"""

from __future__ import annotations

import json
import shutil
import socket
import ssl
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.conftest import BACKEND
from tests.test_identity_security import ORIGIN, PASSWORD, reset_identity

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal
from app.domains.identity.service import bootstrap_admin
from app.domains.integration.adapter import FileAdapter
from app.domains.integration.policy import authorize_endpoint, authorize_instance, parse_cidrs
from app.domains.integration.probe import ProbeResponse, RealTlsProbe
from app.domains.integration.service import _finish_publish, create_target, publish_integration
from app.main import create_app

# conftest 里的 BACKEND 是 backend/。仓库根是它的父目录。
# parents[1] 会落到 checkout 的上一级；GitHub Actions 上那是
# /home/runner/work/OpsPulse_monitor，里面没有 deploy/。
REPO_ROOT = BACKEND.parent
SHA_FILE = REPO_ROOT / "deploy" / "prometheus" / "SHA256SUMS"
BIN_ROOT = Path("/tmp/opspulse-bin")
TEST_IP = "10.12.0.12"
PROM_PORT = 19090
ALT_PORT = 19091
EXPORTER_PORT = 19100


def _headers(csrf: str, version: int | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    return headers


def _settings(url: str, root: Path, *, ca_file: str = "", attempts: int = 2) -> Settings:
    return Settings(
        app_env="test",
        database_url=url,
        expose_docs=False,
        log_level="WARNING",
        prom_config_root=str(root),
        prom_allowlist=f"{TEST_IP}:{PROM_PORT},{TEST_IP}:{ALT_PORT}",
        prom_allow_cidrs=f"{TEST_IP}/32",
        prom_ca_file=ca_file,
        prom_verify_attempts=attempts,
        prom_verify_interval_seconds=0,
        prom_http_timeout_seconds=2,
    )


def _reset(url: str) -> None:
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    notification_windows,notification_stages,notification_observations,
                    channels,policy_versions,contacts,
                    alert_event_nodes, topology_nodes,
                    alert_rule_snapshots,
                    rule_release_targets,
                    rule_releases,
                    rule_targets,
                    rule_versions,
                    rules,
                    resource_health,
                    resource_targets,
                    resources,
                    config_fence_events,
                    prom_target_health,
                    prom_target_mappings,
                    prom_targets,
                    integration_checks,
                    cluster_config_state,
                    config_artifacts,
                    integration_scopes,
                    prom_clusters
                RESTART IDENTITY CASCADE
                """
            )
        )
    engine.dispose()
    reset_identity(url)


class ScriptedProbe:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.ambiguous = False

    def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
        del endpoint, ca_file, timeout
        if method == "POST" and path == "/-/reload":
            if self.ambiguous:
                return ProbeResponse(None, b"", "UPSTREAM_TIMEOUT", True)
            return ProbeResponse(200, b"", None, False)
        if path == "/-/healthy":
            return ProbeResponse(200, b"ok", None, False)
        if path.startswith("/api/v1/status/config"):
            text_value = _live_text(self.root)
            body = json.dumps({"status": "success", "data": {"yaml": text_value}}).encode()
            return ProbeResponse(200, body, None, False)
        if path.startswith("/api/v1/query"):
            import re

            instances = re.findall(r"platform_instance: (\S+)", _live_text(self.root))
            result = [{"metric": {"instance": item}, "value": [1, "1"]} for item in instances]
            body = json.dumps(
                {"status": "success", "data": {"resultType": "vector", "result": result}}
            ).encode()
            return ProbeResponse(200, body, None, False)
        return ProbeResponse(404, b"", "UPSTREAM_ERROR", False)


def _live_text(root: Path) -> str:
    matches = list(root.glob("clusters/*/live/prometheus.yml"))
    if not matches:
        return ""
    return matches[0].read_text(encoding="utf-8")


@pytest.fixture()
def prom(migrated_database_url: str, tmp_path: Path):
    _reset(migrated_database_url)
    settings = _settings(migrated_database_url, tmp_path)
    application = create_app(settings)
    probe = ScriptedProbe(tmp_path)
    application.state.probe = probe
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, settings, probe, tmp_path
    engine.dispose()


def _bootstrap(engine) -> None:
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=UUID("00000000-0000-4000-8000-000000000011"),
    )


def _login(client: TestClient, username: str):
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    assert csrf.status_code == 200, csrf.text
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _grant_prom_user(client: TestClient, csrf: str) -> str:
    scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": "lab", "name": "实验室"},
        headers=_headers(csrf),
    )
    assert scope.status_code == 201, scope.text
    scope_id = scope.json()["id"]
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "prom.ops",
            "name": "接入管理",
            "permission_codes": ["integration.manage", "release.manage"],
            "scope_ids": [scope_id],
        },
        headers=_headers(csrf),
    )
    assert role.status_code == 201, role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "prom.admin",
            "display_name": "接入管理员",
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    return scope_id


def _operator(client: TestClient, engine) -> tuple[dict, str]:
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    scope_id = _grant_prom_user(client, admin["csrf_token"])
    client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
    user = _login(client, "prom.admin")
    return user, scope_id


def _create_cluster(
    client: TestClient,
    csrf: str,
    scope_id: str,
    *,
    endpoint: str | None = None,
    interval: int = 15,
):
    body = {
        "scope_id": scope_id,
        "logical_source_id": "lab.prom",
        "name": "实验室集群",
        "query_endpoint": endpoint or f"https://{TEST_IP}:{PROM_PORT}",
        "credential_ref": "secret://prom/lab",
        "scrape_interval_seconds": interval,
    }
    return client.post("/api/v1/integrations/prometheus", json=body, headers=_headers(csrf))


def test_policy_rejects_plaintext_loopback_and_metadata() -> None:
    allow = frozenset({(TEST_IP, PROM_PORT)})
    cidrs = parse_cidrs(f"{TEST_IP}/32")
    with pytest.raises(AppError) as plain:
        authorize_endpoint(f"http://{TEST_IP}:{PROM_PORT}", allowlist=allow, cidrs=cidrs)
    assert plain.value.code == "ENDPOINT_REJECTED"
    with pytest.raises(AppError) as loop:
        authorize_endpoint(
            "https://127.0.0.1:9090/",
            allowlist=frozenset({("127.0.0.1", 9090)}),
            cidrs=parse_cidrs("127.0.0.1/32"),
        )
    assert loop.value.code == "ENDPOINT_REJECTED"
    with pytest.raises(AppError) as metadata:
        authorize_endpoint(
            "https://169.254.169.254/",
            allowlist=frozenset({("169.254.169.254", 443)}),
            cidrs=parse_cidrs("169.254.169.254/32"),
        )
    assert metadata.value.code == "ENDPOINT_REJECTED"
    with pytest.raises(AppError):
        authorize_instance("127.0.0.1:9100", cidrs=cidrs)
    allowed = authorize_endpoint(f"https://{TEST_IP}:{PROM_PORT}", allowlist=allow, cidrs=cidrs)
    assert allowed.pinned_ip == TEST_IP
    assert (
        authorize_instance(f"{TEST_IP}:{EXPORTER_PORT}", cidrs=cidrs)
        == f"{TEST_IP}:{EXPORTER_PORT}"
    )


def test_adapter_rejects_escape_and_keeps_previous(tmp_path: Path) -> None:
    adapter = FileAdapter(tmp_path)
    with pytest.raises(AppError) as escaped:
        adapter.resolve("../../etc/passwd")
    assert escaped.value.code == "PATH_REJECTED"
    with pytest.raises(AppError):
        adapter.resolve("/etc/passwd")
    outside = tmp_path.parent / "outside-prom"
    outside.mkdir(exist_ok=True)
    link = tmp_path / "escape"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(AppError):
        adapter.resolve("escape/prometheus.yml")
    cluster = UUID("00000000-0000-4000-8000-0000000000c1")
    first = b"global:\n  scrape_interval: 15s\n"
    with adapter.writer(cluster):
        assert adapter.write_revision(cluster, 1, first, 0) == 1
        previous = adapter.stage_live(cluster, first)
        adapter.write_active(cluster, {"revision": 1, "sha256": "a" * 64, "fence": 1})
    assert previous == b""
    with pytest.raises(AppError) as fence:
        with adapter.writer(cluster):
            adapter.write_revision(cluster, 2, b"nope\n", 0)
    assert fence.value.code == "FENCE_REJECTED"
    assert adapter.read_live(cluster) == first
    assert adapter.read_active(cluster)["revision"] == 1
    second = b"global:\n  scrape_interval: 5s\n"
    with adapter.writer(cluster):
        adapter.write_revision(cluster, 2, second, 1)
        previous_live = adapter.stage_live(cluster, second)
        adapter.restore_live(cluster, previous_live)
    assert adapter.read_live(cluster) == first
    assert (tmp_path / f"clusters/{cluster}/revisions/1/prometheus.yml").read_bytes() == first
    decoy = tmp_path / "decoy"
    decoy.write_bytes(b"nope")
    live_dir = tmp_path / "clusters" / str(cluster) / "live"
    planted = live_dir / ".prometheus.yml.tmp"
    planted.symlink_to(decoy)
    with adapter.writer(cluster):
        adapter.stage_live(cluster, b"safe\n")
    assert decoy.read_bytes() == b"nope"
    assert adapter.read_live(cluster) == b"safe\n"
    written = live_dir / "prometheus.yml"
    assert written.stat().st_mode & 0o777 == 0o644


def test_checksum_file_resolves_inside_repo() -> None:
    assert SHA_FILE.is_file()
    assert SHA_FILE.relative_to(REPO_ROOT) == Path("deploy/prometheus/SHA256SUMS")
    assert (REPO_ROOT / "backend" / "pyproject.toml").is_file()


def test_tls_is_not_disabled_in_source() -> None:
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (BACKEND / "app/domains/integration").glob("*.py")
    )
    assert "CERT_NONE" not in combined
    assert "verify=False" not in combined
    assert "check_hostname = False" not in combined


def test_plaintext_and_foreign_address_do_not_dial(prom) -> None:
    client, engine, _settings_obj, probe, _root = prom
    user, scope_id = _operator(client, engine)

    class Boom:
        def request(self, *args, **kwargs):
            raise AssertionError("不应发起连接")

    probe_holder = client.app.state
    probe_holder.probe = Boom()
    denied = _create_cluster(
        client,
        user["csrf_token"],
        scope_id,
        endpoint=f"http://{TEST_IP}:{PROM_PORT}",
    )
    assert denied.status_code == 422
    assert denied.json()["code"] == "ENDPOINT_REJECTED"
    foreign = _create_cluster(
        client,
        user["csrf_token"],
        scope_id,
        endpoint="https://192.0.2.1:9090",
    )
    assert foreign.status_code == 422
    assert foreign.json()["code"] == "ENDPOINT_REJECTED"
    probe_holder.probe = probe


def test_mapping_conflict_epoch_and_unknown_keep_previous(prom) -> None:
    client, engine, settings, probe, root = prom
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _create_cluster(client, csrf, scope_id)
    assert created.status_code == 201, created.text
    cluster = created.json()
    assert cluster["config_epoch"] == 1
    assert cluster["ready_epoch"] is None
    assert cluster["credential_ref"] == "secret://prom/lab"
    prom_id = cluster["id"]
    missing = client.post(
        "/api/v1/integrations/prometheus",
        json={
            "scope_id": scope_id,
            "logical_source_id": "lab.prom",
            "name": "重复",
            "query_endpoint": f"https://{TEST_IP}:{PROM_PORT}",
            "scrape_interval_seconds": 15,
        },
        headers=_headers(csrf),
    )
    assert missing.status_code == 409
    assert missing.json()["code"] == "SOURCE_CONFLICT"

    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
        headers=_headers(csrf),
    )
    assert target.status_code == 201, target.text
    duplicate = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
        headers=_headers(csrf),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "MAPPING_CONFLICT"
    assert duplicate.json()["details"]["job"] == "node"
    assert duplicate.json()["details"]["instance"] == f"{TEST_IP}:{EXPORTER_PORT}"

    current = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert current.status_code == 200
    mapping = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
        json={"map_label": "unassigned"},
        headers=_headers(csrf),
    )
    assert mapping.status_code == 201, mapping.text
    ready_epoch = mapping.json()["config_epoch"]
    checked = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/check",
        json={"expected_epoch": ready_epoch, "step": "connectivity"},
        headers=_headers(csrf),
    )
    assert checked.status_code == 200, checked.text
    assert checked.json()["ok"] is True
    view = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    published = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": ready_epoch, "expected_revision": 0},
        headers=_headers(csrf, view.json()["version"]),
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "READY"
    assert published.json()["ready_epoch"] == ready_epoch
    active = json.loads((root / "clusters" / prom_id / "active.json").read_text(encoding="utf-8"))
    assert active["revision"] == 1
    first_live = (root / "clusters" / prom_id / "live" / "prometheus.yml").read_bytes()

    probe.ambiguous = True
    again = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": ready_epoch, "expected_revision": 1},
        headers=_headers(csrf, published.json()["version"]),
    )
    assert again.status_code == 409, again.text
    assert again.json()["code"] == "UNKNOWN_BLOCKED"
    assert (root / "clusters" / prom_id / "live" / "prometheus.yml").read_bytes() == first_live
    assert json.loads((root / "clusters" / prom_id / "active.json").read_text())["revision"] == 1
    blocked = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert blocked.json()["status"] == "UNKNOWN"
    assert blocked.json()["ready_epoch"] is None
    assert blocked.json()["config_state"]["blocked"] is True
    third = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": blocked.json()["config_epoch"], "expected_revision": 1},
        headers=_headers(csrf, blocked.json()["version"]),
    )
    assert third.status_code == 409
    assert third.json()["code"] == "UNKNOWN_BLOCKED"
    assert (root / "clusters" / prom_id / "live" / "prometheus.yml").read_bytes() == first_live
    stale = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/check",
        json={"expected_epoch": ready_epoch, "step": "connectivity"},
        headers=_headers(csrf),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] in {"UNKNOWN_BLOCKED", "STALE_EPOCH"}
    del settings


def test_endpoint_change_invalidates_ready_and_stale_epoch_cannot_restore(prom) -> None:
    client, engine, _settings_obj, _probe, _root = prom
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _create_cluster(client, csrf, scope_id)
    assert created.status_code == 201, created.text
    prom_id = created.json()["id"]
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
        headers=_headers(csrf),
    )
    assert target.status_code == 201, target.text
    mapping = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
        json={"map_label": "node"},
        headers=_headers(csrf),
    )
    epoch = mapping.json()["config_epoch"]
    assert (
        client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/check",
            json={"expected_epoch": epoch, "step": "connectivity"},
            headers=_headers(csrf),
        ).status_code
        == 200
    )
    view = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    published = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": epoch, "expected_revision": 0},
        headers=_headers(csrf, view.json()["version"]),
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "READY"
    changed = client.patch(
        f"/api/v1/integrations/prometheus/{prom_id}",
        json={"query_endpoint": f"https://{TEST_IP}:{ALT_PORT}"},
        headers=_headers(csrf, published.json()["version"]),
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["config_epoch"] == epoch + 1
    assert changed.json()["ready_epoch"] is None
    assert changed.json()["status"] != "READY"
    stale = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/check",
        json={"expected_epoch": epoch, "step": "scrape_up"},
        headers=_headers(csrf),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "STALE_EPOCH"
    fresh = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert fresh.json()["ready_epoch"] is None
    assert fresh.json()["status"] != "READY"
    with engine.connect() as conn:
        status = conn.execute(
            text("SELECT status, ready_epoch, config_epoch FROM prom_clusters WHERE id = :id"),
            {"id": prom_id},
        ).one()
    assert status.status != "READY"
    assert status.ready_epoch is None
    assert status.config_epoch == epoch + 1


def test_scope_csrf_and_concurrent_mapping(prom) -> None:
    client, engine, settings, _probe, _root = prom
    _bootstrap(engine)
    root = _login(client, "root.admin")
    scope_id = _grant_prom_user(client, root["csrf_token"])
    _bootstrap_duty(client, engine, root["csrf_token"])
    client.post("/api/v1/auth/logout", headers=_headers(root["csrf_token"]))
    user = _login(client, "prom.admin")
    created = _create_cluster(client, user["csrf_token"], scope_id)
    assert created.status_code == 201, created.text
    prom_id = created.json()["id"]
    no_csrf = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
        headers=ORIGIN,
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["code"] == "CSRF_INVALID"
    client.post("/api/v1/auth/logout", headers=_headers(user["csrf_token"]))
    duty = _login(client, "duty.user")
    hidden = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert hidden.status_code == 404
    assert client.get("/api/v1/integrations/prometheus").status_code == 403
    client.post("/api/v1/auth/logout", headers=_headers(duty["csrf_token"]))

    admin = _login(client, "prom.admin")
    principal = Principal(
        user_id=UUID(admin["user_id"]),
        username="prom.admin",
        display_name=admin["display_name"],
        enabled=True,
        auth_epoch=admin["auth_epoch"],
        version=1,
        role_ids=(),
        role_codes=tuple(admin["role_codes"]),
        grant_pairs=frozenset(
            (item["permission"], UUID(item["scope_id"])) for item in admin["grants"]
        ),
        global_permissions=frozenset(admin["global_permissions"]),
        held_permission_codes=frozenset(
            {item["permission"] for item in admin["grants"]} | set(admin["global_permissions"])
        ),
        landing_route=admin["landing_route"],
    )
    outcomes: list[str] = []

    def once() -> None:
        local = create_engine(settings.database_url, poolclass=NullPool)
        try:
            create_target(
                local,
                settings,
                principal,
                prom_id=UUID(prom_id),
                scope_id=UUID(scope_id),
                job="node",
                instance=f"{TEST_IP}:{EXPORTER_PORT}",
                request_id=UUID("00000000-0000-4000-8000-0000000000aa"),
            )
            outcomes.append("ok")
        except AppError as exc:
            outcomes.append(exc.code)
        finally:
            local.dispose()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _item: once(), (1, 2)))
    assert outcomes.count("ok") == 1
    assert outcomes.count("MAPPING_CONFLICT") == 1


def test_concurrent_publish_does_not_rewind_fence(prom) -> None:
    client, engine, settings, _probe, root = prom
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _create_cluster(client, csrf, scope_id)
    assert created.status_code == 201, created.text
    prom_id = created.json()["id"]
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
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
    assert view.status_code == 200, view.text
    principal = _principal(user)
    outcomes: list[str] = []
    entered = threading.Event()
    release = threading.Event()

    class GatedProbe(ScriptedProbe):
        def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
            if method == "POST" and path == "/-/reload":
                entered.set()
                assert release.wait(timeout=5)
            return super().request(endpoint, method, path, ca_file=ca_file, timeout=timeout)

    gated = GatedProbe(root)

    def once(slot: int) -> None:
        local = create_engine(settings.database_url, poolclass=NullPool)
        try:
            publish_integration(
                local,
                settings,
                principal,
                gated,
                prom_id=UUID(prom_id),
                version=int(view.json()["version"]),
                expected_epoch=epoch,
                expected_revision=0,
                request_id=UUID(f"00000000-0000-4000-8000-0000000000b{slot}"),
            )
            outcomes.append("ok")
        except AppError as exc:
            outcomes.append(exc.code)
        finally:
            local.dispose()
            if slot == 2:
                release.set()

    def second() -> None:
        assert entered.wait(timeout=5)
        once(2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        leader = pool.submit(once, 1)
        follower = pool.submit(second)
        leader.result(timeout=10)
        follower.result(timeout=10)
    assert outcomes.count("ok") == 1
    assert outcomes.count("INVALID_STATE") + outcomes.count("VERSION_CONFLICT") == 1
    applied_id, revision, fence = _config_row(engine, prom_id)
    assert fence >= 1
    assert applied_id is not None
    _finish_publish(
        engine,
        principal,
        prom_id=UUID(prom_id),
        scope_id=UUID(scope_id),
        artifact_id=applied_id,
        epoch=epoch,
        baseline_fence=0,
        fence=0,
        digest="0" * 64,
        outcome="REJECTED",
        blocked=False,
        detail={"code": "FENCE_REJECTED"},
        instances=[],
        request_id=UUID("00000000-0000-4000-8000-0000000000c9"),
        revision=revision,
    )
    kept_id, kept_revision, kept_fence = _config_row(engine, prom_id)
    assert kept_fence == fence
    assert kept_id == applied_id
    assert kept_revision == revision
    fresh = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert fresh.json()["config_state"]["state"] == "SUCCEEDED"
    assert fresh.json()["config_state"]["blocked"] is False
    again = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": epoch, "expected_revision": revision},
        headers=_headers(csrf, fresh.json()["version"]),
    )
    assert again.status_code == 200, again.text
    assert again.json()["config_state"]["state"] == "SUCCEEDED"
    assert again.json()["config_state"]["fence"] > fence


def test_endpoint_failure_after_intent_releases_applying(prom) -> None:
    client, engine, settings, probe, _root = prom
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _create_cluster(client, csrf, scope_id)
    assert created.status_code == 201, created.text
    prom_id = created.json()["id"]
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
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
    assert (
        client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/check",
            json={"expected_epoch": epoch, "step": "connectivity"},
            headers=_headers(csrf),
        ).status_code
        == 200
    )
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE cluster_config_state SET state = 'APPLYING' WHERE prom_id = :id"),
            {"id": prom_id},
        )
    denied_patch = client.patch(
        f"/api/v1/integrations/prometheus/{prom_id}",
        json={"name": "发布中不能改"},
        headers=_headers(csrf, created.json()["version"]),
    )
    assert denied_patch.status_code == 409
    assert denied_patch.json()["code"] == "INVALID_STATE"
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE cluster_config_state SET state = 'IDLE' WHERE prom_id = :id"),
            {"id": prom_id},
        )
    view = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    blocked_settings = settings.model_copy(update={"prom_allowlist": ""})
    with pytest.raises(AppError) as refused:
        publish_integration(
            engine,
            blocked_settings,
            _principal(user),
            probe,
            prom_id=UUID(prom_id),
            version=int(view.json()["version"]),
            expected_epoch=epoch,
            expected_revision=0,
            request_id=UUID("00000000-0000-4000-8000-0000000000e1"),
        )
    assert refused.value.code == "ENDPOINT_REJECTED"
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT fence, state, blocked
                FROM cluster_config_state
                WHERE prom_id = :id
                """
            ),
            {"id": prom_id},
        ).one()
    assert row.state == "FAILED"
    assert row.blocked is False
    assert int(row.fence) == 0
    fresh = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert fresh.json()["config_state"]["state"] == "FAILED"
    again = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/publish",
        json={"expected_epoch": epoch, "expected_revision": 0},
        headers=_headers(csrf, fresh.json()["version"]),
    )
    assert again.status_code == 200, again.text
    assert again.json()["config_state"]["state"] == "SUCCEEDED"
    assert again.json()["config_state"]["fence"] >= 1


def test_publish_exception_does_not_stick_on_applying(prom) -> None:
    client, engine, settings, probe, root = prom
    user, scope_id = _operator(client, engine)
    csrf = user["csrf_token"]
    created = _create_cluster(client, csrf, scope_id)
    prom_id = created.json()["id"]
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
        headers=_headers(csrf),
    )
    mapping = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
        json={"map_label": "node"},
        headers=_headers(csrf),
    )
    epoch = mapping.json()["config_epoch"]
    assert (
        client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/check",
            json={"expected_epoch": epoch, "step": "connectivity"},
            headers=_headers(csrf),
        ).status_code
        == 200
    )
    view = client.get(f"/api/v1/integrations/prometheus/{prom_id}")

    class Boom(ScriptedProbe):
        def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
            if method == "POST" and path == "/-/reload":
                raise OSError("reload failed")
            return super().request(endpoint, method, path, ca_file=ca_file, timeout=timeout)

    probe_boom = Boom(root)
    with pytest.raises(OSError):
        publish_integration(
            engine,
            settings,
            _principal(user),
            probe_boom,
            prom_id=UUID(prom_id),
            version=int(view.json()["version"]),
            expected_epoch=epoch,
            expected_revision=0,
            request_id=UUID("00000000-0000-4000-8000-0000000000d1"),
        )
    with engine.connect() as conn:
        fence = conn.execute(
            text("SELECT fence, state FROM cluster_config_state WHERE prom_id = :id"),
            {"id": prom_id},
        ).one()
    assert fence.state == "UNKNOWN"
    assert int(fence.fence) >= 1
    blocked = client.get(f"/api/v1/integrations/prometheus/{prom_id}")
    assert blocked.json()["config_state"]["state"] == "UNKNOWN"
    assert blocked.json()["config_state"]["blocked"] is True
    assert blocked.json()["status"] == "UNKNOWN"


def _principal(user: dict) -> Principal:
    return Principal(
        user_id=UUID(user["user_id"]),
        username="prom.admin",
        display_name=user["display_name"],
        enabled=True,
        auth_epoch=user["auth_epoch"],
        version=1,
        role_ids=(),
        role_codes=tuple(user["role_codes"]),
        grant_pairs=frozenset(
            (item["permission"], UUID(item["scope_id"])) for item in user["grants"]
        ),
        global_permissions=frozenset(user["global_permissions"]),
        held_permission_codes=frozenset(
            {item["permission"] for item in user["grants"]} | set(user["global_permissions"])
        ),
        landing_route=user["landing_route"],
    )


def _config_row(engine, prom_id: str) -> tuple[UUID, int, int]:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT s.fence, s.state, s.applied_artifact_id, a.revision
                FROM cluster_config_state s
                LEFT JOIN config_artifacts a ON a.id = s.applied_artifact_id
                WHERE s.prom_id = :id
                """
            ),
            {"id": prom_id},
        ).one()
    assert row.state == "SUCCEEDED"
    assert row.applied_artifact_id is not None
    return row.applied_artifact_id, int(row.revision), int(row.fence)


def _bootstrap_duty(client: TestClient, engine, csrf: str) -> None:
    del engine
    role_page = client.get("/api/v1/admin/roles", params={"page_size": 100})
    duty_id = next(item["id"] for item in role_page.json()["items"] if item["code"] == "duty")
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "duty.user",
            "display_name": "值班员",
            "password": PASSWORD,
            "role_ids": [duty_id],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text


def test_tls_failure_is_rejected(prom, tmp_path: Path) -> None:
    client, engine, _settings_obj, _probe, _root = prom
    _ensure_alias()
    ca_dir = tmp_path / "ca"
    other = tmp_path / "other"
    _make_cert(ca_dir, TEST_IP)
    _make_cert(other, TEST_IP)
    port = 19191
    server = _serve_tls(other / "server.pem", other / "server.key", port)
    try:
        user, scope_id = _operator(client, engine)
        client.app.state.probe = RealTlsProbe()
        client.app.state.settings = _settings(
            _settings_obj.database_url or "",
            _root,
            ca_file=str(ca_dir / "ca.pem"),
        )
        denied = _create_cluster(
            client,
            user["csrf_token"],
            scope_id,
            endpoint=f"https://{TEST_IP}:{port}",
        )
        # 端口不在白名单时先被白名单拒绝。把这个端口加进允许列表再验证证书失败。
        if denied.json()["code"] == "ENDPOINT_REJECTED":
            client.app.state.settings = _settings(
                _settings_obj.database_url or "",
                _root,
                ca_file=str(ca_dir / "ca.pem"),
            )
            client.app.state.settings.prom_allowlist = f"{TEST_IP}:{port}"
            denied = _create_cluster(
                client,
                user["csrf_token"],
                scope_id,
                endpoint=f"https://{TEST_IP}:{port}",
            )
        assert denied.status_code == 422, denied.text
        assert denied.json()["code"] == "TLS_VERIFY_FAILED"
    finally:
        server.shutdown()
        client.app.state.probe = _probe
        client.app.state.settings = _settings_obj


def test_real_node_exporter_scrape_up(prom, tmp_path: Path) -> None:
    client, engine, _settings_obj, _probe, root = prom
    _ensure_alias()
    ca_dir = tmp_path / "tls"
    _make_cert(ca_dir, TEST_IP)
    prom_bin, exporter_bin = _binaries()
    data = tmp_path / "tsdb"
    data.mkdir()
    data_live = tmp_path / "tsdb-live"
    data_live.mkdir()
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
    settings = _settings(
        _settings_obj.database_url or "",
        root,
        ca_file=str(ca_dir / "ca.pem"),
        attempts=20,
    )
    settings.prom_verify_attempts = 40
    settings.prom_verify_interval_seconds = 0.5
    settings.prom_http_timeout_seconds = 3
    client.app.state.settings = settings
    client.app.state.probe = RealTlsProbe()
    try:
        _wait_tcp(TEST_IP, EXPORTER_PORT)
        _wait_https(TEST_IP, PROM_PORT, ca_dir / "ca.pem", "/-/healthy")
        user, scope_id = _operator(client, engine)
        csrf = user["csrf_token"]
        created = _create_cluster(client, csrf, scope_id, interval=1)
        assert created.status_code == 201, created.text
        prom_id = created.json()["id"]
        prometheus.terminate()
        prometheus.wait(timeout=10)
        live = root / "clusters" / prom_id / "live"
        live.mkdir(parents=True)
        (live / "prometheus.yml").write_text(
            bootstrap.read_text(encoding="utf-8"), encoding="utf-8"
        )
        prometheus = _spawn(
            [
                str(prom_bin),
                f"--config.file={live / 'prometheus.yml'}",
                f"--web.config.file={web}",
                "--web.enable-lifecycle",
                f"--web.listen-address={TEST_IP}:{PROM_PORT}",
                f"--storage.tsdb.path={data_live}",
            ],
            tmp_path / "prometheus-live.log",
        )
        _wait_https(TEST_IP, PROM_PORT, ca_dir / "ca.pem", "/-/healthy")
        target = client.post(
            f"/api/v1/integrations/prometheus/{prom_id}/targets",
            json={"scope_id": scope_id, "job": "node", "instance": f"{TEST_IP}:{EXPORTER_PORT}"},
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
        assert published.json()["status"] == "READY"
        ups = [
            item
            for item in published.json()["checks"]
            if item["step"] == "scrape_up" and item["ok"]
        ]
        assert ups
        assert ups[0]["detail"]["up"][f"{TEST_IP}:{EXPORTER_PORT}"] == "1"
        live_text = (live / "prometheus.yml").read_text(encoding="utf-8")
        assert "scheme: http" in live_text
        assert "platform_config_sha:" in live_text
    finally:
        for proc in (exporter, prometheus):
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
        client.app.state.probe = _probe
        client.app.state.settings = _settings_obj


def _ip_executable() -> str:
    found = shutil.which("ip")
    if found:
        return found
    for candidate in ("/usr/sbin/ip", "/sbin/ip"):
        if Path(candidate).is_file():
            return candidate
    raise RuntimeError("需要 iproute2 的 ip 命令才能配置 10.12.0.12")


def _ensure_alias() -> None:
    ip_bin = _ip_executable()
    shown = subprocess.run(
        [ip_bin, "-4", "addr", "show", "dev", "lo"], capture_output=True, text=True
    )
    if TEST_IP in shown.stdout:
        return
    # ubuntu-24.04 的 GitHub Actions 以 root 运行，第一条就能加上。
    # 非 root 的本机再用免密 sudo。10.12.0.12/32 不是 127.0.0.0/8。
    commands = (
        [ip_bin, "addr", "add", f"{TEST_IP}/32", "dev", "lo"],
        ["sudo", "-n", ip_bin, "addr", "add", f"{TEST_IP}/32", "dev", "lo"],
    )
    for command in commands:
        subprocess.run(command, check=False)
    shown = subprocess.run(
        [ip_bin, "-4", "addr", "show", "dev", "lo"], capture_output=True, text=True
    )
    if TEST_IP not in shown.stdout:
        raise RuntimeError("无法配置测试地址 10.12.0.12")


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


def _serve_tls(cert: Path, key: Path, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:  # noqa: N802
            body = b"ok"
            code = 302 if self.path == "/redirect" else 200
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "https://169.254.169.254/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            return

    httpd = ThreadingHTTPServer((TEST_IP, port), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _binaries() -> tuple[Path, Path]:
    prom = BIN_ROOT / "prometheus-2.55.1.linux-amd64" / "prometheus"
    exporter = BIN_ROOT / "node_exporter-1.8.2.linux-amd64" / "node_exporter"
    if prom.exists() and exporter.exists():
        return prom, exporter
    BIN_ROOT.mkdir(parents=True, exist_ok=True)
    if not SHA_FILE.is_file():
        raise FileNotFoundError(f"校验文件不在仓库根目录: {SHA_FILE}")
    sums = {
        line.split()[1]: line.split()[0]
        for line in SHA_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    _download(
        "https://github.com/prometheus/prometheus/releases/download/v2.55.1/prometheus-2.55.1.linux-amd64.tar.gz",
        sums["prometheus-2.55.1.linux-amd64.tar.gz"],
    )
    _download(
        "https://github.com/prometheus/node_exporter/releases/download/v1.8.2/node_exporter-1.8.2.linux-amd64.tar.gz",
        sums["node_exporter-1.8.2.linux-amd64.tar.gz"],
    )
    return prom, exporter


def _download(url: str, expected: str) -> None:
    name = url.rsplit("/", 1)[1]
    target = BIN_ROOT / name
    if not target.exists():
        subprocess.run(["curl", "-fsSL", "-o", str(target), url], check=True)
    check = subprocess.run(["sha256sum", str(target)], check=True, capture_output=True, text=True)
    digest = check.stdout.split()[0]
    if digest != expected:
        raise RuntimeError(f"{name} 校验失败")
    subprocess.run(["tar", "-xzf", str(target), "-C", str(BIN_ROOT)], check=True)


def _spawn(command: list[str], log_path: Path) -> subprocess.Popen[bytes]:
    handle = log_path.open("wb")
    return subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT)


def _wait_tcp(host: str, port: int) -> None:
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"{host}:{port} 未监听")


def _wait_https(host: str, port: int, ca_file: Path, path: str) -> None:
    deadline = time.time() + 20
    last = ""
    while time.time() < deadline:
        try:
            context = ssl.create_default_context(cafile=str(ca_file))
            with socket.create_connection((host, port), timeout=1) as raw:
                with context.wrap_socket(raw, server_hostname=host) as ssock:
                    request = (
                        f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n"
                    )
                    ssock.sendall(request.encode())
                    data = ssock.recv(128)
            if b" 200 " in data:
                return
            last = data.decode("utf-8", errors="replace")
        except OSError as exc:
            last = str(exc)
        time.sleep(0.3)
    raise RuntimeError(last)


def _tail(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-2000:]


def test_redirect_is_not_followed(prom) -> None:
    client, engine, settings_obj, probe, root = prom
    _ensure_alias()
    ca_dir = root / "redirect-ca"
    _make_cert(ca_dir, TEST_IP)
    server = _serve_redirect(ca_dir / "server.pem", ca_dir / "server.key", ALT_PORT)
    try:
        user, scope_id = _operator(client, engine)
        tuned = _settings(settings_obj.database_url or "", root, ca_file=str(ca_dir / "ca.pem"))
        client.app.state.settings = tuned
        client.app.state.probe = RealTlsProbe()
        denied = _create_cluster(
            client,
            user["csrf_token"],
            scope_id,
            endpoint=f"https://{TEST_IP}:{ALT_PORT}",
        )
        assert denied.status_code == 422, denied.text
        assert denied.json()["code"] == "ENDPOINT_REJECTED"
        assert denied.json()["details"]["errors"][0]["reason"] == "redirect"
    finally:
        server.shutdown()
        client.app.state.probe = probe
        client.app.state.settings = settings_obj


def _serve_redirect(cert: Path, key: Path, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:  # noqa: N802
            body = b""
            self.send_response(302)
            self.send_header("Location", "https://169.254.169.254/latest")
            self.send_header("Content-Length", "0")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            return

    httpd = ThreadingHTTPServer((TEST_IP, port), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
