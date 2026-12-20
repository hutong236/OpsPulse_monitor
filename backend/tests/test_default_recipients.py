"""#75 DD-05 默认收件人梯子、恢复通知与待归档通知（真实 PostgreSQL 16）。

ADR 登记 §12 批准语义：梯子 FIRST_ONCALL→SECOND_OWNER→MANAGER→APP_OWNER 终点；
恢复通知=站内原收件人集合；待归档=resource owner 缺省 APP_OWNER 仅站内。
真实外发不在范围；升级阈值与默认 ROUTES 不变。
"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import _create_user_with_role
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers, _login
from tests.test_manual_alerts import manual as manual

from app.domains.alert.intents import enqueue_intent
from app.domains.notification import delivery
from app.domains.notification.recipients import (
    resolve_default_recipients,
    resolve_original_recipients,
)


@pytest.fixture()
def bench(manual):
    engine, client = manual["engine"], manual["client"]
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM notification_groups WHERE scope_id=:s"), {"s": manual["scope_a"]}
        )
    # 夹具链结束仍挂着 USER 会话；登录必须绑定新 BOOTSTRAP 会话，先清 Cookie。
    client.cookies.clear()
    admin = _login(client, "root.admin")
    role = client.post(
        "/api/v1/admin/roles",
        headers=_headers(admin["csrf_token"]),
        json={
            "code": "bench.read",
            "name": "基准值班",
            "permission_codes": ["alert.read", "inbox.read"],
            "scope_ids": [manual["scope_a"]],
        },
    )
    assert role.status_code == 201, role.text
    users = {}
    for key, username in (
        ("fo", "bench.fo"),
        ("so", "bench.so"),
        ("mgr", "bench.mgr"),
        ("app", "bench.app"),
    ):
        created = _create_user_with_role(
            client,
            admin["csrf_token"],
            username=username,
            display_name=key.upper(),
            role_id=role.json()["id"],
        )
        users[key] = UUID(created["id"])
    with engine.begin() as conn:
        for user_id in users.values():
            conn.execute(
                text("INSERT INTO contacts(scope_id,user_id) VALUES (:s,:u)"),
                {"s": manual["scope_a"], "u": user_id},
            )
    # 切换用户前必须登出：登录绑定 BOOTSTRAP 会话，复用 USER 会话 Cookie 会 401。
    client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
    csrf = _login(client, "duty.a1")["csrf_token"]
    bench = dict(manual)
    bench["users"] = users
    bench["csrf"] = csrf
    return bench


def _groups(engine, scope, users, assignments):
    """assignments: {角色: [users 字典 key 列表]}；显式指定避免误插全量。"""
    with engine.begin() as conn:
        for role, keys in assignments.items():
            for key in keys:
                conn.execute(
                    text(
                        "INSERT INTO notification_groups(scope_id,user_id,role) "
                        "VALUES (:s,:u,:r) ON CONFLICT DO NOTHING"
                    ),
                    {"s": scope, "u": users[key], "r": role},
                )


def _clear_groups(engine, scope):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM notification_groups WHERE scope_id=:s"), {"s": scope})


def _create_event(bench, severity="P3"):
    response = bench["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(bench["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"title": "DD05 Synthetic", "severity": severity, "node_ids": [bench["node_a"]]},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


def _intent_status(engine, event_id, intent_type):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT status FROM alert_notification_intents WHERE event_id=:e AND intent_type=:t"
            ),
            {"e": event_id, "t": intent_type},
        ).scalar_one_or_none()


def test_ladder_fallback_order(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([], None)
    _groups(engine, scope, users, {"APP_OWNER": ["app"]})
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([users["app"]], "APP_OWNER")
    _groups(engine, scope, users, {"MANAGER": ["mgr"]})
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([users["mgr"]], "MANAGER")
    _groups(engine, scope, users, {"SECOND_OWNER": ["so"], "APP_OWNER": ["app"]})
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([users["so"]], "SECOND_OWNER")
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"], "MANAGER": ["mgr"]})
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([users["fo"]], "FIRST_ONCALL")
    _clear_groups(engine, scope)


def test_ladder_excludes_disabled_contact(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"], "APP_OWNER": ["app"]})
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE contacts SET enabled=false WHERE scope_id=:s AND user_id=:u"),
            {"s": scope, "u": users["fo"]},
        )
    with engine.connect() as conn:
        assert resolve_default_recipients(conn, scope) == ([users["app"]], "APP_OWNER")


def test_plan_default_creates_initial_jobs_and_consumes_intent(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"], "APP_OWNER": ["app"]})
    event = _create_event(bench, severity="P3")
    assert _intent_status(engine, event, "EVENT_CREATED") == "PENDING"
    assert delivery.plan_default(engine, event) is True
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT recipient_user_id,channel_kind,stage,simulated "
                "FROM notification_jobs WHERE event_id=:e"
            ),
            {"e": event},
        ).all()
    assert [(row.recipient_user_id, row.channel_kind, row.stage) for row in rows] == [
        (users["fo"], "INBOX", "INITIAL")
    ]
    assert all(row.simulated is False for row in rows)
    assert _intent_status(engine, event, "EVENT_CREATED") == "CONSUMED"
    assert delivery.plan_default(engine, event) is False


def test_plan_default_skips_muted_event(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"]})
    event = _create_event(bench)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE alert_events SET notification_muted=true WHERE id=:e"),
            {"e": event},
        )
    assert delivery.plan_default(engine, event) is False
    assert _intent_status(engine, event, "EVENT_CREATED") == "SKIPPED_MUTED"
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT count(*) FROM notification_jobs WHERE event_id=:e"), {"e": event}
        ).scalar_one()
    assert count == 0


def test_plan_recovery_originals_and_archive_owner(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"], "APP_OWNER": ["app"]})
    event = _create_event(bench)
    assert delivery.plan_default(engine, event) is True
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='RECOVERED', "
                "resolved_at=clock_timestamp() WHERE id=:e"
            ),
            {"e": event},
        )
        resource_id = conn.execute(
            text("SELECT resource_id FROM alert_events WHERE id=:e"), {"e": event}
        ).scalar_one()
        if resource_id is not None:
            conn.execute(
                text("UPDATE resources SET owner_id=:o WHERE id=:r"),
                {"o": users["app"], "r": resource_id},
            )
        enqueue_intent(
            conn,
            scope_id=scope,
            event_id=event,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="RECOVERED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{event}",
            payload={"event_id": str(event)},
        )
    assert delivery.plan_recovery(engine, event) is True
    with engine.connect() as conn:
        stages = conn.execute(
            text(
                "SELECT stage,recipient_user_id,channel_kind FROM notification_jobs "
                "WHERE event_id=:e ORDER BY stage,recipient_user_id"
            ),
            {"e": event},
        ).all()
    by_stage = {}
    for row in stages:
        by_stage.setdefault(row.stage, []).append(row.recipient_user_id)
    assert by_stage["INITIAL"] == [users["fo"]]
    assert by_stage["RECOVERY"] == [users["fo"]]
    assert by_stage["ARCHIVE"] == [users["app"]]
    assert all(row.channel_kind == "INBOX" for row in stages)
    assert _intent_status(engine, event, "EVENT_RECOVERED") == "CONSUMED"
    assert delivery.plan_recovery(engine, event) is False


def test_recovery_skips_when_no_eligible_recipients(bench):
    engine, scope = bench["engine"], bench["scope_a"]
    event = _create_event(bench)
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='RECOVERED', "
                "resolved_at=clock_timestamp() WHERE id=:e"
            ),
            {"e": event},
        )
        enqueue_intent(
            conn,
            scope_id=scope,
            event_id=event,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="RECOVERED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{event}",
            payload={"event_id": str(event)},
        )
    assert delivery.plan_recovery(engine, event) is False
    assert _intent_status(engine, event, "EVENT_RECOVERED") == "SKIPPED_NO_RECIPIENT"


def test_original_recipients_dedupes_initial_jobs(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"]})
    event = _create_event(bench)
    with engine.begin() as conn:
        # 同收件人跨渠道两条任务：DISTINCT 去重后恢复通知只发一次。
        conn.execute(
            text(
                """INSERT INTO notification_jobs
                (id,scope_id,event_id,recipient_user_id,channel_kind,simulated,provider_key)
                VALUES (:id,:s,:e,:u,'INBOX',false,'k1'),(:id2,:s,:e,:u,'WECOM',true,'k2')"""
            ),
            {"id": uuid4(), "id2": uuid4(), "s": scope, "e": event, "u": users["fo"]},
        )
    with engine.connect() as conn:
        assert resolve_original_recipients(conn, event) == [users["fo"]]


def test_plan_default_empty_ladder_marks_no_recipient(bench):
    engine = bench["engine"]
    event = _create_event(bench)
    assert delivery.plan_default(engine, event) is False
    assert _intent_status(engine, event, "EVENT_CREATED") == "SKIPPED_NO_RECIPIENT"


def test_plan_default_filters_ungranted_ladder_member(bench):
    """梯子按“有当值成员”选层，授权过滤在其后：成员缺 inbox.read 则整层滤空。"""
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"]})
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE user_roles SET role_id=(SELECT id FROM roles WHERE code='reader.a') "
                "WHERE user_id=:u"
            ),
            {"u": users["fo"]},
        )
    event = _create_event(bench, severity="P3")
    assert delivery.plan_default(engine, event) is False
    assert _intent_status(engine, event, "EVENT_CREATED") == "SKIPPED_NO_RECIPIENT"


def test_closed_event_intents_cancelled(bench):
    """评审 P1-1 回归：关闭事件的滞留 PENDING 意图消费即 CANCELLED 终态。"""
    engine = bench["engine"]
    event = _create_event(bench)
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='CLOSED', closed_at=clock_timestamp(), "
                "close_reason='RESOLVED_CONFIRMED' WHERE id=:e"
            ),
            {"e": event},
        )
        enqueue_intent(
            conn,
            scope_id=bench["scope_a"],
            event_id=event,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="CLOSED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{event}",
            payload={"event_id": str(event)},
        )
    assert delivery.plan_default(engine, event) is False
    assert delivery.plan_recovery(engine, event) is False
    assert _intent_status(engine, event, "EVENT_CREATED") == "CANCELLED"
    assert _intent_status(engine, event, "EVENT_RECOVERED") == "CANCELLED"


def test_plan_recovery_skips_muted(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"]})
    event = _create_event(bench)
    assert delivery.plan_default(engine, event) is True
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='RECOVERED', "
                "resolved_at=clock_timestamp(), notification_muted=true WHERE id=:e"
            ),
            {"e": event},
        )
        enqueue_intent(
            conn,
            scope_id=scope,
            event_id=event,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="RECOVERED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{event}",
            payload={"event_id": str(event)},
        )
    assert delivery.plan_recovery(engine, event) is False
    assert _intent_status(engine, event, "EVENT_RECOVERED") == "SKIPPED_MUTED"


def test_consume_pending_intents_mixed_types(bench):
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"]})
    created = _create_event(bench)
    recovered = _create_event(bench)
    assert delivery.plan_default(engine, recovered) is True
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='RECOVERED', "
                "resolved_at=clock_timestamp() WHERE id=:e"
            ),
            {"e": recovered},
        )
        enqueue_intent(
            conn,
            scope_id=scope,
            event_id=recovered,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="RECOVERED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{recovered}",
            payload={"event_id": str(recovered)},
        )
    assert delivery.consume_pending_intents(engine) == 2
    assert _intent_status(engine, created, "EVENT_CREATED") == "CONSUMED"
    assert _intent_status(engine, recovered, "EVENT_RECOVERED") == "CONSUMED"
    assert delivery.consume_pending_intents(engine) == 0


def test_recovery_jobs_delivered_on_recovered_event(bench):
    """评审后真实链修复：RECOVERY/ARCHIVE 任务在 RECOVERED 事件上放行投递，
    INITIAL 任务同场景取消（恢复竞态既有语义）。"""
    engine, scope, users = bench["engine"], bench["scope_a"], bench["users"]
    _groups(engine, scope, users, {"FIRST_ONCALL": ["fo"], "APP_OWNER": ["app"]})
    event = _create_event(bench)
    assert delivery.plan_default(engine, event) is True
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET lifecycle_status='RECOVERED', "
                "resolved_at=clock_timestamp() WHERE id=:e"
            ),
            {"e": event},
        )
        enqueue_intent(
            conn,
            scope_id=scope,
            event_id=event,
            intent_type="EVENT_RECOVERED",
            severity="P3",
            lifecycle_status="RECOVERED",
            source_still_firing=False,
            dedupe_key=f"recovered-test:{event}",
            payload={"event_id": str(event)},
        )
    assert delivery.plan_recovery(engine, event) is True
    delivery.process(engine)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT stage,status FROM notification_jobs WHERE event_id=:e "
                "ORDER BY stage"
            ),
            {"e": event},
        ).all()
    by_stage = {row.stage: row.status for row in rows}
    assert by_stage["RECOVERY"] == "SENT"
    assert by_stage["ARCHIVE"] == "SENT"
    assert by_stage["INITIAL"] == "CANCELLED"
