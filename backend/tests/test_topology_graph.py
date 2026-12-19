"""#24 拓扑图验证：真实 PG16，CRUD、复合域、版本条件、状态取值与传播区分。"""

import json
import subprocess
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.test_alert_disposal import _headers
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify

BASE = "/api/v1/topologies"
FRESH = datetime.now(UTC).isoformat()


def grant_manage(env):
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code IN ('topology.manage')
            ON CONFLICT DO NOTHING"""),
            {"role": env["duty_role_id"]},
        )


def call(env, method, path, body=None, **headers):
    hdrs = _headers(env["csrf"], headers.get("version"))
    if headers.get("extra"):
        hdrs.update(headers["extra"])
    return env["client"].request(method, path, json=body, headers=hdrs)


def make_graph(env, name="核心链路"):
    response = call(env, "POST", BASE, {"scope_id": env["scope_a"], "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def make_node(env, graph_id, name, *, type_name="service", layout=None):
    response = call(
        env,
        "POST",
        f"{BASE}/{graph_id}/nodes",
        {"name": name, "type": type_name, "layout": layout},
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_edge(env, graph_id, from_id, to_id):
    response = call(
        env,
        "POST",
        f"{BASE}/{graph_id}/edges",
        {"from_node_id": from_id, "to_node_id": to_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def snapshot(env, graph_id):
    response = call(env, "GET", f"{BASE}/{graph_id}")
    assert response.status_code == 200, response.text
    return response.json()


def make_resource(env, name):
    resource_id = str(uuid4())
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO resources(id,scope_id,name,type,ip,owner_id,environment,enabled)
            VALUES (:id,:scope,:name,'node',NULL,NULL,'prod',true)"""),
            {"id": resource_id, "scope": env["scope_a"], "name": name},
        )
        db.execute(
            text("""INSERT INTO resource_health(resource_id,scope_id,status,observed_at,
            freshness,active_source_evidence)
            VALUES (:id,:scope,'UNKNOWN',now(),'MISSING','[]'::jsonb)
            ON CONFLICT (resource_id) DO NOTHING"""),
            {"id": resource_id, "scope": env["scope_a"]},
        )
    return resource_id


def set_evidence(env, resource_id, severity):
    evidence = (
        json.dumps(
            [
                {
                    "source_state": "ACTIVE",
                    "severity": severity,
                    "source_type": "MANUAL",
                    "lifecycle_status": "FIRING",
                }
            ]
        )
        if severity
        else "[]"
    )
    with env["engine"].begin() as db:
        db.execute(
            text("""UPDATE resource_health SET active_source_evidence=CAST(:e AS jsonb),
            status='UNKNOWN', freshness='MISSING', metrics_observed_at=NULL
            WHERE resource_id=:r"""),
            {"e": evidence, "r": resource_id},
        )


def bind(env, graph_id, node_id, resource_ids):
    response = call(
        env, "PUT", f"{BASE}/{graph_id}/nodes/{node_id}/resources", {"resource_ids": resource_ids}
    )
    assert response.status_code == 200, response.text
    return response.json()


def node_alert(env, node_id, severity):
    response = env["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"title": f"Node {severity}", "severity": severity, "node_ids": [node_id]},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def close_alert(env, event_id):
    detail = env["client"].get(f"/api/v1/alerts/{event_id}").json()
    response = env["client"].post(
        f"/api/v1/alerts/{event_id}/close",
        headers=_headers(env["csrf"], detail["version"]),
        json={"reason": "RESOLVED_CONFIRMED", "description": "拓扑样例"},
    )
    assert response.status_code == 200, response.text


def test_graph_crud_and_scope_isolation(notify):
    # manage 缺失 → 403；补授权后可写
    without_manage = notify["client"].post(
        BASE,
        json={"scope_id": notify["scope_a"], "name": "无权图"},
        headers=_headers(notify["csrf"]),
    )
    assert without_manage.status_code == 403
    grant_manage(notify)
    graph = make_graph(notify)
    assert graph["version"] == 1
    duplicate = call(notify, "POST", BASE, {"scope_id": notify["scope_a"], "name": "核心链路"})
    assert duplicate.status_code == 409

    # 越权：scope_b 默认拒绝并审计
    denied_list = notify["client"].get(
        BASE, params={"scope_id": notify["scope_b"]}, headers=_headers(notify["csrf"])
    )
    assert denied_list.status_code == 403
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action='topology.read' AND result='DENIED'"
                )
            )
            >= 1
        )

    # PATCH 版本条件
    stale = call(notify, "PATCH", f"{BASE}/{graph['id']}", {"name": "改名"}, version=99)
    assert stale.status_code == 409
    missing = notify["client"].patch(
        f"{BASE}/{graph['id']}", json={"name": "改名"}, headers=_headers(notify["csrf"])
    )
    assert missing.status_code == 428
    patched = call(notify, "PATCH", f"{BASE}/{graph['id']}", {"name": "改名"}, version=1)
    assert patched.status_code == 200, patched.text
    assert patched.json()["version"] == 2


def test_node_edge_lifecycle_and_references(notify):
    grant_manage(notify)
    graph = make_graph(notify, "节点生命周期")
    node = make_node(notify, graph["id"], "网关", type_name="gateway", layout={"x": 100, "y": 80})
    assert node["type"] == "gateway"
    other_graph = make_graph(notify, "另一张图")
    other_node = make_node(notify, other_graph["id"], "外部节点")

    # 边：自环 422、跨图 422、重复 409、合法 201
    loop = call(
        notify,
        "POST",
        f"{BASE}/{graph['id']}/edges",
        {"from_node_id": node["id"], "to_node_id": node["id"]},
    )
    assert loop.status_code == 422
    cross = call(
        notify,
        "POST",
        f"{BASE}/{graph['id']}/edges",
        {"from_node_id": node["id"], "to_node_id": other_node["id"]},
    )
    assert cross.status_code == 422
    node_b = make_node(notify, graph["id"], "认证")
    edge = make_edge(notify, graph["id"], node["id"], node_b["id"])
    duplicate = call(
        notify,
        "POST",
        f"{BASE}/{graph['id']}/edges",
        {"from_node_id": node["id"], "to_node_id": node_b["id"]},
    )
    assert duplicate.status_code == 409

    # 节点删除：边引用 → 409；删边后可软删
    blocked = call(
        notify, "DELETE", f"{BASE}/{graph['id']}/nodes/{node['id']}", version=node["version"]
    )
    assert blocked.status_code == 409
    removed_edge = call(
        notify, "DELETE", f"{BASE}/{graph['id']}/edges/{edge['id']}", version=edge["version"]
    )
    assert removed_edge.status_code == 204

    # 活动事件引用 → 409；事件关闭后 → 204 软删
    event = node_alert(notify, node["id"], "P4")
    blocked_by_event = call(
        notify, "DELETE", f"{BASE}/{graph['id']}/nodes/{node['id']}", version=node["version"]
    )
    assert blocked_by_event.status_code == 409
    close_alert(notify, event)
    deleted = call(
        notify, "DELETE", f"{BASE}/{graph['id']}/nodes/{node['id']}", version=node["version"]
    )
    assert deleted.status_code == 204
    snap = snapshot(notify, graph["id"])
    assert [n["name"] for n in snap["nodes"]] == ["认证"]

    # 图删除：非空 409，空图 204
    blocked_graph = call(notify, "DELETE", f"{BASE}/{graph['id']}", version=graph["version"])
    assert blocked_graph.status_code == 409
    removed_other = call(
        notify,
        "DELETE",
        f"{BASE}/{other_graph['id']}/nodes/{other_node['id']}",
        version=other_node["version"],
    )
    assert removed_other.status_code == 204
    empty_graph = call(
        notify, "DELETE", f"{BASE}/{other_graph['id']}", version=other_graph["version"]
    )
    assert empty_graph.status_code == 204


def http_snapshot(notify, node_id, graph_id):
    snap = snapshot(notify, graph_id)
    for node in snap["nodes"]:
        if str(node["id"]) == str(node_id):
            return node["name"], node["version"]
    return None, None


def test_delete_graph_with_referenced_soft_nodes(notify):
    grant_manage(notify)

    # 场景一：软删节点带绑定行 → 删图 409 NODE_IN_USE，不得 500
    graph_b = make_graph(notify, "带绑定软删")
    bound_node = make_node(notify, graph_b["id"], "宿主")
    resource = make_resource(notify, "绑定资源")
    bound_node = bind(notify, graph_b["id"], bound_node["id"], [resource])
    removed = call(
        notify,
        "DELETE",
        f"{BASE}/{graph_b['id']}/nodes/{bound_node['id']}",
        version=bound_node["version"],
    )
    assert removed.status_code == 204
    blocked = call(notify, "DELETE", f"{BASE}/{graph_b['id']}", version=graph_b["version"])
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "NODE_IN_USE"
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text("SELECT count(*) FROM topology_nodes WHERE topology_id=:g"),
                {"g": graph_b["id"]},
            )
            == 1
        )  # 历史行保留

    # 场景二：软删节点带 CLOSED 事件历史 → 删图 409 NODE_IN_USE
    graph_c = make_graph(notify, "带历史软删")
    history_node = make_node(notify, graph_c["id"], "历史节点")
    event = node_alert(notify, history_node["id"], "P4")
    close_alert(notify, event)
    removed = call(
        notify,
        "DELETE",
        f"{BASE}/{graph_c['id']}/nodes/{history_node['id']}",
        version=history_node["version"],
    )
    assert removed.status_code == 204
    blocked = call(notify, "DELETE", f"{BASE}/{graph_c['id']}", version=graph_c["version"])
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "NODE_IN_USE"
    with notify["engine"].connect() as db:
        assert (
            db.scalar(
                text("SELECT count(*) FROM topology_nodes WHERE topology_id=:g"),
                {"g": graph_c["id"]},
            )
            == 1
        )

    # 正路径：无引用软删节点随图清除
    graph_d = make_graph(notify, "无引用软删")
    plain_node = make_node(notify, graph_d["id"], "普通节点")
    removed = call(
        notify,
        "DELETE",
        f"{BASE}/{graph_d['id']}/nodes/{plain_node['id']}",
        version=plain_node["version"],
    )
    assert removed.status_code == 204
    empty = call(notify, "DELETE", f"{BASE}/{graph_d['id']}", version=graph_d["version"])
    assert empty.status_code == 204


def test_alerts_node_id_filter(notify):
    grant_manage(notify)
    graph = make_graph(notify, "节点过滤")
    node = make_node(notify, graph["id"], "过滤节点")
    node_alert(notify, node["id"], "P3")

    page = notify["client"].get(
        "/api/v1/alerts",
        params={"scope_id": notify["scope_a"], "node_id": node["id"]},
    )
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["total"] == 1
    assert body["items"][0]["title"].startswith("Node P3")

    # 跨域 node_id 只返回空集，不泄漏
    cross = notify["client"].get(
        "/api/v1/alerts",
        params={"scope_id": notify["scope_a"], "node_id": str(uuid4())},
    )
    assert cross.status_code == 200
    assert cross.json()["total"] == 0


def test_bindings_composite_scope(notify):
    grant_manage(notify)
    graph = make_graph(notify, "绑定域")
    node = make_node(notify, graph["id"], "数据库", type_name="database")
    other_scope_resource = str(uuid4())
    with notify["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO resources(id,scope_id,name,type,ip,owner_id,environment,enabled)
            VALUES (:id,:scope,'外部资源','node',NULL,NULL,'prod',true)"""),
            {"id": other_scope_resource, "scope": notify["scope_b"]},
        )
    resource_a = make_resource(notify, "绑定资源A")
    resource_b = make_resource(notify, "绑定资源B")

    bound = bind(notify, graph["id"], node["id"], [resource_a, resource_b])
    assert sorted(bound["resource_ids"]) == sorted([resource_a, resource_b])
    cross_scope = call(
        notify,
        "PUT",
        f"{BASE}/{graph['id']}/nodes/{node['id']}/resources",
        {"resource_ids": [other_scope_resource]},
    )
    assert cross_scope.status_code == 422
    replaced = bind(notify, graph["id"], node["id"], [resource_b])
    assert replaced["resource_ids"] == [resource_b]


def test_node_status_matrix_and_propagation(notify):
    grant_manage(notify)
    graph = make_graph(notify, "状态矩阵")

    # 直接 P1 告警、无绑定 → CRITICAL
    direct = make_node(notify, graph["id"], "直连告警")
    direct_event = node_alert(notify, direct["id"], "P1")

    # 无绑定无告警 → UNKNOWN
    make_node(notify, graph["id"], "孤岛节点")

    # 绑定资源 CRITICAL（人工证据）→ CRITICAL
    critical_holder = make_node(notify, graph["id"], "严重宿主")
    critical_resource = make_resource(notify, "严重资源")
    set_evidence(notify, critical_resource, "P1")
    bind(notify, graph["id"], critical_holder["id"], [critical_resource])

    # 绑定资源 NORMAL（新鲜落库正常 + critical target）→ NORMAL
    normal_holder = make_node(notify, graph["id"], "正常宿主")
    normal_resource = make_resource(notify, "正常资源")
    with notify["engine"].begin() as db:
        db.execute(
            text("""UPDATE resource_health SET status='NORMAL', freshness='FRESH',
            metrics_observed_at=now(), metrics=CAST(:m AS jsonb),
            active_source_evidence='[]'::jsonb WHERE resource_id=:r"""),
            {
                "m": json.dumps(
                    {
                        "cpu": {"observed_at": FRESH, "value": 10.0},
                        "memory": {"observed_at": FRESH, "value": 20.0},
                        "up": {"observed_at": FRESH, "value": 1.0},
                    }
                ),
                "r": normal_resource,
            },
        )
        # 一个 prom target 只能绑定一个资源：为该资源克隆独立 cluster target
        db.execute(
            text("""INSERT INTO prom_targets(id,prom_id,scope_id,job,instance)
            SELECT gen_random_uuid(),t.prom_id,:scope,'node',
                   '10.30.9.20:9100'
            FROM resource_targets t
            WHERE t.resource_id=:source AND t.deleted_at IS NULL LIMIT 1"""),
            {"scope": notify["scope_a"], "source": notify["res_a"]["id"]},
        )
        db.execute(
            text("""INSERT INTO resource_targets(id,scope_id,resource_id,prom_id,target_id,
            job,instance,scrape_interval_seconds,created_at)
            SELECT gen_random_uuid(),:scope,:id,t.prom_id,pt.id,'node','10.30.9.20:9100',3600,now()
            FROM resource_targets t
            JOIN prom_targets pt ON pt.instance='10.30.9.20:9100'
            WHERE t.resource_id=:source AND t.deleted_at IS NULL LIMIT 1"""),
            {"scope": notify["scope_a"], "id": normal_resource, "source": notify["res_a"]["id"]},
        )
    bind(notify, graph["id"], normal_holder["id"], [normal_resource])

    # WARNING：直接 P3 告警（无绑定）
    warning_direct = make_node(notify, graph["id"], "直接预警")
    node_alert(notify, warning_direct["id"], "P3")

    # WARNING：绑定预警证据资源
    warning_holder = make_node(notify, graph["id"], "预警宿主")
    warning_resource = make_resource(notify, "预警资源")
    set_evidence(notify, warning_resource, "P3")
    bind(notify, graph["id"], warning_holder["id"], [warning_resource])

    snap = snapshot(notify, graph["id"])
    health_by_name = {n["name"]: n["health"] for n in snap["nodes"]}
    assert health_by_name["直连告警"] == "CRITICAL"
    assert health_by_name["孤岛节点"] == "UNKNOWN"
    assert health_by_name["严重宿主"] == "CRITICAL"
    assert health_by_name["正常宿主"] == "NORMAL"
    assert health_by_name["直接预警"] == "WARNING"
    assert health_by_name["预警宿主"] == "WARNING"

    # 传播区分：节点直接告警不改写绑定资源健康（证据保持原状）
    with notify["engine"].connect() as db:
        evidence = db.scalar(
            text("SELECT active_source_evidence FROM resource_health WHERE resource_id=:r"),
            {"r": critical_resource},
        )
    assert evidence == [
        {
            "source_state": "ACTIVE",
            "severity": "P1",
            "source_type": "MANUAL",
            "lifecycle_status": "FIRING",
        }
    ]

    # 关闭直接告警后回到 UNKNOWN（无绑定）
    close_alert(notify, direct_event)
    snap = snapshot(notify, graph["id"])
    health_by_name = {n["name"]: n["health"] for n in snap["nodes"]}
    assert health_by_name["直连告警"] == "UNKNOWN"


def test_cycles_allowed_and_snapshot_shape(notify):
    grant_manage(notify)
    graph = make_graph(notify, "环形链路")
    a = make_node(notify, graph["id"], "A")
    b = make_node(notify, graph["id"], "B")
    make_edge(notify, graph["id"], a["id"], b["id"])
    back = make_edge(notify, graph["id"], b["id"], a["id"])
    assert back["from_node_id"] == b["id"]
    snap = snapshot(notify, graph["id"])
    assert len(snap["edges"]) == 2
    assert {e["from_node_id"] for e in snap["edges"]} == {a["id"], b["id"]}


def test_affected_edges_propagation_and_cycles(notify):
    grant_manage(notify)
    graph = make_graph(notify, "影响链")
    db_node = make_node(notify, graph["id"], "DB", type_name="database")
    app_node = make_node(notify, graph["id"], "APP")
    gw_node = make_node(notify, graph["id"], "GW")
    make_edge(notify, graph["id"], db_node["id"], app_node["id"])
    make_edge(notify, graph["id"], app_node["id"], gw_node["id"])
    # 源：DB 直接 P1 → CRITICAL
    node_alert(notify, db_node["id"], "P1")

    snap = snapshot(notify, graph["id"])
    edges = {(e["from_node_id"], e["to_node_id"]): e for e in snap["edges"]}
    assert edges[(db_node["id"], app_node["id"])]["affected"] is True
    assert edges[(app_node["id"], gw_node["id"])]["affected"] is True
    health = {n["name"]: n["health"] for n in snap["nodes"]}
    # 受影响≠自身故障：APP/GW 仍 UNKNOWN
    assert health["APP"] == "UNKNOWN"
    assert health["GW"] == "UNKNOWN"


def test_affected_edges_requires_abnormal_source(notify):
    grant_manage(notify)
    graph = make_graph(notify, "无异常链")
    a = make_node(notify, graph["id"], "A")
    b = make_node(notify, graph["id"], "B")
    normal_resource = make_resource(notify, "正常链资源")
    with notify["engine"].begin() as db:
        db.execute(
            text("""UPDATE resource_health SET status='NORMAL', freshness='FRESH',
            metrics_observed_at=now(),
            metrics=CAST(:m AS jsonb), active_source_evidence='[]'::jsonb
            WHERE resource_id=:r"""),
            {
                "m": json.dumps(
                    {
                        "cpu": {"observed_at": FRESH, "value": 10.0},
                        "memory": {"observed_at": FRESH, "value": 20.0},
                        "up": {"observed_at": FRESH, "value": 1.0},
                    }
                ),
                "r": normal_resource,
            },
        )
    bind(notify, graph["id"], a["id"], [normal_resource])
    make_edge(notify, graph["id"], a["id"], b["id"])

    snap = snapshot(notify, graph["id"])
    for edge in snap["edges"]:
        assert edge["affected"] is False


def test_affected_edges_cycle_converges(notify):
    grant_manage(notify)
    graph = make_graph(notify, "环形影响")
    a = make_node(notify, graph["id"], "RA")
    b = make_node(notify, graph["id"], "RB")
    make_edge(notify, graph["id"], a["id"], b["id"])
    make_edge(notify, graph["id"], b["id"], a["id"])
    node_alert(notify, a["id"], "P2")

    snap = snapshot(notify, graph["id"])
    edges = {(e["from_node_id"], e["to_node_id"]): e for e in snap["edges"]}
    # a 异常：a→b 受影响；b 被波及后 b→a 也标记（环内传播），有限步收敛
    assert edges[(a["id"], b["id"])]["affected"] is True
    assert edges[(b["id"], a["id"])]["affected"] is True


def test_isolated_graphs_unaffected(notify):
    grant_manage(notify)
    graph_a = make_graph(notify, "隔离图A")
    graph_b = make_graph(notify, "隔离图B")
    a_node = make_node(notify, graph_a["id"], "A源")
    a_down = make_node(notify, graph_a["id"], "A下游")
    b_from = make_node(notify, graph_b["id"], "B起")
    b_to = make_node(notify, graph_b["id"], "B终")
    make_edge(notify, graph_a["id"], a_node["id"], a_down["id"])
    make_edge(notify, graph_b["id"], b_from["id"], b_to["id"])
    node_alert(notify, a_node["id"], "P1")

    snap_a = snapshot(notify, graph_a["id"])
    snap_b = snapshot(notify, graph_b["id"])
    # A 图异常源波及 A 图内边
    assert any(e["affected"] for e in snap_a["edges"])
    # B 图完全不受 A 图影响
    assert all(not e["affected"] for e in snap_b["edges"])


def test_suggestion_templates_by_type(notify):
    from app.domains.topology.graphs import suggestion_for

    assert "慢 SQL" in suggestion_for("database")
    assert "网关错误率" in suggestion_for("gateway")
    assert "消费者" in suggestion_for("mq")
    assert "认证" in suggestion_for("auth-service")
    assert "不代表根因" in suggestion_for("service")
    assert "不代表根因" in suggestion_for("database")


def test_downgrade_history_protection(migrate_database_url):
    from tests.conftest import run_alembic

    url = migrate_database_url
    run_alembic(url, "upgrade", "head")
    run_alembic(url, "downgrade", "0012_escalation")  # 空库降级成功
    run_alembic(url, "upgrade", "head")
    seed = create_engine(url, poolclass=NullPool)
    with seed.begin() as conn:
        scope = uuid4()
        conn.execute(
            text(
                "INSERT INTO scopes(id,code,name,kind,enabled) "
                "VALUES (:id,'t-down','降级保护','BUSINESS',true)"
            ),
            {"id": scope},
        )
        conn.execute(
            text(
                "INSERT INTO topologies(id,scope_id,name) "
                "VALUES (gen_random_uuid(),:scope,'保留图')"
            ),
            {"scope": scope},
        )
    seed.dispose()
    with pytest.raises(subprocess.CalledProcessError) as excinfo:
        run_alembic(url, "downgrade", "0012_escalation")
    assert "topology history present" in (excinfo.value.stdout or "") + (excinfo.value.stderr or "")
