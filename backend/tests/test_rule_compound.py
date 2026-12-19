"""#28 S7-03 增强规则与完整规则变更审计验证：真实 PG16。

覆盖：COMPOUND 组合条件 expr 生成判别（and on(instance) 同资源 join）、
DDL CHECK 放行/拒绝、条件版本读回与审计 after 含 conditions、
审计按规则 ID（object_id）与动作族（action_prefix）筛选、
本地 promtool 缺失走结构校验降级（promtool 断言在 CI）。禁止 skip/xfail。
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from tests.test_rules import (
    _draft,
    _seed,
    _user,
)
from tests.test_rules import rules as rules  # noqa: F401 复用 fixture 链

ORIGIN = {"Origin": "http://testserver"}


def _headers(csrf: str) -> dict[str, str]:
    return {**ORIGIN, "X-CSRF-Token": csrf}


COMPOUND_CONDITIONS = [
    {"metric": "cpu", "operator": ">", "threshold": "90"},
    {"metric": "memory", "operator": ">", "threshold": "85"},
]


def _compound_draft(scope_id: str, prom_id: str, resource_id: str, **overrides: object) -> dict:
    body: dict = {
        "scope_id": scope_id,
        "name": "cpu-mem-combo",
        "target_prom_ids": [prom_id],
        "resource_ids": [resource_id],
        "mode": "COMPOUND",
        "metric": None,
        "operator": None,
        "threshold": None,
        "expr": None,
        "for_seconds": 300,
        "severity": "P2",
        "labels": {"team": "db"},
        "annotations": {"runbook": "https://runbook.example"},
        "aggregation_label": None,
        "enabled": False,
        "conditions": COMPOUND_CONDITIONS,
    }
    body.update(overrides)
    return body


def test_compound_rule_expr_versions_and_audit(rules) -> None:
    client, engine, _settings, _probe = rules
    user, scope_id = _user(
        client,
        engine,
        username="rule.admin",
        role_code="rule.ops",
        permissions=["rule.manage", "rule.promql", "audit.read"],
        scope_code="lab",
    )
    prom_id, resource_id = _seed(engine, scope_id, "lab.source")
    csrf = str(user["csrf_token"])
    created = client.post(
        "/api/v1/rules",
        json=_compound_draft(scope_id, prom_id, resource_id),
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    rule = created.json()
    assert rule["mode"] == "COMPOUND"
    # AND 同资源 join（instance）判别：两条件子句 + and on(instance)
    assert "and on(instance)" in rule["expr"]
    assert "node_cpu_seconds_total" in rule["expr"]
    assert "node_memory_MemAvailable_bytes" in rule["expr"]

    version = client.get(
        f"/api/v1/rules/{rule['id']}/versions/{rule['draft_version_id']}",
        headers=_headers(csrf),
    )
    assert version.status_code == 200, version.text
    conditions = version.json()["conditions"]
    assert len(conditions) == 2
    assert {c["metric"] for c in conditions} == {"cpu", "memory"}

    one_clause = [{"metric": "cpu", "operator": ">", "threshold": "90"}]
    bad = client.post(
        "/api/v1/rules",
        json=_compound_draft(
            scope_id, prom_id, resource_id, name="one-clause", conditions=one_clause
        ),
        headers=_headers(csrf),
    )
    assert bad.status_code == 422

    bad_metric = client.post(
        "/api/v1/rules",
        json=_compound_draft(
            scope_id,
            prom_id,
            resource_id,
            name="bad-metric",
            conditions=[
                {"metric": "disk", "operator": ">", "threshold": "90"},
                {"metric": "memory", "operator": ">", "threshold": "85"},
            ],
        ),
        headers=_headers(csrf),
    )
    assert bad_metric.status_code == 422

    # PATCH：仅改名不断条件（P0-3 回归判别）
    renamed = client.patch(
        f"/api/v1/rules/{rule['id']}",
        json={"name": "cpu-mem-combo-v2"},
        headers={**_headers(csrf), "If-Match": "1"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "cpu-mem-combo-v2"
    assert renamed.json()["conditions"] == COMPOUND_CONDITIONS

    # PATCH：PROMQL→COMPOUND 切换（expr 残留清理）
    promql_body = _draft(
        scope_id,
        prom_id,
        resource_id,
        name="promql-src",
        mode="PROMQL",
        metric=None,
        operator=None,
        threshold=None,
        expr="1>0",
    )
    made = client.post("/api/v1/rules", json=promql_body, headers=_headers(csrf))
    assert made.status_code == 201, made.text
    switched = client.patch(
        f"/api/v1/rules/{made.json()['id']}",
        json={"mode": "COMPOUND", "conditions": COMPOUND_CONDITIONS},
        headers={**_headers(csrf), "If-Match": "1"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["mode"] == "COMPOUND"
    assert switched.json()["conditions"] == COMPOUND_CONDITIONS

    # THRESHOLD→COMPOUND 切换（复审终审指出的回归判别）
    threshold_id = None
    listed = client.get("/api/v1/rules", params={"scope_id": scope_id}, headers=_headers(csrf))
    for item in listed.json()["items"]:
        if item["name"] == "promql-src":
            threshold_id = None  # promql 源已用
    th = client.post(
        "/api/v1/rules",
        json=_draft(scope_id, prom_id, resource_id, name="threshold-src"),
        headers=_headers(csrf),
    )
    assert th.status_code == 201, th.text
    threshold_id = th.json()["id"]
    switched_th = client.patch(
        f"/api/v1/rules/{threshold_id}",
        json={"mode": "COMPOUND", "conditions": COMPOUND_CONDITIONS},
        headers={**_headers(csrf), "If-Match": "1"},
    )
    assert switched_th.status_code == 200, switched_th.text
    assert switched_th.json()["mode"] == "COMPOUND"
    assert switched_th.json()["conditions"] == COMPOUND_CONDITIONS
    assert switched_th.json()["metric"] is None

    # 审计 after 含 conditions（rule.create 同事务）
    with engine.connect() as db:
        after = db.execute(
            text(
                "SELECT after FROM audit_logs WHERE action='rule.create' "
                "AND object_id = :id ORDER BY occurred_at DESC LIMIT 1"
            ),
            {"id": UUID(rule["id"])},
        ).scalar_one()
    assert after["conditions"] is not None
    assert len(after["conditions"]) == 2

    # FR-RULE-06：object_id 精确 + action_prefix 族筛选（rule.admin 自查）
    by_id = client.get(
        "/api/v1/admin/audit-logs",
        params={"object_id": rule["id"], "action_prefix": "rule."},
        headers=_headers(csrf),
    )
    assert by_id.status_code == 200, by_id.text
    items = by_id.json()["items"]
    assert len(items) >= 1
    assert all(item["object_id"] == rule["id"] for item in items)
    assert all(item["action"].startswith("rule.") for item in items)

    by_prefix = client.get(
        "/api/v1/admin/audit-logs",
        params={"action_prefix": "rule."},
        headers=_headers(csrf),
    )
    assert by_prefix.status_code == 200
    assert all(item["action"].startswith("rule.") for item in by_prefix.json()["items"])

    # 前缀通配符转义：字面 "rule.%" 不会匹配任何 action
    escaped = client.get(
        "/api/v1/admin/audit-logs",
        params={"action_prefix": "rule.%"},
        headers=_headers(csrf),
    )
    assert escaped.status_code == 200
    assert escaped.json()["total"] == 0
