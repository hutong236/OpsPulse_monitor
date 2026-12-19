"""#32 系统配置验证：真实 PG16，权限与审计、脱敏、版本 CAS、保留不删数据、影响预览。"""

import json
import threading
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.test_admin_ops import ADMIN, _fresh_client, _login_as
from tests.test_alert_disposal import _headers
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_dashboard_summary import make_resource
from tests.test_identity_security import PASSWORD
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify
from tests.test_report_alerts import insert_raw

BASE = "/api/v1/admin/settings"
DEFAULTS = {"low_health_threshold": 0.8, "retention_days": 90}
RAW_REF = "secret://unit/sms-token-1234"


def _admin(env):
    client = _fresh_client(env)
    session = _login_as(client, ADMIN, PASSWORD)
    return client, session["csrf_token"]


def _audit(env, action, result):
    with env["engine"].connect() as db:
        return [
            dict(row)
            for row in db.execute(
                text(
                    'SELECT actor_id, object_type, result, "before", "after" '
                    "FROM audit_logs WHERE action = :action AND result = :result "
                    "ORDER BY occurred_at"
                ),
                {"action": action, "result": result},
            ).mappings()
        ]


def _seed_channel(env):
    with env["engine"].begin() as db:
        db.execute(
            text(
                "INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref) "
                "VALUES ('SMS', true, :ref, 'https://sms.example.invalid/send') "
                "ON CONFLICT (kind) DO NOTHING"
            ),
            {"ref": RAW_REF},
        )


def _seed_event(env, *, status, created_at, resolved_at=None, closed_at=None, close_reason=None):
    """合成 MANUAL 事件（绑定 res_a），用于可控的恢复/关闭时间与原因。"""
    event_id = uuid4()
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO alert_events(id, scope_id, source_type, title, source_key,
                identity_key, created_severity, current_severity, lifecycle_status,
                mapping_state, created_at, resource_id, resolved_at, closed_at, close_reason)
                VALUES (:id, :scope, 'MANUAL', '系统配置样例', 'manual', :identity, 'P2', 'P2',
                :status, 'BOUND', :created, :resource, :resolved, :closed, :reason)"""
            ),
            {
                "id": event_id,
                "scope": env["scope_a"],
                "identity": uuid4().hex,
                "status": status,
                "created": created_at,
                "resource": env["res_a"]["id"],
                "resolved": resolved_at,
                "closed": closed_at,
                "reason": close_reason,
            },
        )
    return event_id


def test_settings_require_global_permission_and_write_denied_audit(notify):
    env = notify
    _seed_channel(env)
    attempts = (
        ("get", "settings.read", BASE, {}),
        ("get", "settings.impact", f"{BASE}/impact", {}),
        ("patch", "settings.update", BASE, {"json": {"low_health_threshold": 0.5}}),
    )
    for method, action, path, kwargs in attempts:
        response = getattr(env["client"], method)(path, headers=_headers(env["csrf"]), **kwargs)
        assert response.status_code == 403, f"{action}: {response.text}"
        denied = _audit(env, action, "DENIED")
        assert len(denied) == 1, action
        assert denied[0]["object_type"] == "system_settings"
    # 拒绝路径不写配置：表仍为空
    with env["engine"].connect() as db:
        assert db.execute(text("SELECT count(*) FROM system_settings")).scalar_one() == 0


def test_settings_defaults_masked_secret_refs_and_evaluation_note(notify):
    env = notify
    _seed_channel(env)
    client, _ = _admin(env)
    response = client.get(BASE)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["settings"] == DEFAULTS
    assert body["version"] == 0
    # 评估周期只读说明：与平台常量一致，不提供配置入口
    assert body["evaluation"]["stale_after_cycles"] == 2
    assert "未开放配置" in body["evaluation"]["note"]
    assert body["retention"]["proposed_days"] == 90
    assert body["retention"]["effective"] is False
    assert body["retention"]["status"] == "PENDING_APPROVAL"
    # 渠道密钥引用只返回掩码，明文不出现在响应任何位置
    assert body["channel_secrets"] == [
        {"kind": "SMS", "enabled": True, "credential_ref_masked": "****1234"}
    ]
    assert RAW_REF not in response.text
    assert "secret://" not in response.text


def test_patch_requires_if_match_and_rejects_plaintext_secret(notify):
    env = notify
    client, csrf = _admin(env)
    missing = client.patch(BASE, json={"low_health_threshold": 0.5}, headers=_headers(csrf))
    assert missing.status_code == 428, missing.text

    # 禁止明文秘密：任何密钥形态的未知字段一律 422
    for payload in (
        {"api_token": "sk-plain-secret-value"},
        {"credential_ref": RAW_REF},
        {"password": "Horse-Battery-9"},
    ):
        rejected = client.patch(BASE, json=payload, headers=_headers(csrf, 0))
        assert rejected.status_code == 422, f"{payload}: {rejected.text}"
    # 候选边界：保留天数下限 90、阈值 0～1
    for payload in (
        {"retention_days": 30},
        {"low_health_threshold": 1.5},
        {"low_health_threshold": -0.1},
    ):
        rejected = client.patch(BASE, json=payload, headers=_headers(csrf, 0))
        assert rejected.status_code == 422, f"{payload}: {rejected.text}"

    current = client.get(BASE).json()
    assert current["version"] == 0
    assert current["settings"] == DEFAULTS
    assert _audit(env, "settings.update", "SUCCESS") == []
    with env["engine"].connect() as db:
        rows = db.execute(text("SELECT value FROM system_settings")).scalars().all()
    assert rows == [] or all("sk-plain" not in json.dumps(row) for row in rows)


def test_patch_version_cas_and_audit_snapshot(notify):
    env = notify
    client, csrf = _admin(env)
    saved = client.patch(
        BASE,
        json={"low_health_threshold": 0.6, "retention_days": 180},
        headers=_headers(csrf, 0),
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"] == {"low_health_threshold": 0.6, "retention_days": 180}
    assert saved.json()["version"] == 1
    assert saved.json()["retention"]["proposed_days"] == 180

    stale = client.patch(BASE, json={"low_health_threshold": 0.7}, headers=_headers(csrf, 0))
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "VERSION_CONFLICT"
    assert stale.json()["details"]["current_version"] == 1

    ok = client.patch(BASE, json={"low_health_threshold": 0.7}, headers=_headers(csrf, 1))
    assert ok.status_code == 200, ok.text
    assert ok.json()["version"] == 2

    rows = _audit(env, "settings.update", "SUCCESS")
    assert len(rows) == 2
    assert rows[0]["before"] == DEFAULTS
    assert rows[0]["after"] == {"low_health_threshold": 0.6, "retention_days": 180}
    assert rows[1]["before"] == {"low_health_threshold": 0.6, "retention_days": 180}
    assert rows[1]["after"] == {"low_health_threshold": 0.7, "retention_days": 180}
    with env["engine"].connect() as db:
        updated_by, version = db.execute(
            text("SELECT updated_by, version FROM system_settings WHERE key = 'platform'")
        ).one()
        admin_id = db.execute(
            text("SELECT id FROM users WHERE username = :name"), {"name": ADMIN}
        ).scalar_one()
    assert updated_by == admin_id
    assert version == 2


def test_concurrent_first_write_admits_exactly_one(notify):
    """并发首次写入（双方 If-Match: 0）：行级 CAS 只放行一方，另一方无行返回。"""
    from app.domains.platform import settings as settings_domain

    env = notify
    url = env["engine"].url.render_as_string(hide_password=False)
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as db:
        admin_id = db.execute(
            text("SELECT id FROM users WHERE username = :name"), {"name": ADMIN}
        ).scalar_one()
    barrier = threading.Barrier(2)
    outcomes: list[int | None] = []

    def writer():
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                barrier.wait(timeout=10)
                version = settings_domain.cas_settings(
                    conn,
                    expected_version=0,
                    value={"low_health_threshold": 0.5, "retention_days": 90},
                    user_id=admin_id,
                )
                outcomes.append(version)
                transaction.commit()
            except Exception:
                transaction.rollback()
                raise

    threads = [threading.Thread(target=writer) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert sorted(outcome is None for outcome in outcomes) == [False, True]
    assert [outcome for outcome in outcomes if outcome is not None] == [1]
    with engine.connect() as db:
        assert (
            db.execute(
                text("SELECT version FROM system_settings WHERE key = 'platform'")
            ).scalar_one()
            == 1
        )
    engine.dispose()


def test_retention_change_never_deletes_data(notify):
    """保留策略只记录不生效：修改建议值后事件、raw 与待处理数据零变化，不派发清理任务。"""
    env = notify
    now = datetime.now(UTC)
    old = now - timedelta(days=100)
    _seed_event(env, status="FIRING", created_at=old)
    _seed_event(
        env,
        status="CLOSED",
        created_at=old,
        closed_at=old + timedelta(hours=1),
        close_reason="FALSE_POSITIVE",
    )
    insert_raw(env, env["scope_a"], old, bucket="PENDING")

    def snapshot():
        with env["engine"].connect() as db:
            return (
                db.execute(text("SELECT count(*) FROM alert_events")).scalar_one(),
                db.execute(text("SELECT count(*) FROM raw_alerts")).scalar_one(),
                db.execute(text("SELECT count(*) FROM alert_identities")).scalar_one(),
                # 清理任务的真实落点是通知任务与事件意图表：保留策略不得派发任何新任务
                db.execute(text("SELECT count(*) FROM notification_jobs")).scalar_one(),
                db.execute(text("SELECT count(*) FROM alert_notification_intents")).scalar_one(),
            )

    before = snapshot()
    client, csrf = _admin(env)
    saved = client.patch(BASE, json={"retention_days": 90}, headers=_headers(csrf, 0))
    assert saved.status_code == 200, saved.text
    assert snapshot() == before

    preview = client.get(f"{BASE}/impact", params={"retention_days": 90})
    assert preview.status_code == 200, preview.text
    retention = preview.json()["retention"]
    assert retention["proposed_days"] == 90
    assert retention["closed_events_older"] >= 1
    assert retention["active_events_in_range"] >= 1
    assert retention["effective"] is False


def test_impact_preview_lists_scopes_below_threshold(notify):
    from tests.test_dashboard_summary import grant_dashboard, summary

    env = notify
    make_resource(env, "影响预览-正常", status="NORMAL")
    make_resource(env, "影响预览-严重", status="CRITICAL")
    grant_dashboard(env, env["scope_a"])
    rate = summary(env)["health_rate"]
    assert rate is not None

    client, _ = _admin(env)
    above = client.get(f"{BASE}/impact", params={"low_health_threshold": 1.0})
    assert above.status_code == 200, above.text
    listed = [
        item
        for item in above.json()["low_health"]["scopes_below"]
        if item["scope_id"] == str(env["scope_a"])
    ]
    assert listed and listed[0]["health_rate"] == rate

    exact = client.get(f"{BASE}/impact", params={"low_health_threshold": rate})
    assert exact.status_code == 200, exact.text
    assert all(
        item["scope_id"] != str(env["scope_a"])
        for item in exact.json()["low_health"]["scopes_below"]
    )

    invalid = client.get(f"{BASE}/impact", params={"low_health_threshold": 1.5})
    assert invalid.status_code == 422, invalid.text
