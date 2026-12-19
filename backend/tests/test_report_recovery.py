"""#32 恢复时长与关闭原因分布验证：真实 PG16，首次恢复窗口、原因未知单列、同口径下钻。"""

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import (
    NEWER,
    START,
    _alert,
    _seed_fresh_normal_metrics,
)
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _batch, _login, _post_webhook
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify
from tests.test_report_alerts import drilldown, grant_report, local_day_bounds, report

from app.domains.alert.service import process_available


def _seed(
    env,
    *,
    status,
    created_at,
    resolved_at=None,
    closed_at=None,
    close_reason=None,
    severity="P2",
):
    """合成 MANUAL 事件（绑定 res_a），用于可控的恢复/关闭时间与原因。"""
    event_id = uuid4()
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO alert_events(id, scope_id, source_type, title, source_key,
                identity_key, created_severity, current_severity, lifecycle_status,
                mapping_state, created_at, resource_id, resolved_at, closed_at, close_reason)
                VALUES (:id, :scope, 'MANUAL', '恢复复盘样例', 'manual', :identity, :severity,
                :severity, :status, 'BOUND', :created, :resource, :resolved, :closed, :reason)"""
            ),
            {
                "id": event_id,
                "scope": env["scope_a"],
                "identity": uuid4().hex,
                "severity": severity,
                "status": status,
                "created": created_at,
                "resource": env["res_a"]["id"],
                "resolved": resolved_at,
                "closed": closed_at,
                "reason": close_reason,
            },
        )
    return event_id


def test_recovery_window_and_close_reason_distribution(notify):
    env = notify
    grant_report(env, env["scope_a"], env["scope_b"])
    start, end = local_day_bounds(0)

    # 恢复样本：首次恢复落在窗口内（创建可早于窗口）
    _seed(
        env,
        status="RECOVERED",
        created_at=start + timedelta(hours=1),
        resolved_at=start + timedelta(hours=1, seconds=600),
    )
    _seed(
        env,
        status="RECOVERED",
        created_at=start - timedelta(hours=1),
        resolved_at=start + timedelta(hours=2),
    )
    # 排除：恢复发生在窗口之前；未恢复
    _seed(
        env,
        status="RECOVERED",
        created_at=start - timedelta(hours=5),
        resolved_at=start - timedelta(hours=1),
    )
    _seed(env, status="FIRING", created_at=start + timedelta(hours=3))

    # 关闭原因按 closed_at 落入窗口统计；NULL（0009 之前的关闭）单列为原因未知
    old_day = start - timedelta(days=2)
    _seed(
        env,
        status="CLOSED",
        created_at=old_day,
        closed_at=start + timedelta(hours=1),
        close_reason="FALSE_POSITIVE",
    )
    _seed(
        env,
        status="CLOSED",
        created_at=old_day,
        closed_at=start + timedelta(hours=2),
        close_reason="DUPLICATE",
    )
    _seed(
        env,
        status="CLOSED",
        created_at=old_day,
        closed_at=start + timedelta(hours=3),
        close_reason="DUPLICATE",
        severity="P1",
    )
    _seed(
        env,
        status="CLOSED",
        created_at=start - timedelta(days=40),
        closed_at=start + timedelta(hours=4),
        close_reason=None,
    )
    _seed(
        env,
        status="CLOSED",
        created_at=old_day,
        closed_at=start - timedelta(minutes=1),
        close_reason="KNOWN_ISSUE",
    )

    body = report(env, start, end)
    assert body["recovery"] == {
        "avg_seconds": pytest.approx((600 + 10800) / 2),
        "sample_count": 2,
    }
    assert body["close_reasons"] == [
        {"reason": "DUPLICATE", "count": 2},
        {"reason": "FALSE_POSITIVE", "count": 1},
        {"reason": "UNKNOWN", "count": 1},
    ]

    # severity 过滤与卡片同口径：事件按 created_severity 过滤
    filtered = report(env, start, end, severity="P2")
    assert filtered["close_reasons"] == [
        {"reason": "DUPLICATE", "count": 1},
        {"reason": "FALSE_POSITIVE", "count": 1},
        {"reason": "UNKNOWN", "count": 1},
    ]
    assert filtered["recovery"]["sample_count"] == 2

    # 零样本：均值为 null，分布为空
    empty = report(env, start, end, scope=env["scope_b"])
    assert empty["recovery"] == {"avg_seconds": None, "sample_count": 0}
    assert empty["close_reasons"] == []

    # 原因下钻与分布同口径
    duplicates = drilldown(env, "close_reason", start, end, reason="DUPLICATE")
    assert duplicates["total"] == 2
    assert {item["close_reason"] for item in duplicates["items"]} == {"DUPLICATE"}
    unknown = drilldown(env, "close_reason", start, end, reason="UNKNOWN")
    assert unknown["total"] == 1
    assert unknown["items"][0]["close_reason"] is None
    assert drilldown(env, "close_reason", start, end, reason="KNOWN_ISSUE")["total"] == 0
    assert (
        drilldown(env, "close_reason", start, end, reason="DUPLICATE", severity="P2")["total"] == 1
    )
    closed = drilldown(env, "closed", start, end)
    assert {"close_reason", "resolved_at"} <= set(closed["items"][0])

    # 原因下钻必须带合法 reason
    for extra in ({"reason": "BOGUS"}, {}):
        response = env["client"].get(
            "/api/v1/reports/alerts/drilldown",
            params={
                "scope_id": env["scope_a"],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "metric": "close_reason",
                **extra,
            },
        )
        assert response.status_code == 422, response.text

    # reason 仅属于 close_reason 口径：其他 metric 携带 reason 一律 422
    for metric in ("created", "closed", "cohort_closed"):
        response = env["client"].get(
            "/api/v1/reports/alerts/drilldown",
            params={
                "scope_id": env["scope_a"],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "metric": metric,
                "reason": "DUPLICATE",
            },
        )
        assert response.status_code == 422, f"{metric}: {response.text}"


def test_first_recovery_survives_a_new_generation(disposal_env):
    """首次恢复口径：RECOVERED 后新代次另建事件，首个事件的 resolved_at 不被改写。"""
    env = disposal_env
    client = env["client"]
    engine = env["engine"]
    am_a = env["am_a"]
    res_a = env["res_a"]
    _seed_fresh_normal_metrics(engine, res_a["id"])
    labels = {"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"}

    def post(alert):
        assert (
            _post_webhook(client, am_a["id"], am_a["token_once"], _batch([alert])).status_code
            == 202
        )
        assert process_available(engine, limit=10) >= 1

    firing = _alert(
        fingerprint="rec-first",
        alertname="LatencyHigh",
        severity="P2",
        starts_at=START,
        extra_labels=labels,
    )
    resolved = _alert(
        fingerprint="rec-first",
        alertname="LatencyHigh",
        severity="P2",
        starts_at=START,
        status="resolved",
        extra_labels=labels,
    )
    post(firing)
    post(resolved)
    with engine.connect() as conn:
        first_id, first_resolved = conn.execute(
            text("SELECT id, resolved_at FROM alert_events WHERE lifecycle_status = 'RECOVERED'")
        ).one()
    assert first_resolved is not None

    newer = dict(firing)
    newer["startsAt"] = NEWER
    newer_resolved = dict(resolved)
    newer_resolved["startsAt"] = NEWER
    post(newer)
    post(newer_resolved)
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT resolved_at FROM alert_events WHERE id = :id"), {"id": first_id}
            ).scalar_one()
            == first_resolved
        )
        assert conn.execute(text("SELECT count(*) FROM alert_events")).scalar_one() == 2

    grant_report(env, env["scope_a"])
    _login(client, "duty.a1")
    start, end = local_day_bounds(0)
    body = report(env, start, end)
    assert body["recovery"]["sample_count"] == 2
