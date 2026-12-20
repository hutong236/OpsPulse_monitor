"""真实 PostgreSQL 上的业务范围改名与停用/启用（PATCH /admin/scopes）。"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.test_identity_security import (
    _bootstrap,
    _headers,
    _login,
)
from tests.test_identity_security import identity as identity


def _create_scope(client: TestClient, csrf: str, code: str, name: str) -> dict:
    response = client.post(
        "/api/v1/admin/scopes",
        json={"code": code, "name": name},
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _patch(
    client: TestClient,
    csrf: str,
    scope_id: str,
    version: int | None,
    body: dict,
):
    return client.patch(
        f"/api/v1/admin/scopes/{scope_id}",
        json=body,
        headers=_headers(csrf, version=version),
    )


def _audit_rows(engine: Engine, scope_id: str | None, action: str, result: str) -> list[dict]:
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT action, object_type, object_id, result, "before", "after"
                FROM audit_logs
                WHERE action = :action
                  AND result = :result
                  AND (CAST(:object_id AS uuid) IS NULL OR object_id = CAST(:object_id AS uuid))
                ORDER BY occurred_at
                """
                ),
                {"action": action, "result": result, "object_id": scope_id},
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


def test_patch_scope_renames_and_writes_audit(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "billing", "计费系统")

    renamed = _patch(client, csrf, scope["id"], scope["version"], {"name": "计费中台"})
    assert renamed.status_code == 200, renamed.text
    body = renamed.json()
    assert body["name"] == "计费中台"
    assert body["code"] == "billing"
    assert body["enabled"] is True
    assert body["version"] == scope["version"] + 1

    rows = _audit_rows(engine, scope["id"], "scope.update", "SUCCESS")
    assert len(rows) == 1
    assert rows[0]["before"]["name"] == "计费系统"
    assert rows[0]["after"]["name"] == "计费中台"


def test_patch_scope_disable_then_enable(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "edge", "边缘平台")

    disabled = _patch(client, csrf, scope["id"], scope["version"], {"enabled": False})
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["enabled"] is False

    enabled = _patch(client, csrf, scope["id"], disabled.json()["version"], {"enabled": True})
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["enabled"] is True


def test_patch_scope_disable_blocked_while_role_referenced(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "core", "核心系统")
    role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "core.duty",
            "name": "核心值班",
            "permission_codes": ["alert.close"],
            "scope_ids": [scope["id"]],
        },
        headers=_headers(csrf),
    )
    assert role.status_code == 201, role.text

    blocked = _patch(client, csrf, scope["id"], scope["version"], {"enabled": False})
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "INVALID_STATE"
    assert blocked.json()["message"] == "范围仍被角色引用"


def test_patch_scope_rejects_quarantine_and_hides_it_from_list(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]

    with engine.connect() as conn:
        quarantine_id = str(
            conn.execute(text("SELECT id FROM scopes WHERE kind = 'QUARANTINE'")).scalar_one()
        )

    # 管理员持有 raw.unbound.read：列表可见隔离域，但 PATCH 仍被拒绝
    admin_page = client.get("/api/v1/admin/scopes", params={"page_size": 100})
    assert admin_page.status_code == 200, admin_page.text
    assert quarantine_id in {item["id"] for item in admin_page.json()["items"]}
    denied = _patch(client, csrf, quarantine_id, 1, {"name": "改名隔离域"})
    assert denied.status_code == 409, denied.text
    assert denied.json()["message"] == "隔离域不可修改"

    # 仅持有 role.manage、无 raw.unbound.read 的用户：列表不可见，PATCH 伪装 404
    manager_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "scope.manager",
            "name": "范围管理员",
            "permission_codes": ["role.manage"],
            "scope_ids": [],
        },
        headers=_headers(csrf),
    )
    assert manager_role.status_code == 201, manager_role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "scope.manager",
            "display_name": "范围管理员",
            "password": "Manager-Pass-9x",
            "role_ids": [manager_role.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    manager = _login(client, "scope.manager", "Manager-Pass-9x")
    assert manager.status_code == 200, manager.text

    manager_page = client.get("/api/v1/admin/scopes", params={"page_size": 100})
    assert manager_page.status_code == 200, manager_page.text
    assert quarantine_id not in {item["id"] for item in manager_page.json()["items"]}
    masked = _patch(client, manager.json()["csrf_token"], quarantine_id, 1, {"name": "越权改名"})
    assert masked.status_code == 404, masked.text


def test_patch_scope_version_conflict_returns_current_version(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "conflict", "冲突范围")

    first = _patch(client, csrf, scope["id"], scope["version"], {"name": "第一次改名"})
    assert first.status_code == 200, first.text

    stale = _patch(client, csrf, scope["id"], scope["version"], {"name": "过期改名"})
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "VERSION_CONFLICT"
    assert stale.json()["details"]["current_version"] == scope["version"] + 1


def test_patch_scope_requires_if_match(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "nomatch", "缺头范围")

    missing = _patch(client, csrf, scope["id"], None, {"name": "缺前置条件"})
    assert missing.status_code == 428, missing.text
    assert missing.json()["code"] == "PRECONDITION_REQUIRED"


def test_patch_scope_denied_without_role_manage(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "denied", "受限范围")

    viewer_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "scope.viewer",
            "name": "范围查看",
            "permission_codes": ["dashboard.read"],
            "scope_ids": [scope["id"]],
        },
        headers=_headers(csrf),
    )
    assert viewer_role.status_code == 201, viewer_role.text
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "scope.viewer",
            "display_name": "范围查看员",
            "password": "Viewer-Pass-9x",
            "role_ids": [viewer_role.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    viewer = _login(client, "scope.viewer", "Viewer-Pass-9x")
    assert viewer.status_code == 200, viewer.text

    forbidden = _patch(
        client,
        viewer.json()["csrf_token"],
        scope["id"],
        scope["version"],
        {"name": "越权改名"},
    )
    assert forbidden.status_code == 403, forbidden.text
    assert forbidden.json()["code"] == "FORBIDDEN"

    rows = _audit_rows(engine, None, "scope.update", "DENIED")
    assert len(rows) >= 1
