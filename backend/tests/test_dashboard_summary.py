"""#22 工作台摘要验证：真实 PG16，同一快照、卡片=列表一致、静默窗口口径。"""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import _headers
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify

BASE = "/api/v1/dashboard/summary"
TZ = ZoneInfo("Asia/Shanghai")
FRESH = datetime.now(UTC).isoformat()


def grant_dashboard(env, *scopes):
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code='dashboard.read'"""),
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


def make_resource(env, name, *, status="UNKNOWN", evidence="[]", critical_target=False):
    resource_id = str(uuid4())
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO resources(id,scope_id,name,type,ip,owner_id,environment,enabled)
            VALUES (:id,:scope,:name,'node',NULL,NULL,'prod',true)"""),
            {"id": resource_id, "scope": env["scope_a"], "name": name},
        )
        db.execute(
            text("""INSERT INTO resource_health(resource_id,scope_id,status,observed_at,
            freshness,metrics_observed_at,metrics,active_source_evidence)
            VALUES (:id,:scope,:status,now(),
                CASE WHEN :status = 'UNKNOWN' THEN 'MISSING' ELSE 'FRESH' END,
                CASE WHEN :status IN ('NORMAL','WARNING','CRITICAL') THEN now() END,
                CAST(:metrics AS jsonb), CAST(:evidence AS jsonb))"""),
            {
                "id": resource_id,
                "scope": env["scope_a"],
                "status": status,
                "metrics": json.dumps(
                    {
                        "cpu": {"observed_at": FRESH, "value": 10.0},
                        "memory": {"observed_at": FRESH, "value": 20.0},
                        "up": {"observed_at": FRESH, "value": 1.0},
                    }
                ),
                "evidence": evidence,
            },
        )
        if critical_target:
            # 一个 prom target 只能绑定一个资源：为该资源克隆独立 target
            target_id = str(uuid4())
            instance = f"dash-{uuid4().hex[:8]}:9100"
            db.execute(
                text("""INSERT INTO prom_targets(id,prom_id,scope_id,job,instance)
                SELECT :tid,t.prom_id,:scope,'node',:instance
                FROM resource_targets rt JOIN prom_targets t ON t.id=rt.target_id
                WHERE rt.resource_id=:source AND rt.deleted_at IS NULL LIMIT 1"""),
                {
                    "tid": target_id,
                    "scope": env["scope_a"],
                    "instance": instance,
                    "source": env["res_a"]["id"],
                },
            )
            db.execute(
                text("""INSERT INTO resource_targets(id,scope_id,resource_id,prom_id,target_id,
                job,instance,scrape_interval_seconds,created_at)
                SELECT gen_random_uuid(),:scope,:id,t.prom_id,:tid,'node',:instance,3600,now()
                FROM resource_targets t WHERE t.resource_id=:source AND t.deleted_at IS NULL
                LIMIT 1"""),
                {
                    "scope": env["scope_a"],
                    "id": resource_id,
                    "tid": target_id,
                    "instance": instance,
                    "source": env["res_a"]["id"],
                },
            )
    return resource_id


def evidence(severity):
    return json.dumps(
        [
            {
                "source_state": "ACTIVE",
                "severity": severity,
                "source_type": "MANUAL",
                "lifecycle_status": "FIRING",
            }
        ]
    )


def create_bound(env, severity):
    response = env["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={
            "title": f"Synthetic {severity}",
            "severity": severity,
            "resource_id": env["res_a"]["id"],
            "node_ids": [env["node_a"]],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def summary(env, scope=None):
    response = env["client"].get(BASE, params={"scope_id": scope or env["scope_a"]})
    assert response.status_code == 200, response.text
    return response.json()


def alert_total(env, **params):
    query = {"scope_id": env["scope_a"], "page_size": "1", **params}
    response = env["client"].get("/api/v1/alerts", params=query)
    assert response.status_code == 200, response.text
    return response.json()["total"]


def test_r01_recovery_and_consistency(notify):
    grant_dashboard(notify, notify["scope_a"])
    # critical 资源带监控目标：恢复前 metrics_observed_at 为空走证据路径（CRITICAL），
    # 恢复后补新鲜 metrics 走落库状态路径（NORMAL）
    critical = make_resource(
        notify, "dash-critical", status="UNKNOWN", evidence=evidence("P1"), critical_target=True
    )
    make_resource(notify, "dash-warning", status="UNKNOWN", evidence=evidence("P3"))
    make_resource(notify, "dash-normal", status="NORMAL", critical_target=True)
    make_resource(notify, "dash-unknown", status="UNKNOWN")
    p1 = create_bound(notify, "P1")
    with notify["engine"].begin() as db:
        db.execute(
            text("UPDATE alert_events SET resource_id=:r WHERE id=:id"),
            {"r": critical, "id": p1},
        )
    create_bound(notify, "P3")

    body = summary(notify)
    assert body["resource_total"] == 5
    assert body["health_rate"] == pytest.approx(1 / 5)
    assert body["active_total"] == 2
    assert body["muted_active"] == 0
    assert body["actionable_active"] == 2
    assert body["pending_archive"] == 0
    assert body["closed_source_active"] == 0
    assert body["risk_objects"][0]["resource_id"] == critical
    assert body["risk_objects"][0]["effective_status"] == "CRITICAL"
    assert body["latest_alerts"][0]["severity"] == "P1"

    # 卡片与告警中心筛选 count 同口径（FR-DASH-03）
    assert alert_total(notify, lifecycle="FIRING,PROCESSING") == body["active_total"]
    assert alert_total(notify, lifecycle="FIRING,PROCESSING", muted="true") == body["muted_active"]
    assert (
        alert_total(notify, lifecycle="FIRING,PROCESSING", muted="false")
        == body["actionable_active"]
    )
    assert alert_total(notify, lifecycle="RECOVERED") == body["pending_archive"]
    assert alert_total(notify, residual="true") == body["closed_source_active"]

    # 严重 P1 恢复且采集新鲜：健康率 20%→40%、活动 2→1、待归档 0→1
    client = notify["client"]
    detail = client.get(f"/api/v1/alerts/{p1}").json()
    recovered = client.post(
        f"/api/v1/alerts/{p1}/recover", headers=_headers(notify["csrf"], detail["version"])
    )
    assert recovered.status_code == 200, recovered.text
    with notify["engine"].begin() as db:
        db.execute(
            text("""UPDATE resource_health SET status='NORMAL',
            active_source_evidence='[]'::jsonb, metrics_observed_at=now(),
            metrics=CAST(:m AS jsonb) WHERE resource_id=:r"""),
            {
                "m": json.dumps(
                    {
                        "cpu": {"observed_at": FRESH, "value": 10.0},
                        "memory": {"observed_at": FRESH, "value": 20.0},
                        "up": {"observed_at": FRESH, "value": 1.0},
                    }
                ),
                "r": critical,
            },
        )
    body = summary(notify)
    assert body["health_rate"] == pytest.approx(2 / 5)
    assert body["active_total"] == 1
    assert body["pending_archive"] == 1

    # 归档改变生命周期，不再改变健康率
    detail = client.get(f"/api/v1/alerts/{p1}").json()
    closed = client.post(
        f"/api/v1/alerts/{p1}/close",
        headers=_headers(notify["csrf"], detail["version"]),
        json={"reason": "RESOLVED_CONFIRMED", "description": "归档"},
    )
    assert closed.status_code == 200, closed.text
    body = summary(notify)
    assert body["health_rate"] == pytest.approx(2 / 5)
    assert body["pending_archive"] == 0
    assert body["closed_source_active"] == 0


def test_r02_muted_counts_and_drilldown(notify):
    grant_dashboard(notify, notify["scope_a"])
    create_bound(notify, "P1")
    now = datetime.now(UTC)
    response = notify["client"].post(
        "/api/v1/notification-windows",
        headers={**_headers(notify["csrf"]), "Idempotency-Key": str(uuid4())},
        json={
            "scope_id": notify["scope_a"],
            "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
            "matchers": {"severity": "P1"},
        },
    )
    assert response.status_code == 201, response.text

    body = summary(notify)
    assert body["active_total"] == 1
    assert body["muted_active"] == 1
    assert body["actionable_active"] == 0
    # 静默不隐藏活动，健康证据不受静默影响（D07 边界：资源仍严重）
    assert body["health_rate"] == pytest.approx(0.0)
    assert body["risk_objects"][0]["effective_status"] == "CRITICAL"

    assert alert_total(notify, lifecycle="FIRING,PROCESSING", muted="true") == 1
    assert alert_total(notify, lifecycle="FIRING,PROCESSING", muted="false") == 0

    # 静默与不活动生命周期、残留冲突 422
    for extra in (
        {"muted": "true", "lifecycle": "CLOSED"},
        {"muted": "true", "lifecycle": "RECOVERED"},
        {"muted": "false", "residual": "true"},
    ):
        response = notify["client"].get(
            "/api/v1/alerts", params={"scope_id": notify["scope_a"], **extra}
        )
        assert response.status_code == 422, extra

    # 窗口过期后回到未静默
    with notify["engine"].begin() as db:
        db.execute(text("UPDATE notification_windows SET ends_at=now()-make_interval(secs=>1)"))
    body = summary(notify)
    assert body["muted_active"] == 0
    assert body["actionable_active"] == 1


def test_trend_natural_days_and_latest(notify):
    grant_dashboard(notify, notify["scope_a"])
    first = create_bound(notify, "P4")
    extra = create_bound(notify, "P4")
    yesterday_noon = datetime.now(TZ).replace(
        hour=12, minute=0, second=0, microsecond=0
    ) - timedelta(days=1)
    with notify["engine"].begin() as db:
        db.execute(
            text("UPDATE alert_events SET created_at=:at WHERE id=:id"),
            {"at": yesterday_noon.astimezone(UTC), "id": extra},
        )
    body = summary(notify)
    assert len(body["trend_7d"]) == 7
    assert body["trend_7d"][-1]["date"] == datetime.now(TZ).date().isoformat()
    assert body["trend_7d"][-1]["created"] == 1
    assert body["trend_7d"][-2]["created"] == 1
    assert body["trend_7d"][-2]["date"] == yesterday_noon.date().isoformat()
    assert sum(day["created"] for day in body["trend_7d"]) == 2
    assert body["latest_alerts"][0]["id"] == first


def test_empty_scope_health_null_and_denied(notify):
    grant_dashboard(notify, notify["scope_a"], notify["scope_b"])
    # scope_b 夹具自带 1 个无告警资源：健康率为 0.0 而非 null，跨 scope 不聚合
    body = summary(notify, notify["scope_b"])
    assert body["resource_total"] == 1
    assert body["health_rate"] == pytest.approx(0.0)
    assert body["active_total"] == 0
    assert body["trend_7d"][-1]["created"] == 0

    # 授权但无任何资源的 scope：health_rate 为 null，不冒充 0 或 100%
    empty_scope = str(uuid4())
    with notify["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO scopes(id,code,name,kind,enabled)
            VALUES (:id,'dash-empty','空范围','BUSINESS',true)"""),
            {"id": empty_scope},
        )
        db.execute(
            text(
                "INSERT INTO role_scopes(role_id,scope_id) VALUES (:role,:scope) "
                "ON CONFLICT DO NOTHING"
            ),
            {"role": notify["duty_role_id"], "scope": empty_scope},
        )
    body = summary(notify, empty_scope)
    assert body["resource_total"] == 0
    assert body["health_rate"] is None
    assert body["active_total"] == 0

    # 未授权 scope 默认拒绝并审计
    with notify["engine"].begin() as db:
        db.execute(
            text("DELETE FROM role_scopes WHERE role_id=:role AND scope_id=:scope"),
            {"role": notify["duty_role_id"], "scope": notify["scope_a"]},
        )
    response = notify["client"].get(BASE, params={"scope_id": notify["scope_a"]})
    assert response.status_code == 403
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='dashboard.summary' AND result='DENIED'"
                )
            )
            >= 1
        )


def test_summary_performance_baseline(notify):
    grant_dashboard(notify, notify["scope_a"])
    for index in range(6):
        make_resource(notify, f"bulk-{index}", status="UNKNOWN")
    started = datetime.now(UTC)
    body = summary(notify)
    elapsed = (datetime.now(UTC) - started).total_seconds()
    assert body["resource_total"] == 7
    # 运行门槛 P95≤3s 的本地单次基准（非容量承诺）
    assert elapsed < 3.0


def test_low_health_guidance_follows_configured_threshold(notify):
    """FR-DASH-08：健康率低于阈值时触发引导；阈值取自系统配置；无资源范围为 null。"""
    from tests.test_admin_ops import _fresh_client, _login_as
    from tests.test_identity_security import PASSWORD

    env = notify
    grant_dashboard(env, env["scope_a"])
    make_resource(env, "guidance-normal", status="NORMAL")
    # 严重资源用证据路径造数（与 test_r01 同法）：工作台与资源列表共享同一有效状态口径
    make_resource(env, "guidance-critical", status="UNKNOWN", evidence=evidence("P1"))

    # 缺省阈值 0.8：scope_a 含严重资源，健康率低于阈值 → 触发
    body = summary(env)
    rate = body["health_rate"]
    assert rate is not None and rate < 0.8
    assert body["low_health"] == {"threshold": 0.8, "triggered": True}

    # 与卡片下钻同口径：引导链接到资源列表 status=CRITICAL，计数与列表一致
    critical = env["client"].get(
        "/api/v1/resources",
        params={"scope_id": env["scope_a"], "status": "CRITICAL", "page_size": "1"},
    )
    assert critical.status_code == 200, critical.text
    assert critical.json()["total"] >= 1

    # 阈值可配：低于实际健康率不触发；等于实际健康率（严格小于）不触发；高于则触发
    admin_client = _fresh_client(env)
    csrf = _login_as(admin_client, "root.admin", PASSWORD)["csrf_token"]
    lowered = admin_client.patch(
        "/api/v1/admin/settings",
        json={"low_health_threshold": 0.0},
        headers=_headers(csrf, 0),
    )
    assert lowered.status_code == 200, lowered.text
    assert summary(env)["low_health"] == {"threshold": 0.0, "triggered": False}
    exact = admin_client.patch(
        "/api/v1/admin/settings",
        json={"low_health_threshold": rate},
        headers=_headers(csrf, 1),
    )
    assert exact.status_code == 200, exact.text
    assert summary(env)["low_health"] == {"threshold": rate, "triggered": False}
    raised = admin_client.patch(
        "/api/v1/admin/settings",
        json={"low_health_threshold": 1.0},
        headers=_headers(csrf, 2),
    )
    assert raised.status_code == 200, raised.text
    assert summary(env)["low_health"] == {"threshold": 1.0, "triggered": rate < 1.0}

    # 无任何资源的 scope：health_rate 与引导均为 null
    empty_scope = str(uuid4())
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO scopes(id,code,name,kind,enabled)
            VALUES (:id,'dash-guidance-empty','引导空范围','BUSINESS',true)"""),
            {"id": empty_scope},
        )
        db.execute(
            text(
                "INSERT INTO role_scopes(role_id,scope_id) VALUES (:role,:scope) "
                "ON CONFLICT DO NOTHING"
            ),
            {"role": env["duty_role_id"], "scope": empty_scope},
        )
    assert summary(env, empty_scope)["low_health"] is None
