"""规则草稿：真实 PostgreSQL，预览可注入探针。"""

from __future__ import annotations

import json
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from tests.conftest import run_alembic
from tests.test_identity_security import ORIGIN, PASSWORD, reset_identity
from tests.test_prometheus_integration import _binaries

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.service import bootstrap_admin
from app.domains.integration.probe import ProbeResponse
from app.domains.resource.templates import escape_label as resource_escape
from app.domains.rule.promql import validate_advanced_expr
from app.domains.rule.templates import (
    canonical_threshold,
    compile_draft,
    document_hash,
    escape_label,
    render_threshold,
)
from app.main import create_app

INSTANCE = "10.12.0.21:9100"
ENDPOINT = "https://10.12.0.12:19090"


def test_threshold_escapes_labels_and_rejects_bad_units() -> None:
    assert escape_label('a"b\\c\n') == resource_escape('a"b\\c\n')
    expr = render_threshold(
        "cpu",
        ">",
        "90",
        (("node", '10.1.1.1:9100" ,job="stolen'),),
    )
    assert 'job="stolen"' not in expr
    assert '\\"' in expr
    memory = render_threshold("memory", ">=", "10", (("node", INSTANCE),))
    assert memory == (
        "100 * (1 - ("
        f'node_memory_MemAvailable_bytes{{job="node",instance="{INSTANCE}"}} / '
        f'(node_memory_MemTotal_bytes{{job="node",instance="{INSTANCE}"}} > 0))) >= 10'
    )
    assert canonical_threshold("90.0") == "90"
    assert canonical_threshold("0.10") == "0.1"
    with pytest.raises(AppError) as high:
        canonical_threshold("101")
    assert high.value.details["errors"][0]["reason"] == "range"
    with pytest.raises(AppError) as duration:
        compile_draft(
            scope_id=UUID("00000000-0000-4000-8000-0000000000aa"),
            name="cpu",
            mode="THRESHOLD",
            metric="cpu",
            operator=">",
            threshold="90",
            expr=None,
            for_seconds=86401,
            severity="P2",
            labels={},
            annotations={},
            aggregation_label=None,
            enabled=True,
            resource_ids=[UUID("00000000-0000-4000-8000-0000000000bb")],
            target_prom_ids=[UUID("00000000-0000-4000-8000-0000000000cc")],
            pairs=(("node", INSTANCE),),
            promtool=None,
        )
    assert duration.value.details["errors"][0]["field"] == "for_seconds"
    with pytest.raises(AppError) as reserved:
        compile_draft(
            scope_id=UUID("00000000-0000-4000-8000-0000000000aa"),
            name="cpu",
            mode="THRESHOLD",
            metric="cpu",
            operator="==",
            threshold="1",
            expr=None,
            for_seconds=0,
            severity="P1",
            labels={"severity": "P1"},
            annotations={},
            aggregation_label=None,
            enabled=True,
            resource_ids=[UUID("00000000-0000-4000-8000-0000000000bb")],
            target_prom_ids=[UUID("00000000-0000-4000-8000-0000000000cc")],
            pairs=(("node", INSTANCE),),
            promtool=None,
        )
    assert reserved.value.details["errors"][0]["reason"] == "reserved"
    left = document_hash({"expr": "up == 1", "severity": "P3"})
    right = document_hash({"severity": "P3", "expr": "up == 1"})
    assert left == right
    with pytest.raises(AppError):
        validate_advanced_expr('up{job="a"', None)
    with pytest.raises(AppError) as wide:
        validate_advanced_expr("rate(up[2h]) > 1", None)
    assert wide.value.code == "QUERY_BUDGET"


def test_promtool_rejects_invalid_expr_and_accepts_comparison() -> None:
    prom, _exporter = _binaries()
    binary = str(prom.parent / "promtool")
    validate_advanced_expr("up == 1", binary)
    validate_advanced_expr(render_threshold("memory", ">", "80", (("node", INSTANCE),)), binary)
    with pytest.raises(AppError) as rejected:
        validate_advanced_expr("this is not promql", binary)
    assert rejected.value.code == "PROMQL_REJECTED"


def test_rule_migration_downgrades_to_eventization(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        permission = conn.execute(
            text("SELECT count(*) FROM permissions WHERE code = 'rule.promql'")
        ).scalar()
        granted = conn.execute(
            text(
                """
                SELECT count(*)
                FROM role_permissions rp
                JOIN permissions p ON p.id = rp.permission_id
                JOIN roles r ON r.id = rp.role_id
                WHERE p.code = 'rule.promql' AND r.code = 'admin'
                """
            )
        ).scalar()
    engine.dispose()
    assert version in (
        "0012_escalation",
        "0013_topology_graphs",
        "0014_audit_query_indexes",
        "0015_maintenance_windows",
        "0016_resource_groups",
        "0017_notification_routing",
        "0018_compound_rules",
        "0019_system_settings",
        "0020_feishu_channel",
        "0021_recipient_intake",
    )
    assert permission == 1
    assert granted == 1
    run_alembic(migrate_database_url, "downgrade", "0006_alert_eventization")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        }
        permission = conn.execute(
            text("SELECT count(*) FROM permissions WHERE code = 'rule.promql'")
        ).scalar()
    engine.dispose()
    assert version == "0006_alert_eventization"
    assert "rules" not in tables
    assert "rule_versions" not in tables
    assert "rule_targets" not in tables
    assert "rule_releases" not in tables
    assert "rule_release_targets" not in tables
    assert "alert_rule_snapshots" not in tables
    assert permission == 0
    run_alembic(migrate_database_url, "upgrade", "head")


class _Probe:
    def __init__(self, body: dict[str, object]) -> None:
        self.body = body
        self.calls: list[str] = []

    def request(self, endpoint, method: str, path: str, *, ca_file: str | None, timeout: float):
        del endpoint, method, ca_file, timeout
        self.calls.append(path)
        return ProbeResponse(200, json.dumps(self.body).encode(), None, False)


def _empty_vector() -> dict[str, object]:
    return {"status": "success", "data": {"resultType": "vector", "result": []}}


def _sample_vector() -> dict[str, object]:
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [
                {
                    "metric": {"job": "node", "instance": INSTANCE},
                    "value": [1766000000, "91.5"],
                }
            ],
        },
    }


@pytest.fixture()
def rules(migrated_database_url: str):
    reset_identity(migrated_database_url)
    settings = Settings(
        app_env="test",
        database_url=migrated_database_url,
        expose_docs=False,
        log_level="WARNING",
        prom_allowlist="10.12.0.12:19090",
        prom_allow_cidrs="10.12.0.12/32",
        prom_query_timeout_seconds=2,
    )
    application = create_app(settings)
    probe = _Probe(_empty_vector())
    application.state.probe = probe
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine, settings, probe
    engine.dispose()


def _headers(csrf: str, version: int | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    return headers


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


def _user(
    client: TestClient,
    engine,
    *,
    username: str,
    role_code: str,
    permissions: list[str],
    scope_code: str,
) -> tuple[dict[str, object], str]:
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=uuid4(),
    )
    admin = _login(client, "root.admin")
    csrf = str(admin["csrf_token"])
    scope = client.post(
        "/api/v1/admin/scopes",
        json={"code": scope_code, "name": scope_code},
        headers=_headers(csrf),
    )
    assert scope.status_code == 201, scope.text
    scope_id = scope.json()["id"]
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": role_code,
            "name": role_code,
            "permission_codes": permissions,
            "scope_ids": [scope_id],
        },
        headers=_headers(csrf),
    )
    assert role.status_code == 201, role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": username,
            "display_name": username,
            "password": PASSWORD,
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    return _login(client, username), scope_id


def _seed(engine, scope_id: str, source: str) -> tuple[str, str]:
    prom_id = uuid4()
    resource_id = uuid4()
    target_id = uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO prom_clusters (
                    id, logical_source_id, name, query_endpoint, adapter_type,
                    config_locator_ref, status, scrape_interval_seconds
                ) VALUES (
                    :id, :source, 'lab-prom', :endpoint, 'file',
                    'clusters/lab', 'REGISTERED', 60
                )
                """
            ),
            {"id": prom_id, "source": source, "endpoint": ENDPOINT},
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
                INSERT INTO resources (id, scope_id, name, type, environment)
                VALUES (:id, :scope, 'web', 'node', 'lab')
                """
            ),
            {"id": resource_id, "scope": scope_id},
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
    return str(prom_id), str(resource_id)


def _draft(scope_id: str, prom_id: str, resource_id: str, **overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "scope_id": scope_id,
        "name": "cpu-high",
        "target_prom_ids": [prom_id],
        "resource_ids": [resource_id],
        "mode": "THRESHOLD",
        "metric": "cpu",
        "operator": ">",
        "threshold": "90",
        "for_seconds": 60,
        "severity": "P1",
        "labels": {"team": "lab"},
        "annotations": {"summary": "CPU 高"},
        "enabled": True,
    }
    body.update(overrides)
    return body


def _applied(engine, rule_id: str) -> list[tuple[object, object]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT desired_version_id, applied_version_id
                FROM rule_targets
                WHERE rule_id = :id
                """
            ),
            {"id": rule_id},
        ).all()
    return [(row[0], row[1]) for row in rows]


def test_e2e01_preview_hash_severity_and_no_data(rules) -> None:
    client, engine, _settings, probe = rules
    user, scope_id = _user(
        client,
        engine,
        username="rule.admin",
        role_code="rule.ops",
        permissions=["rule.manage", "rule.promql"],
        scope_code="lab",
    )
    prom_id, resource_id = _seed(engine, scope_id, "lab.source")
    csrf = str(user["csrf_token"])
    created = client.post(
        "/api/v1/rules",
        json=_draft(scope_id, prom_id, resource_id),
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["severity"] == "P1"
    assert body["for_seconds"] == 60
    assert body["rendered_labels"]["severity"] == "P1"
    assert body["rendered_labels"]["platform_rule_id"] == body["id"]
    assert body["rendered_annotations"]["platform_rule_version"] == "1"
    assert "severity" not in body["labels"]
    assert body["stable_alertname"] == f"op_{body['id'].replace('-', '')}"
    assert body["expr"] == render_threshold("cpu", ">", "90", (("node", INSTANCE),))
    assert _applied(engine, body["id"]) == [(None, None)]
    first = client.post(
        "/api/v1/rules/preview",
        json=_draft(scope_id, prom_id, resource_id, rule_id=body["id"]),
        headers=_headers(csrf),
    )
    assert first.status_code == 200, first.text
    assert first.json()["sample_state"] == "NO_DATA"
    assert first.json()["samples"] == []
    assert any(item["code"] == "NO_DATA" for item in first.json()["warnings"])
    assert "0" not in [item.get("value") for item in first.json()["samples"]]
    assert first.json()["preview_hash"] == body["preview_hash"]
    assert probe.calls
    probe.body = _sample_vector()
    second = client.post(
        "/api/v1/rules/preview",
        json=_draft(scope_id, prom_id, resource_id),
        headers=_headers(csrf),
    )
    assert second.status_code == 200, second.text
    assert second.json()["sample_state"] == "OK"
    assert second.json()["samples"][0]["value"] == "91.5"
    assert second.json()["preview_hash"] == first.json()["preview_hash"]
    assert Decimal(second.json()["samples"][0]["value"]) > 90


def test_draft_edits_keep_applied_empty_and_versions_immutable(rules) -> None:
    client, engine, _settings, _probe = rules
    user, scope_id = _user(
        client,
        engine,
        username="rule.editor",
        role_code="rule.edit",
        permissions=["rule.manage", "rule.promql"],
        scope_code="lab",
    )
    prom_id, resource_id = _seed(engine, scope_id, "lab.edit")
    csrf = str(user["csrf_token"])
    created = client.post(
        "/api/v1/rules",
        json=_draft(scope_id, prom_id, resource_id),
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]
    original = created.json()["expr"]
    version_id = created.json()["draft_version_id"]
    missing = client.patch(
        f"/api/v1/rules/{rule_id}",
        json={"enabled": False},
        headers=_headers(csrf),
    )
    assert missing.status_code == 428
    conflict = client.patch(
        f"/api/v1/rules/{rule_id}",
        json={"enabled": False},
        headers=_headers(csrf, 9),
    )
    assert conflict.status_code == 409
    assert conflict.json()["details"]["current_version"] == 1
    patched = client.patch(
        f"/api/v1/rules/{rule_id}",
        json={"enabled": False, "threshold": "80"},
        headers=_headers(csrf, 1),
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["enabled"] is False
    assert patched.json()["latest_version"] == 2
    assert patched.json()["version"] == 2
    assert patched.json()["expr"] != original
    disabled = client.get("/api/v1/rules", params={"enabled": False, "search": "cpu"})
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["total"] == 1
    enabled = client.get("/api/v1/rules", params={"enabled": True})
    assert enabled.json()["total"] == 0
    assert _applied(engine, rule_id) == [(None, None)]
    history = client.get(f"/api/v1/rules/{rule_id}/versions")
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 2
    first = client.get(f"/api/v1/rules/{rule_id}/versions/{version_id}")
    assert first.status_code == 200, first.text
    assert first.json()["expr"] == original
    assert first.json()["enabled"] is True
    diff = client.get(
        f"/api/v1/rules/{rule_id}/diff",
        params={"left": version_id, "right": patched.json()["draft_version_id"]},
    )
    assert diff.status_code == 200, diff.text
    fields = {item["field"]: item for item in diff.json()["changes"]}
    assert fields["enabled"]["left"] == "true"
    assert fields["enabled"]["right"] == "false"
    assert fields["expr"]["left"] == original
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE rule_versions SET expr = 'up' WHERE id = :id"),
                {"id": version_id},
            )
    with engine.connect() as conn:
        stored = conn.execute(
            text("SELECT expr FROM rule_versions WHERE id = :id"),
            {"id": version_id},
        ).scalar_one()
    assert stored == original


def test_unauthorized_promql_is_forbidden_and_audited(rules) -> None:
    client, engine, _settings, probe = rules
    user, scope_id = _user(
        client,
        engine,
        username="rule.basic",
        role_code="rule.basic",
        permissions=["rule.manage"],
        scope_code="lab",
    )
    prom_id, resource_id = _seed(engine, scope_id, "lab.basic")
    csrf = str(user["csrf_token"])
    denied = client.post(
        "/api/v1/rules",
        json=_draft(
            scope_id,
            prom_id,
            resource_id,
            mode="PROMQL",
            metric=None,
            operator=None,
            threshold=None,
            expr="up == 1",
            resource_ids=[],
        ),
        headers=_headers(csrf),
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"
    assert probe.calls == []
    with engine.connect() as conn:
        rules_count = conn.execute(text("SELECT count(*) FROM rules")).scalar_one()
        audits = conn.execute(
            text(
                """
                SELECT count(*) FROM audit_logs
                WHERE action = 'rule.promql.denied' AND result = 'DENIED'
                """
            )
        ).scalar_one()
    assert rules_count == 0
    assert audits == 1
    allowed = client.post(
        "/api/v1/rules",
        json=_draft(scope_id, prom_id, resource_id),
        headers=_headers(csrf),
    )
    assert allowed.status_code == 201, allowed.text


def test_promql_syntax_error_does_not_write(rules) -> None:
    client, engine, settings, _probe = rules
    user, scope_id = _user(
        client,
        engine,
        username="rule.expr",
        role_code="rule.expr",
        permissions=["rule.manage", "rule.promql"],
        scope_code="lab",
    )
    prom_id, resource_id = _seed(engine, scope_id, "lab.expr")
    csrf = str(user["csrf_token"])
    rejected = client.post(
        "/api/v1/rules",
        json=_draft(
            scope_id,
            prom_id,
            resource_id,
            mode="PROMQL",
            metric=None,
            operator=None,
            threshold=None,
            expr='up{job="a"',
            resource_ids=[],
        ),
        headers=_headers(csrf),
    )
    assert rejected.status_code == 422
    assert rejected.json()["code"] == "PROMQL_REJECTED"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM rule_versions")).scalar_one() == 0
    prom, _exporter = _binaries()
    settings.promtool_path = str(prom.parent / "promtool")
    invalid = client.post(
        "/api/v1/rules",
        json=_draft(
            scope_id,
            prom_id,
            resource_id,
            mode="PROMQL",
            metric=None,
            operator=None,
            threshold=None,
            expr="this is not promql",
            resource_ids=[],
        ),
        headers=_headers(csrf),
    )
    assert invalid.status_code == 422, invalid.text
    assert invalid.json()["code"] == "PROMQL_REJECTED"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM rules")).scalar_one() == 0
    created = client.post(
        "/api/v1/rules",
        json=_draft(
            scope_id,
            prom_id,
            resource_id,
            mode="PROMQL",
            metric=None,
            operator=None,
            threshold=None,
            expr="up == 1",
            resource_ids=[],
        ),
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    assert created.json()["expr"] == "up == 1"
    assert _applied(engine, created.json()["id"]) == [(None, None)]


def test_scope_isolation_hides_other_rules_and_targets(rules) -> None:
    client, engine, _settings, probe = rules
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=uuid4(),
    )
    admin = _login(client, "root.admin")
    csrf = str(admin["csrf_token"])
    scopes = {}
    users = {}
    for code, username, permissions in (
        ("laba", "rule.a", ["rule.manage", "rule.promql"]),
        ("labb", "rule.b", ["rule.manage"]),
    ):
        scope = client.post(
            "/api/v1/admin/scopes",
            json={"code": code, "name": code},
            headers=_headers(csrf),
        )
        assert scope.status_code == 201, scope.text
        scopes[code] = scope.json()["id"]
        role = client.post(
            "/api/v1/admin/roles",
            json={
                "code": f"role.{code}",
                "name": code,
                "permission_codes": permissions,
                "scope_ids": [scopes[code]],
            },
            headers=_headers(csrf),
        )
        assert role.status_code == 201, role.text
        created = client.post(
            "/api/v1/admin/users",
            json={
                "username": username,
                "display_name": username,
                "password": PASSWORD,
                "role_ids": [role.json()["id"]],
            },
            headers=_headers(csrf),
        )
        assert created.status_code == 201, created.text
        users[code] = username
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    prom_b, resource_b = _seed(engine, scopes["labb"], "lab.b")
    user_b = _login(client, users["labb"])
    created = client.post(
        "/api/v1/rules",
        json=_draft(scopes["labb"], prom_b, resource_b, name="secret-rule"),
        headers=_headers(str(user_b["csrf_token"])),
    )
    assert created.status_code == 201, created.text
    client.post("/api/v1/auth/logout", headers=_headers(str(user_b["csrf_token"])))
    user_a = _login(client, users["laba"])
    hidden = client.get(f"/api/v1/rules/{created.json()['id']}")
    assert hidden.status_code == 404
    listed = client.get("/api/v1/rules", params={"scope_id": scopes["labb"]})
    assert listed.status_code == 403
    assert "secret-rule" not in listed.text
    own = client.get("/api/v1/rules")
    assert own.status_code == 200, own.text
    assert own.json()["items"] == []
    prom_a, resource_a = _seed(engine, scopes["laba"], "lab.a")
    leaked = client.post(
        "/api/v1/rules/preview",
        json=_draft(scopes["laba"], prom_b, resource_a),
        headers=_headers(str(user_a["csrf_token"])),
    )
    assert leaked.status_code == 422
    assert leaked.json()["code"] == "CROSS_SCOPE_ASSOCIATION" or any(
        item["reason"] == "not_in_scope" for item in leaked.json()["details"]["errors"]
    )
    assert "labb" not in leaked.text
    assert probe.calls == []
    preview = client.post(
        "/api/v1/rules/preview",
        json=_draft(scopes["laba"], prom_a, resource_a),
        headers=_headers(str(user_a["csrf_token"])),
    )
    assert preview.status_code == 200, preview.text
    assert len(probe.calls) == 1
