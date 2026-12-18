"""告警处置、显式 5 分钟同域聚合、并发认领、源残留与资源健康联动测试。

全部基于真实 PostgreSQL 16 与真实 Alertmanager，禁止 skip/xfail。
覆盖：E2E-02、E2E-03、E2E-11、T12、DD-T08。
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from tests.test_alert_eventization import (
    NEWER,
    START,
    _free_port,
    _post_am,
    _prom_and_keep,
    _server_settings,
    _wait_raw,
    _write_config,
)
from tests.test_alertmanager_webhook import (
    AM_PORT,
    TEST_IP,
    ScriptedProbe,
    _alertmanager_binary,
    _am,
    _batch,
    _ensure_alias,
    _headers,
    _login,
    _make_cert,
    _operator,
    _post_webhook,
    _prom,
    _settings,
    _spawn,
    _wait_https,
)
from tests.test_identity_security import PASSWORD, reset_identity

from app.domains.alert.service import process_available
from app.main import create_app


def _alert(
    *,
    fingerprint: str,
    alertname: str,
    severity: str,
    starts_at: str,
    status: str = "firing",
    extra_labels: dict[str, str] | None = None,
) -> dict:
    labels = {"alertname": alertname, "severity": severity}
    if extra_labels:
        labels.update(extra_labels)
    item: dict = {
        "status": status,
        "fingerprint": fingerprint,
        "labels": labels,
        "annotations": {"summary": f"{alertname} summary"},
        "startsAt": starts_at,
    }
    if status == "resolved":
        item["endsAt"] = "2026-12-18T00:05:00Z"
    return item


def _if_match(csrf: str, version: int) -> dict[str, str]:
    headers = _headers(csrf)
    headers["If-Match"] = f'"{version}"'
    return headers


def _create_bound_resource(
    client: TestClient,
    csrf: str,
    scope_id: str,
    prom_id: str,
    *,
    name: str,
    job: str,
    instance: str,
) -> dict:
    target = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets",
        json={"scope_id": scope_id, "job": job, "instance": instance},
        headers=_headers(csrf),
    )
    assert target.status_code == 201, target.text
    mapping = client.post(
        f"/api/v1/integrations/prometheus/{prom_id}/targets/{target.json()['id']}/mappings",
        json={"map_label": "node"},
        headers=_headers(csrf),
    )
    assert mapping.status_code == 201, mapping.text
    resource = client.post(
        "/api/v1/resources",
        json={
            "scope_id": scope_id,
            "name": name,
            "type": "node",
            "ip": "10.20.0.10",
            "owner_id": None,
            "environment": "prod",
            "enabled": True,
            "target_id": target.json()["id"],
        },
        headers=_headers(csrf),
    )
    assert resource.status_code == 201, resource.text
    return resource.json()


def _seed_fresh_normal_metrics(engine, resource_id: str) -> None:
    now_iso = datetime.now(UTC).isoformat()
    metrics = {
        "cpu": {"value": "12", "observed_at": now_iso, "fresh": True, "unit": "percent"},
        "memory": {"value": "25", "observed_at": now_iso, "fresh": True, "unit": "percent"},
        "up": {"value": "1", "observed_at": now_iso, "fresh": True, "unit": "up"},
    }
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE resource_health
                SET status = 'NORMAL',
                    freshness = 'FRESH',
                    metrics_observed_at = now(),
                    metrics = CAST(:metrics AS jsonb),
                    last_good_metrics = CAST(:metrics AS jsonb),
                    reason = '{"codes":[]}'::jsonb,
                    refresh_error_code = NULL
                WHERE resource_id = :id
                """
            ),
            {"id": resource_id, "metrics": json.dumps(metrics)},
        )


def _create_user_with_role(
    client: TestClient,
    admin_csrf: str,
    *,
    username: str,
    display_name: str,
    role_id: str,
) -> dict:
    resp = client.post(
        "/api/v1/admin/users",
        json={
            "username": username,
            "display_name": display_name,
            "password": PASSWORD,
            "role_ids": [role_id],
        },
        headers=_headers(admin_csrf),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture()
def disposal_env(migrated_database_url: str):
    reset_identity(migrated_database_url)
    application = create_app(_settings(migrated_database_url))
    application.state.probe = ScriptedProbe()
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(application) as client:
        ops, scope_a = _operator(client, engine)
        am_a = _am(client, ops["csrf_token"], scope_a)
        prom_a = _prom_and_keep(client, ops["csrf_token"], scope_a, am_a)
        target_a = client.post(
            f"/api/v1/integrations/prometheus/{prom_a['id']}/targets",
            json={"scope_id": scope_a, "job": "node", "instance": f"{TEST_IP}:19090"},
            headers=_headers(ops["csrf_token"]),
        )
        assert target_a.status_code == 201, target_a.text
        map_a = client.post(
            f"/api/v1/integrations/prometheus/{prom_a['id']}/targets/{target_a.json()['id']}/mappings",
            json={"map_label": "node"},
            headers=_headers(ops["csrf_token"]),
        )
        assert map_a.status_code == 201, map_a.text
        client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))

        admin = _login(client, "root.admin")
        res_role_a = client.post(
            "/api/v1/admin/roles",
            json={
                "code": "res.mgr.a",
                "name": "资源管理A",
                "permission_codes": ["resource.manage", "resource.read"],
                "scope_ids": [scope_a],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert res_role_a.status_code == 201, res_role_a.text
        _create_user_with_role(
            client,
            admin["csrf_token"],
            username="res.mgr.a",
            display_name="资源管理员A",
            role_id=res_role_a.json()["id"],
        )
        client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
        rm_sess = _login(client, "res.mgr.a")
        res_a_resp = client.post(
            "/api/v1/resources",
            json={
                "scope_id": scope_a,
                "name": "web-node-a",
                "type": "node",
                "ip": "10.20.0.10",
                "owner_id": None,
                "environment": "prod",
                "enabled": True,
                "target_id": target_a.json()["id"],
            },
            headers=_headers(rm_sess["csrf_token"]),
        )
        assert res_a_resp.status_code == 201, res_a_resp.text
        res_a = res_a_resp.json()
        client.post("/api/v1/auth/logout", headers=_headers(rm_sess["csrf_token"]))
        admin = _login(client, "root.admin")
        scope_b = client.post(
            "/api/v1/admin/scopes",
            json={"code": "scope-b", "name": "业务系统B"},
            headers=_headers(admin["csrf_token"]),
        )
        assert scope_b.status_code == 201, scope_b.text
        scope_b_id = scope_b.json()["id"]

        # 为 scope_a 创建 duty 角色（含全部告警处置权限）和 readonly 角色（仅 alert.read）
        duty_role = client.post(
            "/api/v1/admin/roles",
            json={
                "code": "duty.a",
                "name": "值班A",
                "permission_codes": [
                    "alert.read",
                    "alert.claim",
                    "alert.assign",
                    "alert.handover",
                    "alert.note",
                    "alert.close",
                    "resource.read",
                ],
                "scope_ids": [scope_a],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert duty_role.status_code == 201, duty_role.text

        reader_role = client.post(
            "/api/v1/admin/roles",
            json={
                "code": "reader.a",
                "name": "只读A",
                "permission_codes": ["alert.read"],
                "scope_ids": [scope_a],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert reader_role.status_code == 201, reader_role.text

        duty_b_role = client.post(
            "/api/v1/admin/roles",
            json={
                "code": "duty.b",
                "name": "值班B",
                "permission_codes": [
                    "alert.read",
                    "alert.claim",
                    "alert.close",
                    "integration.manage",
                    "resource.manage",
                    "resource.read",
                ],
                "scope_ids": [scope_b_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert duty_b_role.status_code == 201, duty_b_role.text

        u1 = _create_user_with_role(
            client,
            admin["csrf_token"],
            username="duty.a1",
            display_name="值班甲",
            role_id=duty_role.json()["id"],
        )
        u2 = _create_user_with_role(
            client,
            admin["csrf_token"],
            username="duty.a2",
            display_name="值班乙",
            role_id=duty_role.json()["id"],
        )
        reader = _create_user_with_role(
            client,
            admin["csrf_token"],
            username="reader.a1",
            display_name="观察者",
            role_id=reader_role.json()["id"],
        )
        ub = _create_user_with_role(
            client,
            admin["csrf_token"],
            username="duty.b1",
            display_name="域B值班",
            role_id=duty_b_role.json()["id"],
        )

        # 在 scope_b 也建立独立 AM + Prom + Resource（用于验证跨 scope 绝不聚合）
        client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
        ub_sess = _login(client, "duty.b1")
        am_b = _am(client, ub_sess["csrf_token"], scope_b_id, name="am-b")
        prom_b = _prom(
            client,
            ub_sess["csrf_token"],
            scope_b_id,
            source="lab.prom.b",
        )
        bind_b = client.put(
            f"/api/v1/integrations/alertmanager/{am_b['id']}/prometheus",
            json={"prom_ids": [prom_b["id"]]},
            headers=_if_match(ub_sess["csrf_token"], int(am_b["version"])),
        )
        assert bind_b.status_code == 200, bind_b.text
        res_b = _create_bound_resource(
            client,
            ub_sess["csrf_token"],
            scope_b_id,
            prom_b["id"],
            name="web-node-b",
            job="node",
            instance=f"{TEST_IP}:19090",
        )
        client.post("/api/v1/auth/logout", headers=_headers(ub_sess["csrf_token"]))

        yield {
            "app": application,
            "client": client,
            "engine": engine,
            "url": migrated_database_url,
            "scope_a": scope_a,
            "scope_b": scope_b_id,
            "am_a": am_a,
            "am_b": am_b,
            "prom_a": prom_a,
            "prom_b": prom_b,
            "res_a": res_a,
            "res_b": res_b,
            "u1": u1,
            "u2": u2,
            "reader": reader,
            "ub": ub,
            "duty_role_id": duty_role.json()["id"],
        }
    engine.dispose()


def test_default_no_aggregation_and_explicit_5min_same_scope_aggregation(disposal_env) -> None:
    """D02 / E2E-03：默认不聚合；显式标签在 5 分钟内同域聚合，恰满 5 分钟不合并，绝不跨 scope。"""
    client = disposal_env["client"]
    engine = disposal_env["engine"]
    am_a = disposal_env["am_a"]
    am_b = disposal_env["am_b"]
    res_a = disposal_env["res_a"]
    res_b = disposal_env["res_b"]

    # 1. 默认不聚合：两条无 aggregation_group 的告警 -> 2 个独立事件
    a1 = _alert(
        fingerprint="noagg-1",
        alertname="CpuHigh",
        severity="P2",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    a2 = _alert(
        fingerprint="noagg-2",
        alertname="CpuSteal",
        severity="P2",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([a1, a2])).status_code == 202
    )
    assert process_available(engine, limit=10) == 2

    sess = _login(client, "duty.a1")
    events = client.get("/api/v1/alerts", params={"scope_id": disposal_env["scope_a"]}).json()
    assert events["total"] == 2

    # 2. 显式 5 分钟同域聚合：两条带 aggregation_group="db-pool" 的告警 -> 合并为 1 个事件
    g1 = _alert(
        fingerprint="agg-1",
        alertname="PoolBusy",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "db-pool",
        },
    )
    g2 = _alert(
        fingerprint="agg-2",
        alertname="PoolWait",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "db-pool",
        },
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([g1, g2])).status_code == 202
    )
    assert process_available(engine, limit=10) == 2

    p1_events = client.get(
        "/api/v1/alerts",
        params={"scope_id": disposal_env["scope_a"], "severity": "P1"},
    ).json()
    assert p1_events["total"] == 1
    agg_event_id = p1_events["items"][0]["id"]
    assert p1_events["items"][0]["repeat_count"] == 1
    assert p1_events["items"][0]["aggregation_key"] is not None
    members = client.get(f"/api/v1/alerts/{agg_event_id}/members").json()
    assert members["total"] == 2

    # 3. 恰满 5 分钟不合并：[created_at, created_at + 5min)
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE alert_events SET created_at = now() - interval '5 minutes' WHERE id = :id"
            ),
            {"id": agg_event_id},
        )
    g3 = _alert(
        fingerprint="agg-3",
        alertname="PoolTimeout",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "db-pool",
        },
    )
    assert _post_webhook(client, am_a["id"], am_a["token_once"], _batch([g3])).status_code == 202
    assert process_available(engine, limit=10) == 1
    p1_after = client.get(
        "/api/v1/alerts",
        params={"scope_id": disposal_env["scope_a"], "severity": "P1"},
    ).json()
    assert p1_after["total"] == 2

    # 4. 绝不跨 scope 聚合：scope_b 相同 aggregation_group="db-pool" 必须建在 scope_b 独立事件
    gb = _alert(
        fingerprint="agg-b1",
        alertname="PoolBusy",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_b["id"],
            "platform_source_id": "lab.prom.b",
            "aggregation_group": "db-pool",
        },
    )
    assert _post_webhook(client, am_b["id"], am_b["token_once"], _batch([gb])).status_code == 202
    assert process_available(engine, limit=10) == 1

    client.post("/api/v1/auth/logout", headers=_headers(sess["csrf_token"]))
    _login(client, "duty.b1")
    b_events = client.get("/api/v1/alerts", params={"scope_id": disposal_env["scope_b"]}).json()
    assert b_events["total"] == 1
    assert b_events["items"][0]["scope_id"] == disposal_env["scope_b"]


def test_partial_member_recovery_recalculates_severity_and_keeps_event_active(
    disposal_env,
) -> None:
    """T12 / DD-04：聚合事件部分成员恢复时按活动成员最高级别重算 current_severity，不提前恢复。"""
    client = disposal_env["client"]
    engine = disposal_env["engine"]
    am_a = disposal_env["am_a"]
    res_a = disposal_env["res_a"]

    m1 = _alert(
        fingerprint="part-1",
        alertname="DiskFull",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "storage-grp",
        },
    )
    m2 = _alert(
        fingerprint="part-2",
        alertname="InodeHigh",
        severity="P1",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "storage-grp",
        },
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([m1, m2])).status_code == 202
    )
    assert process_available(engine, limit=10) == 2

    _login(client, "duty.a1")
    ev = client.get("/api/v1/alerts").json()["items"][0]
    event_id = ev["id"]
    assert ev["created_severity"] == "P1"
    assert ev["severity"] == "P1"

    # 将第二个成员调整为 P3（验证 DD-04：m1 恢复后 current_severity 降为 P3）
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE alert_event_members SET severity = 'P3' WHERE identity_key = 'part-2'")
        )

    # m1 恢复，但 m2 仍 ACTIVE -> 事件不得提前 RECOVERED，current_severity 重算为 P3
    m1_res = _alert(
        fingerprint="part-1",
        alertname="DiskFull",
        severity="P1",
        status="resolved",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "storage-grp",
        },
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([m1_res])).status_code == 202
    )
    assert process_available(engine, limit=10) == 1

    after_partial = client.get(f"/api/v1/alerts/{event_id}").json()
    assert after_partial["lifecycle_status"] == "FIRING"
    assert after_partial["created_severity"] == "P1"
    assert after_partial["severity"] == "P3"
    assert after_partial["source_still_firing"] is True

    # m2 也恢复 -> 全部成员无 ACTIVE -> 事件转为 RECOVERED，source_still_firing=False
    m2_res = _alert(
        fingerprint="part-2",
        alertname="InodeHigh",
        severity="P1",
        status="resolved",
        starts_at=START,
        extra_labels={
            "platform_resource_id": res_a["id"],
            "platform_source_id": "lab.prom",
            "aggregation_group": "storage-grp",
        },
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([m2_res])).status_code == 202
    )
    assert process_available(engine, limit=10) == 1

    after_all = client.get(f"/api/v1/alerts/{event_id}").json()
    assert after_all["lifecycle_status"] == "RECOVERED"
    assert after_all["source_still_firing"] is False
    assert after_all["resolved_at"] is not None


def test_concurrent_claim_only_one_succeeds_across_threads(disposal_env) -> None:
    """FR-ALERT-03 / E2E-11：真实多线程 + 独立连接并发认领同一事件，严格仅 1 人成功，其余 409。"""
    app = disposal_env["app"]
    client = disposal_env["client"]
    engine = disposal_env["engine"]
    am_a = disposal_env["am_a"]
    res_a = disposal_env["res_a"]

    # 创建额外 3 个同域值班用户，共 5 人同时抢认领
    admin = _login(client, "root.admin")
    usernames = ["duty.a1", "duty.a2"]
    for idx in range(3, 6):
        uname = f"duty.a{idx}"
        _create_user_with_role(
            client,
            admin["csrf_token"],
            username=uname,
            display_name=f"值班{idx}",
            role_id=disposal_env["duty_role_id"],
        )
        usernames.append(uname)
    client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))

    firing = _alert(
        fingerprint="race-claim-1",
        alertname="CpuRace",
        severity="P1",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([firing])).status_code == 202
    )
    assert process_available(engine, limit=10) == 1

    sess = _login(client, "duty.a1")
    event = client.get("/api/v1/alerts").json()["items"][0]
    event_id = event["id"]
    initial_version = int(event["version"])
    client.post("/api/v1/auth/logout", headers=_headers(sess["csrf_token"]))

    barrier = threading.Barrier(len(usernames))

    def worker(uname: str) -> tuple[str, int, str | None]:
        with TestClient(app) as local_client:
            me = _login(local_client, uname)
            barrier.wait()
            resp = local_client.post(
                f"/api/v1/alerts/{event_id}/claim",
                json={},
                headers=_if_match(me["csrf_token"], initial_version),
            )
            owner = resp.json().get("owner_id") if resp.status_code == 200 else None
            return uname, resp.status_code, owner

    with ThreadPoolExecutor(max_workers=len(usernames)) as pool:
        results = list(pool.map(worker, usernames))

    successes = [r for r in results if r[1] == 200]
    conflicts = [r for r in results if r[1] == 409]
    assert len(successes) == 1, results
    assert len(conflicts) == len(usernames) - 1, results

    _login(client, "duty.a1")
    final_detail = client.get(f"/api/v1/alerts/{event_id}").json()
    assert final_detail["lifecycle_status"] == "PROCESSING"
    assert final_detail["owner_id"] == successes[0][2]
    assert final_detail["claimed_at"] is not None

    intents = client.get(f"/api/v1/alerts/{event_id}/notification-intents").json()
    intent_types = [item["intent_type"] for item in intents["items"]]
    assert "EVENT_CREATED" in intent_types
    assert intent_types.count("EVENT_CLAIMED") == 1


def test_disposal_workflow_assign_handover_notes_close_residual_and_generations(
    disposal_env,
) -> None:
    """E2E-11 / D06 / DD-T08 / FR-ALERT-04..06 / FR-EVT-03：完整处置流、源残留、代次与权限。"""
    client = disposal_env["client"]
    engine = disposal_env["engine"]
    am_a = disposal_env["am_a"]
    res_a = disposal_env["res_a"]
    u1 = disposal_env["u1"]
    u2 = disposal_env["u2"]
    ub = disposal_env["ub"]

    _seed_fresh_normal_metrics(engine, res_a["id"])

    # 1. 触发 P1 告警 -> 资源健康立即变为 CRITICAL（D04 / FR-EVT-05）
    firing = _alert(
        fingerprint="disp-1",
        alertname="CpuHigh",
        severity="P1",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([firing])).status_code == 202
    )
    assert process_available(engine, limit=10) == 1

    # 2. 只读角色尝试认领 -> 403；跨 scope 角色查看 -> 404
    reader_sess = _login(client, "reader.a1")
    event = client.get("/api/v1/alerts").json()["items"][0]
    event_id = event["id"]
    ver = int(event["version"])
    denied = client.post(
        f"/api/v1/alerts/{event_id}/claim",
        json={},
        headers=_if_match(reader_sess["csrf_token"], ver),
    )
    assert denied.status_code == 403
    client.post("/api/v1/auth/logout", headers=_headers(reader_sess["csrf_token"]))

    ub_sess = _login(client, "duty.b1")
    assert client.get(f"/api/v1/alerts/{event_id}").status_code == 404
    client.post("/api/v1/auth/logout", headers=_headers(ub_sess["csrf_token"]))

    # 3. 切回 duty.a1：检查资源健康已变 CRITICAL，检查排查建议不含“根因/root cause”
    s1 = _login(client, "duty.a1")
    res_detail = client.get(f"/api/v1/resources/{res_a['id']}").json()
    assert res_detail["health"]["status"] == "CRITICAL"
    assert len(res_detail["health"]["active_source_evidence"]) == 1

    sugg = client.get(f"/api/v1/alerts/{event_id}/suggestions").json()
    assert len(sugg["items"]) >= 1
    sugg_blob = json.dumps(sugg, ensure_ascii=False).lower()
    assert "根因" not in sugg_blob
    assert "root cause" not in sugg_blob

    # 缺失 If-Match -> 428；未知字段 -> 422
    assert (
        client.post(
            f"/api/v1/alerts/{event_id}/claim",
            json={},
            headers=_headers(s1["csrf_token"]),
        ).status_code
        == 428
    )
    assert (
        client.post(
            f"/api/v1/alerts/{event_id}/claim",
            json={"unexpected": True},
            headers=_if_match(s1["csrf_token"], ver),
        ).status_code
        == 422
    )

    # 4. 认领
    claimed = client.post(
        f"/api/v1/alerts/{event_id}/claim",
        json={},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert claimed.status_code == 200, claimed.text
    first_claimed_at = claimed.json()["claimed_at"]
    ver = int(claimed.json()["version"])

    # 5. 指派（跨域用户拒绝 422，同域成功且不改 owner_id/claimed_at）
    bad_assign = client.post(
        f"/api/v1/alerts/{event_id}/assign",
        json={"assignee_id": ub["id"], "reason": "cross-scope"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert bad_assign.status_code == 422
    assigned = client.post(
        f"/api/v1/alerts/{event_id}/assign",
        json={"assignee_id": u2["id"], "reason": "协助排查"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["assignee_id"] == u2["id"]
    assert assigned.json()["owner_id"] == u1["id"]
    assert assigned.json()["claimed_at"] == first_claimed_at
    ver = int(assigned.json()["version"])

    # 6. 交接（改 owner_id，严禁覆盖首次 claimed_at）
    handed = client.post(
        f"/api/v1/alerts/{event_id}/handover",
        json={"owner_id": u2["id"], "reason": "夜班交接"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert handed.status_code == 200, handed.text
    assert handed.json()["owner_id"] == u2["id"]
    assert handed.json()["claimed_at"] == first_claimed_at
    ver = int(handed.json()["version"])

    # 7. 添加处置备注 + 验证 alert_timelines & alert_notes 数据库级只增保护
    note_resp = client.post(
        f"/api/v1/alerts/{event_id}/notes",
        json={"body": "已核查宿主机负载，等待源端恢复"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert note_resp.status_code == 201, note_resp.text
    ver = int(note_resp.json()["event_version"])
    notes_page = client.get(f"/api/v1/alerts/{event_id}/notes").json()
    assert notes_page["total"] == 1
    assert notes_page["items"][0]["body"] == "已核查宿主机负载，等待源端恢复"

    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE alert_timelines SET action = 'TAMPERED' WHERE event_id = :id"),
                {"id": event_id},
            )
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM alert_notes WHERE event_id = :id"),
                {"id": event_id},
            )

    # 8. 带原因关闭（源仍活跃时 description 必填；直接关闭绝不清除源残留、不改变资源 CRITICAL）
    missing_desc = client.post(
        f"/api/v1/alerts/{event_id}/close",
        json={"reason": "KNOWN_ISSUE"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert missing_desc.status_code == 422

    closed = client.post(
        f"/api/v1/alerts/{event_id}/close",
        json={"reason": "KNOWN_ISSUE", "description": "已转工单持续跟进"},
        headers=_if_match(s1["csrf_token"], ver),
    )
    assert closed.status_code == 200, closed.text
    closed_body = closed.json()
    assert closed_body["lifecycle_status"] == "CLOSED"
    assert closed_body["close_reason"] == "KNOWN_ISSUE"
    assert closed_body["source_still_firing"] is True
    assert closed_body["source_residual"] is True
    assert closed_body["resolved_at"] is None

    # 资源健康仍保持 CRITICAL（直接关闭不能假造恢复）
    res_still_crit = client.get(f"/api/v1/resources/{res_a['id']}").json()
    assert res_still_crit["health"]["status"] == "CRITICAL"

    # 生命周期与源残留筛选验证（FR-ALERT-02）
    res_filtered = client.get(
        "/api/v1/alerts",
        params={
            "lifecycle": "CLOSED",
            "residual": "true",
            "source_still_firing": "true",
            "owner_id": u2["id"],
            "created_severity": "P1",
        },
    ).json()
    assert [item["id"] for item in res_filtered["items"]] == [event_id]

    # 9. 同代次关闭后再次收到 firing -> 不得重开，记 CLOSED_ACTIVE
    repeat_same = _alert(
        fingerprint="disp-1",
        alertname="CpuHigh",
        severity="P1",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([repeat_same])).status_code
        == 202
    )
    assert process_available(engine, limit=10) == 1
    still_closed = client.get(f"/api/v1/alerts/{event_id}").json()
    assert still_closed["lifecycle_status"] == "CLOSED"
    assert still_closed["source_still_firing"] is True
    assert still_closed["repeat_count"] == 0

    # 10. 真实 resolved 到达 -> 源残留消除、资源健康同步恢复 NORMAL（E2E-02 / D04）
    resolved_same = _alert(
        fingerprint="disp-1",
        alertname="CpuHigh",
        severity="P1",
        status="resolved",
        starts_at=START,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([resolved_same])).status_code
        == 202
    )
    assert process_available(engine, limit=10) == 1
    after_resolve = client.get(f"/api/v1/alerts/{event_id}").json()
    assert after_resolve["lifecycle_status"] == "CLOSED"
    assert after_resolve["source_still_firing"] is False
    assert after_resolve["source_residual"] is False

    res_recovered = client.get(f"/api/v1/resources/{res_a['id']}").json()
    assert res_recovered["health"]["status"] == "NORMAL"
    assert res_recovered["health"]["active_source_evidence"] == []

    # 11. 新代次（startsAt = NEWER）到来 -> 新建独立事件
    new_gen = _alert(
        fingerprint="disp-1",
        alertname="CpuHigh",
        severity="P1",
        starts_at=NEWER,
        extra_labels={"platform_resource_id": res_a["id"], "platform_source_id": "lab.prom"},
    )
    assert (
        _post_webhook(client, am_a["id"], am_a["token_once"], _batch([new_gen])).status_code == 202
    )
    assert process_available(engine, limit=10) == 1
    all_events = client.get("/api/v1/alerts").json()
    assert all_events["total"] == 2
    new_events = [item for item in all_events["items"] if item["id"] != event_id]
    assert len(new_events) == 1
    assert new_events[0]["lifecycle_status"] == "FIRING"
    assert new_events[0]["source_still_firing"] is True


def test_real_alertmanager_disposal_and_health_recovery(
    migrated_database_url: str, tmp_path: Path
) -> None:
    """真实 Alertmanager 投递 -> 认领 -> 带原因关闭（保留源残留）-> 真实 resolved 恢复资源健康。"""
    reset_identity(migrated_database_url)
    binary = _alertmanager_binary()
    _ensure_alias()
    _make_cert(tmp_path / "certs", TEST_IP)
    ca_file = tmp_path / "certs" / "ca.pem"
    port = _free_port()
    settings = _server_settings(migrated_database_url)
    app = create_app(settings)
    app.state.probe = ScriptedProbe()
    engine = create_engine(migrated_database_url, poolclass=NullPool)
    with TestClient(app) as client:
        ops, scope_id = _operator(client, engine)
        created = _am(client, ops["csrf_token"], scope_id)
        prom = _prom_and_keep(client, ops["csrf_token"], scope_id, created)
        t_live = client.post(
            f"/api/v1/integrations/prometheus/{prom['id']}/targets",
            json={"scope_id": scope_id, "job": "batch", "instance": f"{TEST_IP}:19090"},
            headers=_headers(ops["csrf_token"]),
        )
        assert t_live.status_code == 201, t_live.text
        m_live = client.post(
            f"/api/v1/integrations/prometheus/{prom['id']}/targets/{t_live.json()['id']}/mappings",
            json={"map_label": "node"},
            headers=_headers(ops["csrf_token"]),
        )
        assert m_live.status_code == 201, m_live.text
        client.post("/api/v1/auth/logout", headers=_headers(ops["csrf_token"]))
        admin = _login(client, "root.admin")
        live_role = client.post(
            "/api/v1/admin/roles",
            json={
                "code": "live.ops",
                "name": "实时值班",
                "permission_codes": [
                    "alert.read",
                    "alert.claim",
                    "alert.close",
                    "resource.manage",
                    "resource.read",
                ],
                "scope_ids": [scope_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert live_role.status_code == 201, live_role.text
        _create_user_with_role(
            client,
            admin["csrf_token"],
            username="live.duty",
            display_name="实时值班员",
            role_id=live_role.json()["id"],
        )
        client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
        live_sess = _login(client, "live.duty")
        res_resp = client.post(
            "/api/v1/resources",
            json={
                "scope_id": scope_id,
                "name": "am-live-node",
                "type": "node",
                "ip": "10.20.0.10",
                "owner_id": None,
                "environment": "prod",
                "enabled": True,
                "target_id": t_live.json()["id"],
            },
            headers=_headers(live_sess["csrf_token"]),
        )
        assert res_resp.status_code == 201, res_resp.text
        res = res_resp.json()
        _seed_fresh_normal_metrics(engine, res["id"])
        token = created["token_once"]
        am_id = created["id"]

    _write_config(tmp_path, port, am_id, token)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    proc = _spawn(
        [
            str(binary),
            f"--config.file={tmp_path / 'alertmanager.yml'}",
            f"--web.config.file={tmp_path / 'web.yml'}",
            f"--web.listen-address={TEST_IP}:{AM_PORT}",
            f"--storage.path={tmp_path / 'data'}",
            "--cluster.listen-address=",
        ],
        tmp_path / "am.log",
    )
    try:
        _wait_https(TEST_IP, AM_PORT, ca_file, "/-/healthy")
        time.sleep(0.5)
        live_alert = {
            "labels": {
                "alertname": "LiveDisposal",
                "instance": f"{TEST_IP}:19090",
                "job": "batch",
                "severity": "P1",
                "platform_source_id": "lab.prom",
                "platform_resource_id": res["id"],
            },
            "annotations": {"summary": "live disposal test"},
            "startsAt": START,
            "endsAt": "0001-01-01T00:00:00Z",
        }
        _post_am(ca_file, [live_alert])
        _wait_raw(engine, 1)
        assert process_available(engine, limit=10) >= 1

        with TestClient(app) as client:
            sess = _login(client, "live.duty")
            ev = client.get("/api/v1/alerts").json()["items"][0]
            event_id = ev["id"]
            assert (
                client.get(f"/api/v1/resources/{res['id']}").json()["health"]["status"]
                == "CRITICAL"
            )
            claimed = client.post(
                f"/api/v1/alerts/{event_id}/claim",
                json={},
                headers=_if_match(sess["csrf_token"], int(ev["version"])),
            )
            assert claimed.status_code == 200
            closed = client.post(
                f"/api/v1/alerts/{event_id}/close",
                json={"reason": "KNOWN_ISSUE", "description": "真实AM源残留验证"},
                headers=_if_match(sess["csrf_token"], int(claimed.json()["version"])),
            )
            assert closed.status_code == 200
            assert closed.json()["source_still_firing"] is True
            assert closed.json()["source_residual"] is True
            assert (
                client.get(f"/api/v1/resources/{res['id']}").json()["health"]["status"]
                == "CRITICAL"
            )

            # 真实 Alertmanager 发送 resolved
            resolved_alert = dict(live_alert)
            resolved_alert["endsAt"] = "2026-12-18T00:01:00Z"
            _post_am(ca_file, [resolved_alert])
            _wait_raw(engine, 2)
            assert process_available(engine, limit=10) >= 1

            final_ev = client.get(f"/api/v1/alerts/{event_id}").json()
            assert final_ev["source_still_firing"] is False
            assert final_ev["source_residual"] is False
            assert (
                client.get(f"/api/v1/resources/{res['id']}").json()["health"]["status"] == "NORMAL"
            )
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        server.should_exit = True
        thread.join(timeout=10)
        engine.dispose()
