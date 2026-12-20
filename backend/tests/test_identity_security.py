"""真实 PostgreSQL 上的会话、CSRF 与成对授权。"""

from __future__ import annotations

import os
import subprocess
import sys
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.conftest import BACKEND

from app.core.config import Settings
from app.domains.identity.authz import Principal, allows
from app.domains.identity.passwords import hash_password, verify_password
from app.domains.identity.service import bootstrap_admin
from app.main import create_app

PASSWORD = "Horse-Battery-9"
ORIGIN = {"Origin": "http://testserver"}


def test_password_hash_is_argon2id_and_not_plaintext() -> None:
    stored = hash_password(PASSWORD)
    assert stored.startswith("$argon2id$")
    assert "m=19456" in stored
    assert PASSWORD not in stored
    assert verify_password(stored, PASSWORD)
    assert not verify_password(stored, "Horse-Battery-8")


def test_permission_pairs_do_not_cross_scopes() -> None:
    scope_a = UUID("00000000-0000-4000-8000-0000000000a1")
    scope_b = UUID("00000000-0000-4000-8000-0000000000b2")
    principal = Principal(
        user_id=uuid4(),
        username="paired",
        display_name="成对",
        enabled=True,
        auth_epoch=1,
        version=1,
        role_ids=(),
        role_codes=("close-a", "read-b"),
        grant_pairs=frozenset({("alert.close", scope_a), ("alert.read", scope_b)}),
        global_permissions=frozenset({"user.manage"}),
        held_permission_codes=frozenset({"alert.close", "alert.read", "user.manage"}),
        landing_route="/dashboard",
    )
    assert allows(principal, "alert.close", scope_a)
    assert not allows(principal, "alert.close", scope_b)
    assert allows(principal, "alert.read", scope_b)
    assert not allows(principal, "alert.read", scope_a)
    assert allows(principal, "user.manage", None)
    assert not allows(principal, "user.manage", scope_a)


def test_bootstrap_source_has_no_default_password() -> None:
    text_value = (BACKEND / "app/cli/bootstrap_admin.py").read_text(encoding="utf-8")
    assert "DEFAULT_PASSWORD" not in text_value
    assert "admin123" not in text_value
    assert "changeme" not in text_value


def reset_identity(url: str) -> None:
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                TRUNCATE TABLE
                    notification_windows,notification_stages,notification_observations,
                    channels,policy_versions,contacts,
                    topo_resources, topo_edges, topologies,
                    maintenance_silences, maintenance_windows,
                    resource_group_members, resource_groups,
                    notification_policies, policy_scope_versions,
                    alert_event_nodes, topology_nodes,
                    alert_rule_snapshots,
                    rule_release_targets,
                    rule_releases,
                    rule_targets,
                    rule_versions,
                    rules,
                    alert_notification_intents,
                    alert_notes,
                    aggregation_locks,
                    alert_raw_outcomes,
                    alert_timelines,
                    alert_event_members,
                    alert_events,
                    alert_identities,
                    raw_alerts,
                    webhook_test_receipts,
                    webhook_batches,
                    prom_am_bindings,
                    am_scopes,
                    am_clusters,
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
                    prom_clusters,
                    system_settings,
                    idempotency_keys,
                    audit_logs,
                    sessions,
                    user_roles,
                    users
                RESTART IDENTITY CASCADE
                """
            )
        )
        conn.execute(text("DELETE FROM role_scopes"))
        conn.execute(
            text(
                """
                DELETE FROM role_permissions
                WHERE role_id IN (SELECT id FROM roles WHERE NOT system)
                """
            )
        )
        conn.execute(text("DELETE FROM roles WHERE NOT system"))
        conn.execute(text("DELETE FROM scopes WHERE kind <> 'QUARANTINE'"))
    engine.dispose()


@pytest.fixture()
def identity(migrated_database_url: str):
    reset_identity(migrated_database_url)
    settings = Settings(
        app_env="test",
        database_url=migrated_database_url,
        expose_docs=False,
        log_level="WARNING",
    )
    application = create_app(settings)
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        yield client, engine
    engine.dispose()


def _bootstrap(engine) -> None:
    bootstrap_admin(
        engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=uuid4(),
    )


def _login(client: TestClient, username: str, password: str = PASSWORD):
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    assert csrf.status_code == 200, csrf.text
    token = csrf.json()["csrf_token"]
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={**ORIGIN, "X-CSRF-Token": token},
    )
    return response


def _headers(csrf: str, version: int | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    return headers


def _role_id(client: TestClient, code: str) -> str:
    page = client.get("/api/v1/admin/roles", params={"page_size": 100})
    assert page.status_code == 200, page.text
    for item in page.json()["items"]:
        if item["code"] == code:
            return item["id"]
    raise AssertionError(code)


def _create_scope(client: TestClient, csrf: str, code: str, name: str) -> dict:
    response = client.post(
        "/api/v1/admin/scopes",
        json={"code": code, "name": name},
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_scoped_role(
    client: TestClient,
    csrf: str,
    code: str,
    name: str,
    permission_codes: list[str],
    scope_ids: list[str],
) -> dict:
    response = client.post(
        "/api/v1/admin/roles",
        json={
            "code": code,
            "name": name,
            "permission_codes": permission_codes,
            "scope_ids": scope_ids,
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_scoped_user(client: TestClient, csrf: str, username: str, role_ids: list[str]) -> dict:
    response = client.post(
        "/api/v1/admin/users",
        json={
            "username": username,
            "display_name": username,
            "password": PASSWORD,
            "role_ids": role_ids,
        },
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()


_RESOURCE_BODY = {
    "name": "web-node-1",
    "type": "node",
    "ip": "10.20.0.10",
    "owner_id": None,
    "environment": "prod",
    "enabled": True,
    "target_id": None,
}


def _resource_body(scope_id: str) -> dict:
    return {"scope_id": scope_id, **_RESOURCE_BODY}


def test_login_cookie_csrf_and_missing_session(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json()["code"] == "AUTH_REQUIRED"
    assert missing.headers["x-request-id"] == missing.json()["request_id"]

    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    set_cookie = csrf.headers["set-cookie"]
    folded = set_cookie.lower()
    assert "opspulse_session=" in folded
    assert "httponly" in folded
    assert "samesite=lax" in folded
    assert "path=/" in folded
    assert "domain=" not in folded
    assert "secure" not in folded

    bad = client.post(
        "/api/v1/auth/login",
        json={"username": "root.admin", "password": "not-the-password"},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert bad.status_code == 401
    assert bad.json()["code"] == "INVALID_CREDENTIAL"
    unknown = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    unknown_login = client.post(
        "/api/v1/auth/login",
        json={"username": "nobody.user", "password": "not-the-password"},
        headers={**ORIGIN, "X-CSRF-Token": unknown.json()["csrf_token"]},
    )
    assert unknown_login.status_code == 401
    assert unknown_login.json()["message"] == bad.json()["message"]

    success = _login(client, "root.admin")
    assert success.status_code == 200, success.text
    body = success.json()
    assert body["role_codes"] == ["admin"]
    assert body["landing_route"] == "/settings/users"
    assert "user.manage" in body["global_permissions"]
    assert PASSWORD not in success.text
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user_id"] == body["user_id"]
    kept = client.post(
        f"/api/v1/admin/users/{body['user_id']}/disable",
        json={"reason": "最后一个管理员"},
        headers=_headers(me.json()["csrf_token"], version=1),
    )
    assert kept.status_code == 409


def test_csrf_accepts_same_origin_fetch_without_origin_header(identity) -> None:
    client, _engine = identity
    allowed = client.get("/api/v1/auth/csrf", headers={"Sec-Fetch-Site": "same-origin"})
    assert allowed.status_code == 200, allowed.text
    blocked = client.get("/api/v1/auth/csrf", headers={"Sec-Fetch-Site": "cross-site"})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "CSRF_INVALID"


def test_missing_and_wrong_csrf_are_rejected(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    success = _login(client, "root.admin")
    assert success.status_code == 200
    no_token = client.post("/api/v1/auth/logout", headers=ORIGIN)
    assert no_token.status_code == 403
    assert no_token.json()["code"] == "CSRF_INVALID"
    wrong = client.post(
        "/api/v1/auth/logout",
        headers={**ORIGIN, "X-CSRF-Token": "not-the-token"},
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "CSRF_INVALID"
    no_origin = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": success.json()["csrf_token"]},
    )
    assert no_origin.status_code == 403
    logged_out = client.post(
        "/api/v1/auth/logout",
        headers=_headers(success.json()["csrf_token"]),
    )
    assert logged_out.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_pairs_idor_auditor_and_epoch(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    assert admin.status_code == 200, admin.text
    csrf = admin.json()["csrf_token"]
    scope_a = client.post(
        "/api/v1/admin/scopes",
        json={"code": "scopea", "name": "范围A"},
        headers=_headers(csrf),
    )
    scope_b = client.post(
        "/api/v1/admin/scopes",
        json={"code": "scopeb", "name": "范围B"},
        headers=_headers(csrf),
    )
    assert scope_a.status_code == 201, scope_a.text
    assert scope_b.status_code == 201, scope_b.text
    close_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "close.a",
            "name": "关闭A",
            "permission_codes": ["alert.close"],
            "scope_ids": [scope_a.json()["id"]],
        },
        headers=_headers(csrf),
    )
    read_role = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "read.b",
            "name": "只读B",
            "permission_codes": ["alert.read"],
            "scope_ids": [scope_b.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert close_role.status_code == 201, close_role.text
    assert read_role.status_code == 201, read_role.text
    auditor_role = _role_id(client, "auditor")
    bound = client.put(
        f"/api/v1/admin/roles/{auditor_role}/scopes",
        json={"scope_ids": [scope_a.json()["id"]]},
        headers=_headers(csrf, version=1),
    )
    assert bound.status_code == 200, bound.text
    paired = client.post(
        "/api/v1/admin/users",
        json={
            "username": "paired.user",
            "display_name": "成对用户",
            "password": PASSWORD,
            "role_ids": [close_role.json()["id"], read_role.json()["id"]],
        },
        headers=_headers(csrf),
    )
    auditor = client.post(
        "/api/v1/admin/users",
        json={
            "username": "audit.only",
            "display_name": "审计员",
            "password": PASSWORD,
            "role_ids": [auditor_role],
        },
        headers=_headers(csrf),
    )
    duty_role = _role_id(client, "duty")
    duty = client.post(
        "/api/v1/admin/users",
        json={
            "username": "duty.user",
            "display_name": "值班员",
            "password": PASSWORD,
            "role_ids": [duty_role],
        },
        headers=_headers(csrf),
    )
    assert paired.status_code == 201, paired.text
    assert auditor.status_code == 201, auditor.text
    assert duty.status_code == 201, duty.text

    client.cookies.clear()
    paired_login = _login(client, "paired.user")
    assert paired_login.status_code == 200, paired_login.text
    grants = {(item["permission"], item["scope_id"]) for item in paired_login.json()["grants"]}
    assert grants == {
        ("alert.close", scope_a.json()["id"]),
        ("alert.read", scope_b.json()["id"]),
    }
    assert ("alert.close", scope_b.json()["id"]) not in grants

    client.cookies.clear()
    auditor_login = _login(client, "audit.only")
    assert auditor_login.status_code == 200, auditor_login.text
    assert auditor_login.json()["landing_route"] == "/settings/audit"
    assert auditor_login.json()["global_permissions"] == []
    forbidden = client.post(
        "/api/v1/admin/users",
        json={
            "username": "should.fail",
            "display_name": "不应创建",
            "password": PASSWORD,
            "role_ids": [],
        },
        headers=_headers(auditor_login.json()["csrf_token"]),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "FORBIDDEN"
    cross = client.get("/api/v1/admin/audit-logs", params={"scope_id": scope_b.json()["id"]})
    assert cross.status_code == 403
    visible = client.get("/api/v1/admin/audit-logs")
    assert visible.status_code == 200, visible.text
    assert all(item["scope_id"] in {None, scope_a.json()["id"]} for item in visible.json()["items"])
    with engine.connect() as conn:
        hidden = conn.execute(
            text("SELECT id FROM audit_logs WHERE scope_id = :scope_id LIMIT 1"),
            {"scope_id": scope_b.json()["id"]},
        ).scalar_one()
    missing = client.get(f"/api/v1/admin/audit-logs/{hidden}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"

    client.cookies.clear()
    duty_login = _login(client, "duty.user")
    duty_cookie = client.cookies.get("opspulse_session")
    assert duty_login.status_code == 200
    client.cookies.clear()
    admin_again = _login(client, "root.admin")
    disabled = client.post(
        f"/api/v1/admin/users/{duty.json()['id']}/disable",
        json={"reason": "测试禁用"},
        headers=_headers(admin_again.json()["csrf_token"], version=duty.json()["version"]),
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["enabled"] is False
    client.cookies.clear()
    client.cookies.set("opspulse_session", duty_cookie)
    revoked = client.get("/api/v1/auth/me")
    assert revoked.status_code == 401

    with engine.connect() as conn:
        stored = " ".join(
            conn.execute(
                text(
                    """
                    SELECT action || coalesce(before::text, '') || coalesce(after::text, '')
                    FROM audit_logs
                    """
                )
            ).scalars()
        )
    assert PASSWORD not in stored
    assert "password_hash" not in stored
    assert "user.disable" in stored or "user.create" in stored
    with pytest.raises(Exception, match="append-only"):
        with engine.begin() as conn:
            conn.execute(text("UPDATE audit_logs SET result = 'FAILURE'"))


def test_role_separation_conflict_and_idempotency(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    duty_role = _role_id(client, "duty")
    auditor_role = _role_id(client, "auditor")
    mixed = client.post(
        "/api/v1/admin/users",
        json={
            "username": "mixed.user",
            "display_name": "混合",
            "password": PASSWORD,
            "role_ids": [duty_role, auditor_role],
        },
        headers=_headers(csrf),
    )
    assert mixed.status_code == 409
    assert mixed.json()["code"] == "INVALID_STATE"

    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "plain.user",
            "display_name": "普通",
            "password": PASSWORD,
            "role_ids": [duty_role],
        },
        headers={**_headers(csrf), "Idempotency-Key": "create-plain-1"},
    )
    replay = client.post(
        "/api/v1/admin/users",
        json={
            "username": "plain.user",
            "display_name": "普通",
            "password": PASSWORD,
            "role_ids": [duty_role],
        },
        headers={**_headers(csrf), "Idempotency-Key": "create-plain-1"},
    )
    assert created.status_code == 201, created.text
    assert replay.status_code == 201
    assert replay.json()["id"] == created.json()["id"]
    conflict = client.post(
        "/api/v1/admin/users",
        json={
            "username": "plain.user",
            "display_name": "另一个名字",
            "password": PASSWORD,
            "role_ids": [duty_role],
        },
        headers={**_headers(csrf), "Idempotency-Key": "create-plain-1"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    stale = client.patch(
        f"/api/v1/admin/users/{created.json()['id']}",
        json={"display_name": "已改"},
        headers=_headers(csrf, version=99),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"
    assert stale.json()["details"]["current_version"] == created.json()["version"]
    missing_version = client.patch(
        f"/api/v1/admin/users/{created.json()['id']}",
        json={"display_name": "无版本"},
        headers=_headers(csrf),
    )
    assert missing_version.status_code == 428
    assert missing_version.json()["code"] == "PRECONDITION_REQUIRED"

    narrow = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "narrow.admin",
            "name": "窄管理员",
            "permission_codes": ["user.manage", "role.manage"],
            "scope_ids": [],
        },
        headers=_headers(csrf),
    )
    assert narrow.status_code == 201, narrow.text
    account = client.post(
        "/api/v1/admin/users",
        json={
            "username": "narrow.user",
            "display_name": "窄用户",
            "password": PASSWORD,
            "role_ids": [narrow.json()["id"]],
        },
        headers=_headers(csrf),
    )
    assert account.status_code == 201, account.text
    client.cookies.clear()
    narrowed = _login(client, "narrow.user")
    denied = client.post(
        "/api/v1/admin/roles",
        json={
            "code": "escalate",
            "name": "越权",
            "permission_codes": ["alert.close"],
            "scope_ids": [],
        },
        headers=_headers(narrowed.json()["csrf_token"]),
    )
    assert denied.status_code == 403


def test_password_change_revokes_existing_session(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    duty_role = _role_id(client, "duty")
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "rotate.user",
            "display_name": "轮换",
            "password": PASSWORD,
            "role_ids": [duty_role],
        },
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    _login(client, "rotate.user")
    saved = client.cookies.get("opspulse_session")
    client.cookies.clear()
    admin_again = _login(client, "root.admin")
    changed = client.post(
        f"/api/v1/admin/users/{created.json()['id']}/password",
        json={"password": "Horse-Battery-8"},
        headers=_headers(admin_again.json()["csrf_token"], version=created.json()["version"]),
    )
    assert changed.status_code == 200, changed.text
    assert "Horse-Battery-8" not in changed.text
    client.cookies.clear()
    client.cookies.set("opspulse_session", saved)
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()
    rebound = _login(client, "rotate.user", "Horse-Battery-8")
    assert rebound.status_code == 200


def test_login_failure_is_rate_limited(identity) -> None:
    client, _engine = identity
    for _ in range(5):
        csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "missing.user", "password": "not-the-password"},
            headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
        )
        assert response.status_code == 401
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    limited = client.post(
        "/api/v1/auth/login",
        json={"username": "missing.user", "password": "not-the-password"},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert limited.status_code == 429
    assert limited.json()["code"] == "RATE_LIMITED"
    assert limited.headers["retry-after"]


def test_production_cookie_uses_host_prefix(migrated_database_url: str) -> None:
    reset_identity(migrated_database_url)
    settings = Settings(
        app_env="prod",
        database_url=migrated_database_url,
        expose_docs=False,
        log_level="WARNING",
    )
    application = create_app(settings)
    with TestClient(application) as client:
        response = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    folded = response.headers["set-cookie"].lower()
    assert response.status_code == 200, response.text
    assert "__host-opspulse=" in folded
    assert "secure" in folded
    assert "httponly" in folded
    assert "domain=" not in folded


def test_bootstrap_cli_refuses_missing_and_weak_passwords(migrated_database_url: str) -> None:
    reset_identity(migrated_database_url)
    env = os.environ.copy()
    env["OPSPULSE_DATABASE_URL"] = migrated_database_url
    env["OPSPULSE_APP_ENV"] = "test"
    env["PYTHONPATH"] = str(BACKEND)
    env.pop("OPSPULSE_BOOTSTRAP_PASSWORD", None)
    missing = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.bootstrap_admin",
            "--username",
            "root.admin",
            "--display-name",
            "测试管理员",
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert missing.returncode == 2
    assert "默认" not in missing.stderr
    env["OPSPULSE_BOOTSTRAP_PASSWORD"] = "password"
    weak = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.bootstrap_admin",
            "--username",
            "root.admin",
            "--display-name",
            "测试管理员",
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert weak.returncode == 2
    assert PASSWORD not in weak.stderr
    env["OPSPULSE_BOOTSTRAP_PASSWORD"] = PASSWORD
    created = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.bootstrap_admin",
            "--username",
            "root.admin",
            "--display-name",
            "测试管理员",
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert created.returncode == 0, created.stderr
    assert "user_id=" in created.stdout
    assert PASSWORD not in created.stdout + created.stderr
    again = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.bootstrap_admin",
            "--username",
            "root.admin",
            "--display-name",
            "测试管理员",
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert again.returncode == 3
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT password_hash FROM users")).scalar_one()
    engine.dispose()
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored
    assert verify_password(stored, PASSWORD)


def test_manager_cannot_write(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    manager_role = _role_id(client, "manager")
    created = client.post(
        "/api/v1/admin/users",
        json={
            "username": "manager.user",
            "display_name": "管理层",
            "password": PASSWORD,
            "role_ids": [manager_role],
        },
        headers=_headers(admin.json()["csrf_token"]),
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    manager = _login(client, "manager.user")
    assert manager.json()["landing_route"] == "/dashboard"
    assert manager.json()["grants"] == []
    assert "alert.close" not in manager.json()["global_permissions"]
    denied = client.post(
        "/api/v1/admin/scopes",
        json={"code": "nope", "name": "不行"},
        headers=_headers(manager.json()["csrf_token"]),
    )
    assert denied.status_code == 403


def test_business_scopes_login_and_me_consistent(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    assert admin.json()["business_scopes"] == []
    prod = _create_scope(client, csrf, "order-prod", "订单系统")
    staging = _create_scope(client, csrf, "order-test", "订单系统")
    pay = _create_scope(client, csrf, "pay-prod", "支付系统")
    read_role = _create_scoped_role(
        client,
        csrf,
        "view.orders",
        "订单只读",
        ["dashboard.read"],
        [prod["id"], staging["id"]],
    )
    write_role = _create_scoped_role(
        client, csrf, "ops.pay", "支付运维", ["resource.manage"], [pay["id"]]
    )
    _create_scoped_user(client, csrf, "scope.viewer", [read_role["id"], write_role["id"]])
    client.cookies.clear()

    login = _login(client, "scope.viewer")
    assert login.status_code == 200, login.text
    scopes = login.json()["business_scopes"]
    assert [item["code"] for item in scopes] == ["order-prod", "order-test", "pay-prod"]
    assert {item["id"] for item in scopes} == {prod["id"], staging["id"], pay["id"]}
    assert {item["name"] for item in scopes} == {"订单系统", "支付系统"}
    assert all(item.keys() == {"id", "code", "name"} for item in scopes)

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["business_scopes"] == scopes


def test_business_scopes_excludes_disabled_quarantine_and_tracks_changes(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "order-prod", "订单系统")
    role = _create_scoped_role(
        client, csrf, "view.orders", "订单只读", ["dashboard.read"], [scope["id"]]
    )
    _create_scoped_user(client, csrf, "scope.viewer", [role["id"]])

    def login_viewer():
        client.cookies.clear()
        response = _login(client, "scope.viewer")
        assert response.status_code == 200, response.text
        return response.json()

    assert login_viewer()["business_scopes"] == [
        {"id": scope["id"], "code": "order-prod", "name": "订单系统"}
    ]

    # 隔离域即使被绑到角色也不进入目录
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO role_scopes (role_id, scope_id)
                SELECT :role_id, id FROM scopes WHERE kind = 'QUARANTINE'
                """
            ),
            {"role_id": role["id"]},
        )
    assert login_viewer()["business_scopes"] == [
        {"id": scope["id"], "code": "order-prod", "name": "订单系统"}
    ]

    # 禁用后不再出现在目录
    with engine.begin() as conn:
        conn.execute(text("UPDATE scopes SET enabled = false WHERE code = 'order-prod'"))
    assert login_viewer()["business_scopes"] == []

    # 重新启用并改名后反映新名称
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE scopes SET enabled = true, name = '订单中台' WHERE code = 'order-prod'")
        )
    assert login_viewer()["business_scopes"] == [
        {"id": scope["id"], "code": "order-prod", "name": "订单中台"}
    ]

    # 角色收回范围授权后重新登录不再返回，grants 同步收紧
    client.cookies.clear()
    admin_again = _login(client, "root.admin")
    cleared = client.put(
        f"/api/v1/admin/roles/{role['id']}/scopes",
        json={"scope_ids": []},
        headers=_headers(admin_again.json()["csrf_token"], version=role["version"]),
    )
    assert cleared.status_code == 200, cleared.text
    revoked = login_viewer()
    assert revoked["business_scopes"] == []
    assert revoked["grants"] == []


def test_business_scopes_do_not_leak_and_writes_stay_checked(identity) -> None:
    client, engine = identity
    _bootstrap(engine)
    admin = _login(client, "root.admin")
    csrf = admin.json()["csrf_token"]
    scope = _create_scope(client, csrf, "order-prod", "订单系统")
    read_role = _create_scoped_role(
        client, csrf, "view.orders", "订单只读", ["dashboard.read"], [scope["id"]]
    )
    write_role = _create_scoped_role(
        client, csrf, "ops.orders", "订单运维", ["resource.manage"], [scope["id"]]
    )
    _create_scoped_user(client, csrf, "scope.reader", [read_role["id"]])
    _create_scoped_user(client, csrf, "scope.writer", [write_role["id"]])
    duty_role = _role_id(client, "duty")
    _create_scoped_user(client, csrf, "scope.stranger", [duty_role])
    client.cookies.clear()

    reader = _login(client, "scope.reader")
    assert reader.json()["business_scopes"] == [
        {"id": scope["id"], "code": "order-prod", "name": "订单系统"}
    ]

    # 未授权账号：目录为空，管理目录、越权读取与伪造写入全部拒绝
    client.cookies.clear()
    stranger = _login(client, "scope.stranger")
    assert stranger.json()["business_scopes"] == []
    stranger_csrf = stranger.json()["csrf_token"]
    assert client.get("/api/v1/admin/scopes", headers=_headers(stranger_csrf)).status_code == 403
    denied_summary = client.get(
        "/api/v1/dashboard/summary",
        params={"scope_id": scope["id"]},
        headers=_headers(stranger_csrf),
    )
    assert denied_summary.status_code == 403
    denied_write = client.post(
        "/api/v1/resources",
        json=_resource_body(scope["id"]),
        headers=_headers(stranger_csrf),
    )
    assert denied_write.status_code == 403

    # 可写账号真实写入成功
    client.cookies.clear()
    writer = _login(client, "scope.writer")
    created = client.post(
        "/api/v1/resources",
        json=_resource_body(scope["id"]),
        headers=_headers(writer.json()["csrf_token"]),
    )
    assert created.status_code == 201, created.text

    # 只读账号对同一范围的写入被拒绝
    client.cookies.clear()
    reader_again = _login(client, "scope.reader")
    read_only_write = client.post(
        "/api/v1/resources",
        json=_resource_body(scope["id"]),
        headers=_headers(reader_again.json()["csrf_token"]),
    )
    assert read_only_write.status_code == 403
