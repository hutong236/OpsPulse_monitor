"""#23 报表统计验证：真实 PG16，J10 数字样例、跨午夜、未结算与越权。"""

import json
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import _headers
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify

TZ = ZoneInfo("Asia/Shanghai")


def local_day_bounds(day_offset: int = 0) -> tuple[datetime, datetime]:
    day = (datetime.now(TZ) + timedelta(days=day_offset)).date()
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    return start, start + timedelta(days=1)


def _batch(env, received: datetime) -> UUID:
    batch = uuid4()
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO webhook_batches(id,am_id,received_at,version,payload,
            truncated_count,request_id,alert_count)
            SELECT :id,:am,:received,'4','[]'::jsonb,0,gen_random_uuid(),0
            FROM am_clusters WHERE id=:am"""),
            {"id": batch, "am": env["am_a"]["id"], "received": received},
        )
    return batch


def insert_raw(
    env,
    scope: UUID,
    received: datetime,
    *,
    bucket: str = "NEW_EVENT",
    source_status: str = "FIRING",
    receipt_scope: UUID | None = None,
    event_id: UUID | None = None,
    severity: str = "P2",
) -> UUID:
    batch = _batch(env, received)
    raw_id = uuid4()
    starts_exact = "2026-12-18T00:00:00Z"
    if bucket == "QUARANTINE":
        binding, reason = "QUARANTINE", "isolated"
    elif bucket == "TEST":
        binding, reason = "TEST", None
    else:
        binding, reason = "UNBOUND", None
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO raw_alerts(id,batch_id,item_index,received_at,receipt_scope_id,
            scope_id,source_key,identity_key,source_status,starts_at,starts_at_exact,
            labels,annotations,severity,bucket,binding_state,isolation_reason,attempts,
            available_at,processed_at,event_id,truncation_flags,field_truncations)
            VALUES (:id,:batch,0,:received,:receipt,:scope,'e2e.prom',:identity,:status,
            :received,:starts_exact,'{}'::jsonb,'{}'::jsonb,:severity,:bucket,:binding,
            :reason,0,:received,CASE WHEN CAST(:bucket AS text) IN ('PENDING','DEAD_LETTER')
            THEN NULL ELSE :received END,
            :event_id,'{}'::text[],'{}'::jsonb)"""),
            {
                "id": raw_id,
                "batch": batch,
                "received": received,
                "receipt": receipt_scope or scope,
                "scope": scope,
                "identity": f"raw-{raw_id}",
                "status": source_status,
                "starts_exact": starts_exact,
                "severity": severity,
                "bucket": bucket,
                "binding": binding,
                "reason": reason,
                "event_id": event_id,
            },
        )
    return raw_id


def grant_report(env, *scopes, raw_read: bool = False):
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code IN ('report.read','alert.read')
            ON CONFLICT DO NOTHING"""),
            {"role": env["duty_role_id"]},
        )
        for scope in scopes:
            db.execute(
                text(
                    "INSERT INTO role_scopes(role_id,scope_id) VALUES (:role,:scope) "
                    "ON CONFLICT DO NOTHING"
                ),
                {"role": env["duty_role_id"], "scope": scope},
            )
        if raw_read:
            db.execute(
                text("""INSERT INTO role_permissions(role_id,permission_id)
                SELECT :role,id FROM permissions WHERE code='raw.read'
                ON CONFLICT DO NOTHING"""),
                {"role": env["duty_role_id"]},
            )


def create_bound(env, severity):
    response = env["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={
            "title": f"Report {severity}",
            "severity": severity,
            "resource_id": env["res_a"]["id"],
            "node_ids": [env["node_a"]],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def close_via_api(env, event_id):
    detail = env["client"].get(f"/api/v1/alerts/{event_id}").json()
    response = env["client"].post(
        f"/api/v1/alerts/{event_id}/close",
        headers=_headers(env["csrf"], detail["version"]),
        json={"reason": "RESOLVED_CONFIRMED", "description": "报表样例"},
    )
    assert response.status_code == 200, response.text


def report(env, start, end, scope=None, **extra):
    response = env["client"].get(
        "/api/v1/reports/alerts",
        params={
            "scope_id": scope or env["scope_a"],
            "start": start.isoformat(),
            "end": end.isoformat(),
            **extra,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def drilldown(env, metric, start, end, scope=None, **extra):
    response = env["client"].get(
        "/api/v1/reports/alerts/drilldown",
        params={
            "scope_id": scope or env["scope_a"],
            "start": start.isoformat(),
            "end": end.isoformat(),
            "metric": metric,
            **extra,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_j10_numbers_and_unsettled(notify):
    grant_report(notify, notify["scope_a"])
    start, end = local_day_bounds(0)
    received = datetime.now(TZ).replace(hour=10, minute=0)
    # 5 firing：2 条导致新自动事件，其余为合并/陈旧/关闭仍活动
    for bucket in ("NEW_EVENT", "NEW_EVENT", "MERGED", "STALE", "CLOSED_ACTIVE"):
        insert_raw(notify, notify["scope_a"], received, bucket=bucket)
    # resolved 与人工不参与压缩率
    insert_raw(notify, notify["scope_a"], received, source_status="RESOLVED", bucket="RESOLVED")

    # 事件：今日创建 3（2 人工登记模拟自动+1 人工），关闭其中 2；另 3 条昨日创建今日关闭
    same_day = [create_bound(notify, "P4") for _ in range(2)]
    open_today = create_bound(notify, "P3")
    historical = [create_bound(notify, "P4") for _ in range(3)]
    for event in same_day + historical:
        close_via_api(notify, event)
    yesterday = datetime.now(TZ) - timedelta(days=1)
    with notify["engine"].begin() as db:
        for event in historical:
            db.execute(
                text("UPDATE alert_events SET created_at=:at WHERE id=:id"),
                {"at": yesterday, "id": event},
            )

    body = report(notify, start, end)
    assert body["created_count"] == 3
    assert body["closed_throughput"] == 5
    assert body["cohort_closed"] == 2
    assert body["completion_rate"] == pytest.approx(0.6667)
    assert body["raw_firing_count"] == 5
    assert body["new_event_raw_count"] == 2
    assert body["compression_rate"] == pytest.approx(0.6)
    assert body["settled"] is True
    assert body["buckets"]["pending"] == 0
    assert body["buckets"]["dead_letter"] == 0

    # 下钻三口径与计数同谓词
    created_page = drilldown(notify, "created", start, end)
    assert created_page["total"] == 3
    closed_page = drilldown(notify, "closed", start, end)
    assert closed_page["total"] == 5
    cohort_page = drilldown(notify, "cohort_closed", start, end)
    assert cohort_page["total"] == 2
    created_ids = {item["id"] for item in created_page["items"]}
    cohort_ids = {item["id"] for item in cohort_page["items"]}
    assert cohort_ids <= created_ids
    assert open_today in created_ids
    assert len(created_ids & {item["id"] for item in closed_page["items"]}) == 2

    # B3：TEST 回执不入业务报表口径，两条路径一致
    insert_raw(notify, notify["scope_a"], received, bucket="TEST")
    unfiltered = report(notify, start, end)
    assert unfiltered["raw_firing_count"] == 5
    assert sum(unfiltered["buckets"].values()) + unfiltered["new_event_raw_count"] == 5
    filtered = report(notify, start, end, severity="P2")
    assert filtered["raw_firing_count"] == 5
    assert filtered["new_event_raw_count"] == 2
    assert filtered["compression_rate"] == pytest.approx(0.6)
    p4_only = report(notify, start, end, severity="P4")
    assert p4_only["raw_firing_count"] == 0
    assert p4_only["compression_rate"] is None

    # 未结算：昨日窗口放入 PENDING 与 DEAD_LETTER firing
    past_start, past_end = local_day_bounds(-1)
    insert_raw(notify, notify["scope_a"], past_start + timedelta(hours=1), bucket="PENDING")
    insert_raw(notify, notify["scope_a"], past_start + timedelta(hours=2), bucket="DEAD_LETTER")
    past = report(notify, past_start, past_end)
    assert past["raw_firing_count"] == 2
    assert past["new_event_raw_count"] == 0
    assert past["settled"] is False
    assert past["buckets"]["pending"] == 1
    assert past["buckets"]["dead_letter"] == 1
    assert past["compression_rate"] == pytest.approx(1.0)


def test_cross_midnight_half_open_and_quarantine(notify):
    grant_report(notify, notify["scope_a"])
    start, end = local_day_bounds(0)
    window_start = start - timedelta(hours=1)
    window_end = start + timedelta(hours=1)
    # 恰在窗口起点：计入；恰在终点：半开排除
    insert_raw(notify, notify["scope_a"], window_start, bucket="NEW_EVENT")
    insert_raw(notify, notify["scope_a"], window_end, bucket="NEW_EVENT")
    from app.domains.identity.catalog import QUARANTINE_SCOPE_ID

    insert_raw(
        notify,
        notify["scope_a"],
        window_start + timedelta(minutes=1),
        bucket="QUARANTINE",
        receipt_scope=QUARANTINE_SCOPE_ID,
    )

    body = report(notify, window_start, window_end)
    assert body["raw_firing_count"] == 1
    assert body["new_event_raw_count"] == 1
    assert body["compression_rate"] == pytest.approx(0.0)

    # 事件创建恰在终点同样排除
    response = notify["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(notify["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"title": "Edge", "severity": "P4", "node_ids": [notify["node_a"]]},
    )
    assert response.status_code == 201
    with notify["engine"].begin() as db:
        db.execute(
            text("UPDATE alert_events SET created_at=:at WHERE id=:id"),
            {"at": window_end, "id": response.json()["id"]},
        )
    page = drilldown(notify, "created", window_start, window_end)
    assert page["total"] == 0


def test_zero_denominator_null_and_denied(notify):
    grant_report(notify, notify["scope_a"])
    start, end = local_day_bounds(0)
    # 授权但无任何事件与 raw 的 scope：比例返回 null 而非 0
    empty_scope = str(uuid4())
    with notify["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO scopes(id,code,name,kind,enabled)
            VALUES (:id,'rpt-empty','报表空范围','BUSINESS',true)"""),
            {"id": empty_scope},
        )
        db.execute(
            text(
                "INSERT INTO role_scopes(role_id,scope_id) VALUES (:role,:scope) "
                "ON CONFLICT DO NOTHING"
            ),
            {"role": notify["duty_role_id"], "scope": empty_scope},
        )
    body = report(notify, start, end, empty_scope)
    assert body["created_count"] == 0
    assert body["completion_rate"] is None
    assert body["raw_firing_count"] == 0
    assert body["compression_rate"] is None

    # 未授权 scope 默认拒绝并审计
    response = notify["client"].get(
        "/api/v1/reports/alerts",
        params={
            "scope_id": notify["scope_b"],
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    )
    assert response.status_code == 403
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='report.alerts' AND result='DENIED'"
                )
            )
            >= 1
        )

    # 窗口非法 422：倒置与 naive datetime
    bad = notify["client"].get(
        "/api/v1/reports/alerts",
        params={
            "scope_id": notify["scope_a"],
            "start": end.isoformat(),
            "end": start.isoformat(),
        },
    )
    assert bad.status_code == 422
    naive = notify["client"].get(
        "/api/v1/reports/alerts",
        params={
            "scope_id": notify["scope_a"],
            "start": "2026-12-18T00:00:00",
            "end": end.isoformat(),
        },
    )
    assert naive.status_code == 422


def test_drilldown_requires_alert_read_and_raw_needs_global(notify):
    grant_report(notify, notify["scope_a"])
    start, end = local_day_bounds(0)
    insert_raw(notify, notify["scope_a"], start + timedelta(minutes=5), bucket="NEW_EVENT")
    create_bound(notify, "P4")

    # drilldown 需要成对 alert.read：临时移除后 403
    with notify["engine"].begin() as db:
        db.execute(
            text("""DELETE FROM role_permissions WHERE role_id=:role AND permission_id IN
            (SELECT id FROM permissions WHERE code='alert.read')"""),
            {"role": notify["duty_role_id"]},
        )
    denied = notify["client"].get(
        "/api/v1/reports/alerts/drilldown",
        params={
            "scope_id": notify["scope_a"],
            "start": start.isoformat(),
            "end": end.isoformat(),
            "metric": "created",
        },
    )
    assert denied.status_code == 403
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='report.drilldown' AND result='DENIED'"
                )
            )
            >= 1
        )
    assert report(notify, start, end)["created_count"] == 1  # 报表本身只需 report.read
    with notify["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code='alert.read'"""),
            {"role": notify["duty_role_id"]},
        )
    restored = drilldown(notify, "created", start, end)
    assert restored["total"] == 1

    # raw 明细：无全局 raw.read → 403；授权后可见，隔离范围 raw 不出现
    quarantined = notify["client"].get(
        "/api/v1/reports/raw-deliveries",
        params={
            "scope_id": notify["scope_a"],
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    )
    assert quarantined.status_code == 403
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='report.raw_deliveries' AND result='DENIED'"
                )
            )
            >= 1
        )
    grant_report(notify, notify["scope_a"], raw_read=True)
    from app.domains.identity.catalog import QUARANTINE_SCOPE_ID

    insert_raw(
        notify,
        notify["scope_a"],
        start + timedelta(minutes=6),
        bucket="QUARANTINE",
        receipt_scope=QUARANTINE_SCOPE_ID,
    )
    listed = notify["client"].get(
        "/api/v1/reports/raw-deliveries",
        params={
            "scope_id": notify["scope_a"],
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    )
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["bucket"] == "NEW_EVENT"
    assert payload["cursor"] is None
    assert "labels" not in payload["items"][0]
    assert json.dumps(payload).count("quarantine") == 0


def test_report_performance_baseline(notify):
    grant_report(notify, notify["scope_a"])
    start, end = local_day_bounds(0)
    received = datetime.now(TZ).replace(hour=9, minute=0)
    for index in range(20):
        insert_raw(
            notify,
            notify["scope_a"],
            received + timedelta(minutes=index),
            bucket="NEW_EVENT" if index % 2 else "MERGED",
        )
    started = datetime.now(TZ)
    body = report(notify, start, end)
    elapsed = (datetime.now(TZ) - started).total_seconds()
    assert body["raw_firing_count"] == 20
    # 运行门槛 P95≤3s 的本地单次基准（非容量承诺）
    assert elapsed < 3.0
