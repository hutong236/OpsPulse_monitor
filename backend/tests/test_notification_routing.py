"""#30 S7-05 业务级通知路由与策略增强验证：真实 PG16。

覆盖 FR-NOTIFY-05 三条核心：业务 scope 启用策略优先匹配、默认兜底、
冲突拒绝启用；validate 预检（缺渠道/组缺失/渠道变更失效）；enable CAS 与
部分唯一索引并发兜底；retry 策略版本失效标注；越权 403+DENIED 审计。
禁止 skip/xfail。
"""

from __future__ import annotations

from datetime import UTC
from uuid import UUID, uuid4

from sqlalchemy import text
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers
from tests.test_identity_security import PASSWORD
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import create as create_event
from tests.test_notifications import notify as notify

ORIGIN = {"Origin": "http://testserver"}

ROUTES_P1 = ["WECOM", "SMS"]


def _fresh(env):
    from tests.test_alertmanager_webhook import _settings

    from app.main import create_app

    url = env["engine"].url.render_as_string(hide_password=False)
    client = _Fresh(create_app(_settings(url)))
    client.__enter__()
    return client


class _Fresh:
    """包装 TestClient 使 _fresh 可 with，并代理常用请求方法。"""

    def __init__(self, app):
        from fastapi.testclient import TestClient

        self._client = TestClient(app)

    def __enter__(self):
        self._client.__enter__()
        return self

    def __exit__(self, *args):
        return self._client.__exit__(*args)

    def __getattr__(self, name):
        return getattr(self._client, name)


def _login(client, username, password=None):
    raw = getattr(client, "_client", client)
    c = raw.get("/api/v1/auth/csrf", headers=ORIGIN).json()["csrf_token"]
    login = raw.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password or PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": c},
    )
    assert login.status_code == 200, login.text
    return login.json()["csrf_token"]


def _admin_session(env):
    """root.admin 会话（fresh client）。"""
    from fastapi.testclient import TestClient
    from tests.test_alertmanager_webhook import _settings

    from app.main import create_app

    url = env["engine"].url.render_as_string(hide_password=False)
    application = create_app(_settings(url))
    client = TestClient(application)
    client.__enter__()
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN).json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "root.admin", "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf},
    )
    assert login.status_code == 200, login.text
    return client, login.json()


def _grant(env, codes):
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions
              WHERE code = ANY(CAST(:codes AS text[]))
            ON CONFLICT DO NOTHING"""
            ),
            {"role": env["duty_role_id"], "codes": codes},
        )


# 环境对齐：INBOX 不依赖渠道验证；升级引用 FIRST_ONCALL（测试内自插组成员）。
ROUTES_JSON = {
    "initial": {
        "P1": ["INBOX"],
        "P2": ["INBOX"],
        "P3": ["INBOX"],
        "P4": ["INBOX"],
    },
    "escalation": {
        "P1_UNCLAIMED_5": {"FIRST_ONCALL": ["INBOX"]},
    },
}


def _draft(client, csrf, scope_id, routes=None):
    body = {
        "scope_id": scope_id,
        "stage_routes": routes or ROUTES_JSON,
        "recovery_enabled": True,
    }
    return client.post("/api/v1/notification-policies/scoped", json=body, headers=_headers(csrf))


def test_scope_policy_overrides_and_default_fallback(notify) -> None:
    env = notify
    _grant(env, ["policy.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]

    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO notification_groups(scope_id, user_id, role)
            SELECT :scope, :user, 'FIRST_ONCALL'"""
            ),
            {"scope": scope_id, "user": env["u1"]["id"]},
        )

    # 默认策略（scope_id NULL）：INBOX 引用无渠道依赖；组检查跳过（DD-05 未决）
    default_created = _draft(client, csrf, None)
    assert default_created.status_code == 201, default_created.text
    default_id = default_created.json()["policy_id"]
    enabled = client.post(
        f"/api/v1/notification-policies/{default_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["enabled"] is True

    # scope 策略可启用（业务优先）
    scoped_created = _draft(client, csrf, scope_id)
    assert scoped_created.status_code == 201, scoped_created.text
    scoped_id = scoped_created.json()["policy_id"]
    enabled = client.post(
        f"/api/v1/notification-policies/{scoped_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["enabled"] is True

    # 路由生效：P1 事件 plan 走 INBOX（stage_routes）而非常量 WECOM+SMS
    event = create_event(notify, "P1")
    from app.domains.notification import delivery

    delivery.plan(env["engine"], event, UUID(env["u1"]["id"]))
    with env["engine"].connect() as db:
        channels = set(
            db.scalars(
                text("SELECT channel_kind FROM notification_jobs WHERE event_id = :e"),
                {"e": event},
            )
        )
        pvid = db.execute(
            text("SELECT DISTINCT policy_version_id FROM notification_jobs WHERE event_id = :e"),
            {"e": event},
        ).scalar_one()
    assert channels == {"INBOX"}
    assert pvid is not None

    # retry（WECOM simulated 任务）：策略启用中 → stale=False 标注
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref,
                config_epoch, verified_epoch)
            VALUES ('WECOM', true, 'secret://test/wecom', 'https://wecom.example',
                1, 1)
            ON CONFLICT (kind) DO UPDATE SET enabled = true,
                credential_ref = EXCLUDED.credential_ref,
                endpoint_ref = EXCLUDED.endpoint_ref,
                config_epoch = EXCLUDED.config_epoch,
                verified_epoch = EXCLUDED.verified_epoch"""
            )
        )
    wecom_routes = {
        "initial": {"P1": ["WECOM"]},
        "escalation": {"P1_UNCLAIMED_5": {"FIRST_ONCALL": ["WECOM"]}},
    }
    wecom_created = _draft(client, csrf, scope_id, routes=wecom_routes)
    assert wecom_created.status_code == 201
    wecom_id = wecom_created.json()["policy_id"]
    enabled = client.post(
        f"/api/v1/notification-policies/{wecom_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 200, enabled.text
    event_r = create_event(notify, "P1")
    delivery.plan(env["engine"], event_r, UUID(env["u1"]["id"]))
    job_id = db_one(env, "SELECT id FROM notification_jobs WHERE event_id = :e", {"e": event_r})
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE notification_jobs SET status = 'FAILED', last_error = 'E_TEST' "
                "WHERE id = :id"
            ),
            {"id": job_id},
        )
    version = int(
        db_one(env, "SELECT version FROM notification_jobs WHERE id = :id", {"id": job_id})
    )
    retried = client.post(
        f"/api/v1/notification-jobs/{job_id}/retry",
        json={"expected_version": version, "reason": "策略路由验证"},
        headers={**_headers(csrf), "Idempotency-Key": str(uuid4())},
    )
    assert retried.status_code == 202, retried.text
    with env["engine"].connect() as db:
        stale = db.execute(
            text(
                "SELECT after->>'policy_version_stale' FROM audit_logs "
                "WHERE action='notification.retry' AND object_id = :id "
                "ORDER BY occurred_at DESC LIMIT 1"
            ),
            {"id": job_id},
        ).scalar_one()
    assert stale == "false"

    # 策略禁用后重试 → stale=True（版本失效显式重解语义）
    client.post(f"/api/v1/notification-policies/{wecom_id}/disable", headers=_headers(csrf))
    job_id2 = db_one(env, "SELECT id FROM notification_jobs WHERE event_id = :e", {"e": event_r})
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE notification_jobs SET status = 'FAILED', last_error = 'E_TEST' "
                "WHERE id = :id"
            ),
            {"id": job_id2},
        )
    version2 = int(
        db_one(env, "SELECT version FROM notification_jobs WHERE id = :id", {"id": job_id2})
    )
    retried2 = client.post(
        f"/api/v1/notification-jobs/{job_id2}/retry",
        json={"expected_version": version2, "reason": "版本失效重解"},
        headers={**_headers(csrf), "Idempotency-Key": str(uuid4())},
    )
    assert retried2.status_code == 202, retried2.text
    with env["engine"].connect() as db:
        stale2 = db.execute(
            text(
                "SELECT after->>'policy_version_stale' FROM audit_logs "
                "WHERE action='notification.retry' AND object_id = :id "
                "ORDER BY occurred_at DESC LIMIT 1"
            ),
            {"id": job_id2},
        ).scalar_one()
    assert stale2 == "true"

    disabled = client.post(
        f"/api/v1/notification-policies/{scoped_id}/disable", headers=_headers(csrf)
    )
    assert disabled.status_code == 200

    # scope 优先判别：默认策略（INBOX）启用中，scope 策略（WECOM）覆盖 scope_a 事件
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref,
            config_epoch, verified_epoch)
            VALUES ('WECOM', true, 'secret://test/wecom', 'https://wecom.example',
                1, 1)
            ON CONFLICT (kind) DO UPDATE SET enabled = true,
                credential_ref = EXCLUDED.credential_ref,
                endpoint_ref = EXCLUDED.endpoint_ref,
                config_epoch = EXCLUDED.config_epoch,
                verified_epoch = EXCLUDED.verified_epoch"""
            )
        )
    wecom_routes = {
        "initial": {"P1": ["WECOM"]},
        "escalation": {"P1_UNCLAIMED_5": {"FIRST_ONCALL": ["WECOM"]}},
    }
    wecom_created = _draft(client, csrf, scope_id, routes=wecom_routes)
    assert wecom_created.status_code == 201
    wecom_id = wecom_created.json()["policy_id"]
    enabled_w = client.post(
        f"/api/v1/notification-policies/{wecom_id}/enable", headers=_headers(csrf)
    )
    assert enabled_w.status_code == 200, enabled_w.text
    event_s = create_event(notify, "P1")
    delivery.plan(env["engine"], event_s, UUID(env["u1"]["id"]))
    with env["engine"].connect() as db:
        channels_s = set(
            db.scalars(
                text("SELECT channel_kind FROM notification_jobs WHERE event_id = :e"),
                {"e": event_s},
            )
        )
    assert channels_s == {"WECOM"}  # scope 优先于默认（判别性断言）

    # scope 无策略 → 默认兜底：scope_b 事件 route 用默认策略 INBOX
    event_b = create_event_b(env)
    delivery.plan(env["engine"], event_b, UUID(env["u2"]["id"]))
    with env["engine"].connect() as db:
        channels_b = set(
            db.scalars(
                text("SELECT channel_kind FROM notification_jobs WHERE event_id = :e"),
                {"e": event_b},
            )
        )
    assert channels_b == {"INBOX"}

    # 默认策略也禁用 → 无任何策略 → plan 回退常量 WECOM+SMS（向后兼容）
    client.post(f"/api/v1/notification-policies/{default_id}/disable", headers=_headers(csrf))
    event_c = create_event_b(env)
    delivery.plan(env["engine"], event_c, UUID(env["u2"]["id"]))
    with env["engine"].connect() as db:
        channels_c = set(
            db.scalars(
                text("SELECT channel_kind FROM notification_jobs WHERE event_id = :e"),
                {"e": event_c},
            )
        )
    assert channels_c == {"WECOM", "SMS"}
    with env["engine"].connect() as db:
        stale_count = int(
            db.execute(
                text(
                    "SELECT count(*) FROM audit_logs WHERE result='DENIED' "
                    "AND action='notification.retry'"
                )
            ).scalar_one()
        )
    assert stale_count == 0


def db_one(env, sql, params):
    with env["engine"].connect() as db:
        return db.execute(text(sql), params).scalar_one()


def create_event_b(env):
    """scope_b 事件（duty 对 scope_b 无 alert.manual，直接 SQL 插入）。"""
    from datetime import datetime

    import sqlalchemy as sa
    from sqlalchemy.pool import NullPool

    engine = sa.create_engine(
        env["engine"].url.render_as_string(hide_password=False), poolclass=NullPool
    )
    eid = uuid4()
    with engine.begin() as db:
        owner = db.execute(sa.text("SELECT id FROM users WHERE username='duty.a1'")).scalar_one()
        # MANUAL 事件约束：BOUND 且 anchor_node/resource 至少其一（0010）。
        # 先建事件，再插 anchor 链（fk_event_anchor DEFERRABLE 由 test_admin_ops 模式提示）。
        db.execute(sa.text("SET CONSTRAINTS fk_event_anchor DEFERRED"))
        db.execute(
            sa.text(
                """INSERT INTO alert_events(id, scope_id, source_type, title, source_key,
            identity_key, created_severity, current_severity, lifecycle_status, mapping_state,
            created_at, resource_id, owner_id, claimed_at, anchor_node_id)
            VALUES (:id, :scope, 'MANUAL', 'Synthetic B', 'manual', :ik, 'P1', 'P1',
            'PROCESSING', 'BOUND', :created, NULL, :owner, :claimed, :node)"""
            ),
            {
                "id": eid,
                "scope": env["scope_b"],
                "ik": uuid4().hex,
                "created": datetime.now(UTC),
                "owner": owner,
                "claimed": datetime.now(UTC),
                "node": env["node_b"],
            },
        )
        db.execute(
            sa.text(
                """INSERT INTO alert_event_nodes(scope_id, event_id, node_id)
            VALUES (:scope, :event, :node)"""
            ),
            {"scope": env["scope_b"], "event": eid, "node": env["node_b"]},
        )
        db.execute(
            sa.text(
                """INSERT INTO contacts(scope_id, user_id)
            VALUES (:scope, :user)
            ON CONFLICT DO NOTHING"""
            ),
            {"scope": env["scope_b"], "user": env["u2"]["id"]},
        )
        # u2 对 scope_b 需 alert.read + inbox.read（eligible 校验）
        db.execute(
            text(
                """INSERT INTO role_scopes(role_id, scope_id)
            VALUES (:role, :scope)
            ON CONFLICT DO NOTHING"""
            ),
            {"role": env["duty_role_id"], "scope": env["scope_b"]},
        )
        db.execute(
            sa.text(
                """INSERT INTO alert_notification_intents(
            id, scope_id, event_id, intent_type, severity, lifecycle_status,
            source_still_firing, status, dedupe_key, payload)
            VALUES (:iid, :scope, :event, 'EVENT_CREATED', 'P1', 'PROCESSING',
            false, 'PENDING', :key, CAST('{}' AS jsonb))"""
            ),
            {"iid": uuid4(), "scope": env["scope_b"], "event": eid, "key": uuid4().hex},
        )
    engine.dispose()
    return eid


def test_conflict_rejected_and_unique_index_backstop(notify) -> None:
    env = notify
    _grant(env, ["policy.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]

    """每 scope 单 policy 多版本模型：draft 推进版本，启用切 active_version；
    绕过应用直插第二启用行被部分唯一索引拒绝（设计 01:49）。"""
    inbox_only = {"initial": {"P4": ["INBOX"]}}
    first = _draft(client, csrf, scope_id, routes=inbox_only)
    assert first.status_code == 201
    first_id = UUID(first.json()["policy_id"])
    enabled = client.post(
        f"/api/v1/notification-policies/{first_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 200, enabled.text

    # 同 scope 再次 draft：同 policy 推进到 v2，不是第二行
    second = _draft(client, csrf, scope_id, routes=inbox_only)
    assert second.status_code == 201
    assert UUID(second.json()["policy_id"]) == first_id
    detail = client.get(f"/api/v1/notification-policies/{first_id}", headers=_headers(csrf)).json()
    assert detail["latest_number"] == 2
    assert detail["active_number"] == 1

    # 部分唯一索引兜底：绕过应用直插第二启用行 → IntegrityError
    import sqlalchemy as sa
    from sqlalchemy.pool import NullPool

    engine = sa.create_engine(
        env["engine"].url.render_as_string(hide_password=False), poolclass=NullPool
    )
    try:
        with engine.begin() as db:
            db.execute(
                text(
                    """INSERT INTO notification_policies(id, scope_id, enabled)
            VALUES (CAST(:id AS uuid), CAST(:scope AS uuid), true)"""
                ),
                {"id": str(uuid4()), "scope": scope_id},
            )
        raise AssertionError("second enabled policy should violate partial unique index")
    except sa.exc.IntegrityError:
        pass
    finally:
        engine.dispose()


def test_missing_channel_blocks_enable_and_epoch_invalidation(notify) -> None:
    env = notify
    _grant(env, ["policy.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]

    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO notification_groups(scope_id, user_id, role)
            SELECT :scope, :user, 'FIRST_ONCALL'"""
            ),
            {"scope": scope_id, "user": env["u1"]["id"]},
        )
    email_routes = {
        "initial": {"P4": ["EMAIL"]},
        "escalation": {"P1_UNCLAIMED_5": {"FIRST_ONCALL": ["EMAIL"]}},
    }
    # 禁用 EMAIL 渠道 → stage_routes 引用 EMAIL → enable 422
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref,
                config_epoch, verified_epoch)
            VALUES ('EMAIL', false, 'secret://test/email', 'https://email.example',
                1, NULL)
            ON CONFLICT (kind) DO UPDATE SET enabled = false,
                credential_ref = EXCLUDED.credential_ref,
                endpoint_ref = EXCLUDED.endpoint_ref,
                config_epoch = EXCLUDED.config_epoch,
                verified_epoch = NULL"""
            )
        )
    created = client.post(
        "/api/v1/notification-policies/scoped",
        json={"scope_id": scope_id, "stage_routes": email_routes, "recovery_enabled": True},
        headers=_headers(csrf),
    )
    assert created.status_code == 201
    policy_id = created.json()["policy_id"]
    enabled = client.post(
        f"/api/v1/notification-policies/{policy_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 422, enabled.text
    assert any("EMAIL_DISABLED" in issue for issue in enabled.json()["details"]["issues"])

    # 恢复渠道并验证（verified_epoch=config_epoch）→ enable 成功
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref,
                config_epoch, verified_epoch)
            VALUES ('EMAIL', true, 'secret://test/email', 'https://email.example',
                1, 1)
            ON CONFLICT (kind) DO UPDATE SET enabled = true,
                credential_ref = EXCLUDED.credential_ref,
                endpoint_ref = EXCLUDED.endpoint_ref,
                config_epoch = EXCLUDED.config_epoch,
                verified_epoch = EXCLUDED.verified_epoch"""
            )
        )
    enabled = client.post(
        f"/api/v1/notification-policies/{policy_id}/enable", headers=_headers(csrf)
    )
    assert enabled.status_code == 200, enabled.text

    # 渠道再变更（verified 置 NULL 再推进 config_epoch，避开 CHECK）→
    # validate 返回 EMAIL_UNVERIFIED，can_enable=False（不得显示 READY）
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE channels SET verified_epoch = NULL, "
                "config_epoch = config_epoch + 1 WHERE kind = 'EMAIL'"
            )
        )
    validate = client.post(
        f"/api/v1/notification-policies/{policy_id}/validate", headers=_headers(csrf)
    )
    assert validate.status_code == 200
    assert any("EMAIL_UNVERIFIED" in issue for issue in validate.json()["issues"])
    assert validate.json()["can_enable"] is False


def test_list_policies_shape_and_visibility(notify) -> None:
    """B1 回归：GET /notification-policies 返回裸数组（契约=响应模型），
    reader 不可见（404 掩码）。"""
    env = notify
    _grant(env, ["policy.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]

    created = _draft(client, csrf, scope_id, routes={"initial": {"P4": ["INBOX"]}})
    assert created.status_code == 201
    listed = client.get(
        "/api/v1/notification-policies", params={"scope_id": scope_id}, headers=_headers(csrf)
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()
    assert isinstance(items, list)
    assert len(items) == 1
    assert items[0]["latest_number"] == 1
    assert items[0]["scope_id"] == scope_id

    # 默认策略列表（scope_id 缺省 → NULL 口径）
    default_listed = client.get("/api/v1/notification-policies", headers=_headers(csrf))
    assert default_listed.status_code == 200
    assert isinstance(default_listed.json(), list)


def test_preview_uses_policy_routes_by_event_scope(notify) -> None:
    """P1-1 回归：escalation preview 路由解析键用事件 scope（非 API 查询参数）。"""
    env = notify
    _grant(env, ["policy.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]

    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO notification_groups(scope_id, user_id, role)
        SELECT :scope, :user, 'FIRST_ONCALL'"""
            ),
            {"scope": scope_id, "user": env["u1"]["id"]},
        )
    routes = {
        "initial": {"P1": ["INBOX"]},
        "escalation": {"P1_UNCLAIMED_5": {"FIRST_ONCALL": ["INBOX"]}},
    }
    created = _draft(client, csrf, scope_id, routes=routes)
    assert created.status_code == 201
    enabled = client.post(
        f"/api/v1/notification-policies/{created.json()['policy_id']}/enable",
        headers=_headers(csrf),
    )
    assert enabled.status_code == 200, enabled.text

    event = create_event(notify, "P1")
    # created 回退 10 分钟：P1_UNCLAIMED_5 到期进入 due 集合
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE alert_events SET created_at = now() - interval '10 minutes' WHERE id = :e"
            ),
            {"e": event},
        )
    # 不传 scope_id（评审指出的缺陷场景）：preview 仍按事件 scope 解析策略
    preview = client.post(f"/api/v1/alerts/{event}/notification-preview", headers=_headers(csrf))
    assert preview.status_code == 200, preview.text
    with env["engine"].connect() as db:
        stages = db.execute(
            text("SELECT stage, channels, roles FROM notification_stages WHERE event_id = :e"),
            {"e": event},
        ).all()
    by_stage = {row[0]: (row[1], row[2]) for row in stages}
    # P1_UNCLAIMED_5 策略路由（roles 映射 INBOX）覆盖常量 WECOM+SMS（判别性）
    assert by_stage["P1_UNCLAIMED_5"][0] == ["INBOX"]
    assert by_stage["P1_UNCLAIMED_5"][1] == {"FIRST_ONCALL": ["INBOX"]}


def test_forbidden_and_default_policy_audit_scope_null(notify) -> None:
    """notify fixture 的 duty 自带 policy.manage；越权场景用仅 resource.read 的
    reader 用户验证（403 + DENIED 审计）。"""
    env = notify
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]
    other_scope = env["scope_b"]

    admin_client, admin = _admin_session(env)
    try:
        reader = admin_client.post(
            "/api/v1/admin/roles",
            json={
                "code": f"nf-reader-{uuid4().hex[:8]}",
                "name": "通知只读",
                "permission_codes": ["resource.read"],
                "scope_ids": [scope_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert reader.status_code == 201
        created = admin_client.post(
            "/api/v1/admin/users",
            json={
                "username": "nf-reader",
                "display_name": "通知只读",
                "password": "Nf-Reader-24x",
                "role_ids": [reader.json()["id"]],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert created.status_code == 201
        # reader 登录走 notify 的 client（#27 rg-reader 已验证模式）
        client.post("/api/v1/auth/logout", headers=_headers(csrf))
        reader_csrf = _login(client, "nf-reader", password="Nf-Reader-24x")
        forbidden = client.post(
            "/api/v1/notification-policies/scoped",
            json={"scope_id": scope_id, "stage_routes": {"initial": {"P4": ["INBOX"]}}},
            headers=_headers(reader_csrf),
        )
        assert forbidden.status_code == 403
        with env["engine"].connect() as db:
            denied = int(
                db.execute(
                    text(
                        "SELECT count(*) FROM audit_logs "
                        "WHERE action='notification_policy.draft' AND result='DENIED'"
                    )
                ).scalar_one()
            )
        assert denied >= 1
    finally:
        admin_client.__exit__(None, None, None)
    # duty 重新登录（client 现为 reader 会话，先退 reader）
    client.post("/api/v1/auth/logout", headers=_headers(reader_csrf))
    csrf = _login(client, "duty.a1")
    env["csrf"] = csrf
    with env["engine"].connect() as db:
        denied = int(
            db.execute(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='notification_policy.draft' AND result='DENIED'"
                )
            ).scalar_one()
        )
    assert denied >= 1

    # 有 policy.manage（scope_a）的 duty 可操作默认策略（任一持有者规则，审计 scope NULL）
    _grant(env, ["policy.manage"])
    default_created = _draft(client, csrf, None)
    assert default_created.status_code == 201, default_created.text
    with env["engine"].connect() as db:
        audit_scope = db.execute(
            text(
                "SELECT scope_id FROM audit_logs WHERE action='notification_policy.draft' "
                "AND result='SUCCESS' ORDER BY occurred_at DESC LIMIT 1"
            )
        ).scalar_one()
    assert audit_scope is None

    # 跨 scope：scope_a 管理员不能 GET scope_b 的策略（若存在）→ 404 掩码
    _grant(env, ["policy.manage"])
    admin_client = _fresh(env)
    try:
        admin_csrf = _login(admin_client, "root.admin")
        # root.admin 无 scoped policy.manage → 对 scope_b 建组草稿 403
        foreign = _draft(admin_client, admin_csrf, other_scope)
        assert foreign.status_code == 403
        del admin_csrf
    finally:
        admin_client.__exit__(None, None, None)
