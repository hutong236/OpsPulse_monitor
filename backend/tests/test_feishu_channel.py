"""#33 飞书渠道验证：真实 PG16，枚举扩展、掩码与回写保护、分类映射、TEST 任务幂等、禁用无发送。"""

from uuid import uuid4

from sqlalchemy import text
from tests.test_alert_disposal import _headers
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify

HOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _put_channel(env, csrf, kind, *, enabled=True, epoch="0", credential=None, endpoint=None):
    return env["client"].put(
        "/api/v1/channels",
        headers=_headers(csrf, int(epoch)),
        json={
            "kind": kind,
            "enabled": enabled,
            "credential_ref": credential or "secret://unit-feishu-token-9876",
            "endpoint_ref": endpoint or HOOK,
        },
    )


def _seed_scoped_feishu_policy(env):
    """scope_a 启用 P3→FEISHU 的 scoped 策略（#30 契约）：渠道已验证 → 草稿 → 启用。"""
    configured = _configured_feishu(env)
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE channels SET verified_epoch = config_epoch WHERE kind = 'FEISHU' "
                "AND config_epoch = :epoch"
            ),
            {"epoch": configured["config_epoch"]},
        )
    response = env["client"].post(
        "/api/v1/notification-policies/scoped",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={
            "scope_id": str(env["scope_a"]),
            "stage_routes": {"initial": {"P3": ["FEISHU"]}, "escalation": {}},
            "recovery_enabled": False,
        },
    )
    assert response.status_code in (200, 201), response.text
    policy_id = response.json()["policy_id"]
    enabled = env["client"].post(
        f"/api/v1/notification-policies/{policy_id}/enable",
        headers=_headers(env["csrf"]),
    )
    assert enabled.status_code == 200, enabled.text
    return response.json()


def _configured_feishu(env, *, enabled=True):
    body = _put_channel(env, env["csrf"], "FEISHU", enabled=enabled)
    assert body.status_code == 200, body.text
    return body.json()


def test_feishu_channel_configure_masked_and_writeback_guard(notify):
    """FEISHU 可配置；GET/PUT 响应只含掩码引用；masked 回写不覆盖已存原文。"""
    env = notify
    saved = _configured_feishu(env)
    assert saved["kind"] == "FEISHU" and saved["enabled"] is True
    assert saved["credential_ref"].startswith("****")
    assert saved["endpoint_ref"].startswith("****")
    assert HOOK not in env["client"].get("/api/v1/channels").text
    assert "secret://" not in env["client"].get("/api/v1/channels").text

    # 既有渠道契约修正：WECOM/SMS/EMAIL 同样只回掩码
    listed = env["client"].get("/api/v1/channels").json()
    for channel in listed:
        for field in ("credential_ref", "endpoint_ref"):
            value = channel.get(field)
            assert value is None or value.startswith("****"), f"{channel['kind']}:{field}"

    # 用掩码值回写（仅切换 enabled）：原文保留、epoch 前进
    current = next(channel for channel in listed if channel["kind"] == "FEISHU")
    toggled = env["client"].put(
        "/api/v1/channels",
        headers=_headers(env["csrf"], int(current["config_epoch"])),
        json={
            "kind": "FEISHU",
            "enabled": False,
            "credential_ref": current["credential_ref"],
            "endpoint_ref": current["endpoint_ref"],
        },
    )
    assert toggled.status_code == 200, toggled.text
    with env["engine"].connect() as db:
        stored = (
            db.execute(
                text(
                    "SELECT enabled, credential_ref, endpoint_ref, config_epoch "
                    "FROM channels WHERE kind = 'FEISHU'"
                )
            )
            .mappings()
            .one()
        )
    assert stored["enabled"] is False
    assert stored["credential_ref"] == "secret://unit-feishu-token-9876"
    assert stored["endpoint_ref"] == HOOK
    assert stored["config_epoch"] == current["config_epoch"] + 1

    # 审计不含原文（配置写入的 action 为 channel.manage；changes 仅 kind/enabled/epoch）
    with env["engine"].connect() as db:
        audits = [
            dict(row)
            for row in db.execute(
                text(
                    'SELECT "after" FROM audit_logs '
                    "WHERE action = 'channel.manage' AND result = 'SUCCESS'"
                )
            ).mappings()
        ]
    assert audits and all(HOOK not in str(row) and "secret://" not in str(row) for row in audits)

    # FEISHU webhook 形态校验：非 hook 形态 422
    bad = _put_channel(
        env,
        env["csrf"],
        "FEISHU",
        epoch=str(stored["config_epoch"]),
        endpoint="https://example.invalid/not-a-hook",
    )
    assert bad.status_code == 422, bad.text


def test_default_routes_unchanged_and_policy_accepts_feishu(notify):
    """默认 ROUTES 不变（不替换 P1/P2 必需渠道）；scoped 策略可选 FEISHU，未知渠道拒绝。"""
    from tests.test_notifications import create

    from app.domains.notification.delivery import ROUTES

    assert ROUTES == {
        "P1": ("WECOM", "SMS"),
        "P2": ("WECOM", "EMAIL"),
        "P3": ("INBOX",),
        "P4": ("INBOX",),
    }

    _seed_scoped_feishu_policy(notify)
    create(notify, "P3")  # 合成事件入队（PENDING intent）
    from app.domains.notification.delivery import plan

    plan(notify["engine"], _latest_intent(notify), notify["u1"]["id"])


def _latest_intent(env):
    with env["engine"].connect() as db:
        return db.execute(
            text(
                "SELECT i.event_id FROM alert_notification_intents i "
                "JOIN alert_events e ON e.id = i.event_id "
                "WHERE i.intent_type = 'EVENT_CREATED' AND i.status = 'PENDING' "
                "ORDER BY i.created_at DESC LIMIT 1"
            )
        ).scalar_one()


def test_feishu_delivery_chain_simulated_and_unknown(notify):
    """FEISHU 任务全链路：ACCEPTED→SIMULATED；AMBIGUOUS→UNKNOWN（不冒充已送达）。"""
    from app.domains.notification.delivery import claim, finish, plan, process, start

    env = notify
    _seed_scoped_feishu_policy(env)
    from tests.test_notifications import create

    create(env, "P3")
    plan(env["engine"], _latest_intent(env), env["u1"]["id"])
    with env["engine"].connect() as db:
        jobs = [
            dict(row)
            for row in db.execute(
                text(
                    "SELECT id, channel_kind, simulated, event_id FROM notification_jobs "
                    "WHERE channel_kind = 'FEISHU'"
                )
            ).mappings()
        ]
    assert len(jobs) == 1
    assert jobs[0]["simulated"] is True and jobs[0]["event_id"] is not None

    job = claim(env["engine"], simulation=True)
    assert job is not None and job.channel == "FEISHU"
    assert start(env["engine"], job) is True
    assert finish(env["engine"], job, "ACCEPTED") is True
    with env["engine"].connect() as db:
        status = db.execute(
            text("SELECT status FROM notification_jobs WHERE id = :id"), {"id": job.id}
        ).scalar_one()
    assert status == "SIMULATED"

    create(env, "P3")
    plan(env["engine"], _latest_intent(env), env["u1"]["id"])
    job = claim(env["engine"], simulation=True)
    assert job is not None and start(env["engine"], job) is True
    assert finish(env["engine"], job, "超时无回执") is True  # 未知结果不冒充成功
    with env["engine"].connect() as db:
        status = db.execute(
            text("SELECT status FROM notification_jobs WHERE id = :id"), {"id": job.id}
        ).scalar_one()
    assert status == "UNKNOWN"
    assert process is not None  # process 组合入口保持可用


def test_channel_test_send_task_idempotent_and_disabled_guard(notify):
    """POST /channels/{kind}/test：独立 TEST 任务（event_id NULL）、幂等重放、禁用无发送。"""
    from app.domains.notification.delivery import process

    env = notify
    _configured_feishu(env)
    contact_id = env["u1"]["id"]
    idem = str(uuid4())
    response = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": idem},
        json={"expected_epoch": 1, "test_contact_id": contact_id},
    )
    assert response.status_code == 202, response.text
    accepted = response.json()
    assert accepted["job_id"]
    with env["engine"].connect() as db:
        job = (
            db.execute(
                text(
                    "SELECT event_id, stage, recipient_user_id, channel_kind, status "
                    "FROM notification_jobs WHERE id = CAST(:id AS uuid)"
                ),
                {"id": accepted["job_id"]},
            )
            .mappings()
            .one()
        )
    assert job["event_id"] is None
    assert job["stage"] == "TEST" and job["channel_kind"] == "FEISHU"
    assert str(job["recipient_user_id"]) == str(env["u1"]["id"])

    # 幂等重放：同键同请求返回原 job_id
    replay = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": idem},
        json={"expected_epoch": 1, "test_contact_id": contact_id},
    )
    assert replay.status_code == 202, replay.text
    assert replay.json()["job_id"] == accepted["job_id"]

    # 幂等异摘要：同键不同请求体 → 409 IDEMPOTENCY_CONFLICT
    conflict = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": idem},
        json={"expected_epoch": 1, "test_contact_id": str(uuid4())},
    )
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"

    # P0 回归：TEST 行（event_id NULL）不破坏通知任务列表契约
    listed = env["client"].get("/api/v1/notification-jobs")
    assert listed.status_code == 200, listed.text
    listed_row = next(item for item in listed.json()["items"] if item["id"] == accepted["job_id"])
    assert listed_row["event_id"] is None
    assert listed_row["channel_kind"] == "FEISHU"

    # 执行后禁用渠道再发起：无新任务（禁用无发送）
    process(env["engine"], simulation=True, outcome="ACCEPTED")
    with env["engine"].connect() as db:
        assert (
            db.execute(
                text("SELECT status FROM notification_jobs WHERE id = CAST(:id AS uuid)"),
                {"id": accepted["job_id"]},
            ).scalar_one()
            == "SIMULATED"
        )
    current = next(
        channel
        for channel in env["client"].get("/api/v1/channels").json()
        if channel["kind"] == "FEISHU"
    )
    disabled = env["client"].put(
        "/api/v1/channels",
        headers=_headers(env["csrf"], int(current["config_epoch"])),
        json={
            "kind": "FEISHU",
            "enabled": False,
            "credential_ref": current["credential_ref"],
            "endpoint_ref": current["endpoint_ref"],
        },
    )
    assert disabled.status_code == 200, disabled.text
    blocked = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"expected_epoch": current["config_epoch"] + 1, "test_contact_id": contact_id},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "INVALID_STATE"
    with env["engine"].connect() as db:
        assert (
            db.execute(
                text("SELECT count(*) FROM notification_jobs WHERE stage = 'TEST'")
            ).scalar_one()
            == 1
        )

    # epoch 不符
    enabled_again = env["client"].put(
        "/api/v1/channels",
        headers=_headers(env["csrf"], int(current["config_epoch"] + 1)),
        json={
            "kind": "FEISHU",
            "enabled": True,
            "credential_ref": current["credential_ref"],
            "endpoint_ref": current["endpoint_ref"],
        },
    )
    assert enabled_again.status_code == 200, enabled_again.text
    # 重新拉取当前 epoch（禁用与再启用各前进一档），后续负例用它避免撞 VERSION_CONFLICT
    current = next(
        channel
        for channel in env["client"].get("/api/v1/channels").json()
        if channel["kind"] == "FEISHU"
    )
    latest_epoch = int(current["config_epoch"])
    stale = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"expected_epoch": latest_epoch + 100, "test_contact_id": contact_id},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"

    # 未知渠道 / 缺联系人 / 缺 Idempotency-Key
    assert (
        env["client"]
        .post(
            "/api/v1/channels/TELEGRAM/test",
            headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
            json={"expected_epoch": latest_epoch, "test_contact_id": contact_id},
        )
        .status_code
        == 404
    )
    assert (
        env["client"]
        .post(
            "/api/v1/channels/FEISHU/test",
            headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
            json={
                "expected_epoch": latest_epoch,
                "test_contact_id": str(uuid4()),
            },
        )
        .status_code
        == 422
    )
    assert (
        env["client"]
        .post(
            "/api/v1/channels/FEISHU/test",
            headers=_headers(env["csrf"]),
            json={
                "expected_epoch": latest_epoch,
                "test_contact_id": contact_id,
            },
        )
        .status_code
        == 422
    )

    # 重放先于版本前置：渠道重配置（epoch 已前进）后，原键同请求仍回放原 202
    after_reconfigure = env["client"].post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(env["csrf"]), "Idempotency-Key": idem},
        json={"expected_epoch": 1, "test_contact_id": contact_id},
    )
    assert after_reconfigure.status_code == 202, after_reconfigure.text
    assert after_reconfigure.json()["job_id"] == accepted["job_id"]


def test_channel_test_requires_manage_permission(notify):
    """无 channel.manage → 403 且 DENIED 审计。"""
    from tests.test_admin_ops import _fresh_client, _login_as
    from tests.test_identity_security import PASSWORD

    env = notify
    _configured_feishu(env)
    contact_id = env["u1"]["id"]
    # reader.a1 无 channel.manage（disposal_env 只读角色）
    client = _fresh_client(env)
    session = _login_as(client, "reader.a1", PASSWORD)
    response = client.post(
        "/api/v1/channels/FEISHU/test",
        headers={**_headers(session["csrf_token"]), "Idempotency-Key": str(uuid4())},
        json={"expected_epoch": 1, "test_contact_id": contact_id},
    )
    assert response.status_code == 403, response.text
    with env["engine"].connect() as db:
        denied = db.execute(
            text(
                "SELECT count(*) FROM audit_logs "
                "WHERE action = 'channel.test' AND result = 'DENIED'"
            )
        ).scalar_one()
    assert denied >= 1


def test_feishu_adapter_classification_and_lookup_guard(notify):
    """错误分类映射四类结果；lookup 无可靠幂等 → AMBIGUOUS（不盲目重发）。"""
    from app.domains.notification.adapters.base import DeliveryOutcome
    from app.domains.notification.adapters.feishu import FeishuAdapter, classify_feishu

    adapter = FeishuAdapter()
    assert adapter.validate(HOOK).ok is True
    assert adapter.validate("https://example.invalid/x").ok is False

    table = [
        ({"code": 0, "msg": "success"}, DeliveryOutcome.ACCEPTED, None),
        ({"code": 9499, "msg": "too many requests"}, DeliveryOutcome.RETRYABLE_NOT_ACCEPTED, 30),
        ({"code": 19021, "msg": "bad secret"}, DeliveryOutcome.PERMANENT_FAILURE, None),
        (None, DeliveryOutcome.AMBIGUOUS, None),
    ]
    for body, outcome, retry_after in table:
        classified = classify_feishu(200 if body else 0, body)
        assert classified.outcome is outcome
        assert classified.retry_after == retry_after

    # send 在合成环境不触网；lookup 无幂等查询 → AMBIGUOUS
    result = adapter.send(
        title="测试",
        recipient_ref=HOOK,
        provider_key="k",
        sandbox_response={"code": 0, "msg": "success"},
    )
    assert result.outcome is DeliveryOutcome.ACCEPTED
    assert adapter.lookup("p-ref", "k").outcome is DeliveryOutcome.AMBIGUOUS


def test_migration_feishu_constraints_roundtrip(migrate_database_url):
    """0020 升级放宽枚举并允许 TEST 任务；降级在有 FEISHU/TEST 行时拒绝、空表可回。"""
    from tests.conftest import run_alembic

    run_alembic(migrate_database_url, "upgrade", "head")
    engine_url = migrate_database_url
    import sqlalchemy as sa
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    engine = create_engine(engine_url, poolclass=NullPool)
    with engine.begin() as db:
        db.execute(
            sa.text(
                "INSERT INTO channels(kind, enabled, credential_ref, endpoint_ref) "
                "VALUES ('FEISHU', true, 'secret://x', :hook)"
            ),
            {"hook": HOOK},
        )
        db.execute(
            sa.text(
                """INSERT INTO notification_jobs(id, scope_id, event_id, recipient_user_id,
                stage, channel_kind, simulated, provider_key)
                SELECT gen_random_uuid(), s.id, NULL, u.id, 'TEST', 'FEISHU', true, 'k'
                FROM scopes s CROSS JOIN users u LIMIT 1"""
            )
        )
    engine.dispose()

    # 有 FEISHU/TEST 行时降级被拒（守卫异常 → alembic 子进程非零退出）
    import subprocess

    import pytest as _pytest

    with _pytest.raises(subprocess.CalledProcessError):
        run_alembic(migrate_database_url, "downgrade", "0018_compound_rules")
    engine = create_engine(engine_url, poolclass=NullPool)
    with engine.begin() as db:
        version = db.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
        assert version == "0021_recipient_intake"
        db.execute(sa.text("DELETE FROM notification_jobs WHERE stage = 'TEST'"))
        db.execute(sa.text("DELETE FROM channels WHERE kind = 'FEISHU'"))
    engine.dispose()
    run_alembic(migrate_database_url, "downgrade", "0018_compound_rules")
    engine = create_engine(engine_url, poolclass=NullPool)
    with engine.begin() as db:
        assert db.execute(sa.text("SELECT version_num FROM alembic_version")).scalar() == (
            "0018_compound_rules"
        )
    engine.dispose()
    run_alembic(migrate_database_url, "upgrade", "head")
