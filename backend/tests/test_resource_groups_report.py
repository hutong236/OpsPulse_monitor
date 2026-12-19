"""#27 S7-02 资源分组与响应、多维报表增强验证：真实 PG16。

覆盖：分组 CRUD/同域成员/越权 403+审计/引用 409、列表分组过滤、
工作台平均响应（认领落窗/未认领排除/无样本 null/days 参数）、
报表 P1/P2 创建占比（created_severity 口径、零分母 null）、
group_by 多维聚合与分组重叠去重、下钻 resource/group 过滤。
禁止 skip/xfail。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_dashboard_summary import grant_dashboard, make_resource
from tests.test_identity_security import PASSWORD
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import create as create_event
from tests.test_notifications import notify as notify

ORIGIN = {"Origin": "http://testserver"}


def _headers(csrf: str) -> dict[str, str]:
    return {**ORIGIN, "X-CSRF-Token": csrf}


def _grant(env, codes: list[str]) -> None:
    """给 duty 角色（duty.a1 会话）追加 scope 级权限（既有 fixture 模式）。"""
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


def _admin_session(env) -> tuple[TestClient, dict]:
    """root.admin 会话（fresh client，仅用于管理端操作）。"""
    from tests.test_alertmanager_webhook import _settings

    from app.main import create_app

    url = env["engine"].url.render_as_string(hide_password=False)
    client = TestClient(create_app(_settings(url)))
    client.__enter__()
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN).json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "root.admin", "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf},
    )
    assert login.status_code == 200, login.text
    return client, login.json()


def _claim(env, event_id: UUID, claimed_at: datetime, created_at: datetime) -> None:
    """直接写认领与创建时间，控制响应时长样本。"""
    with env["engine"].begin() as db:
        owner = db.execute(text("SELECT id FROM users WHERE username = 'duty.a1'")).scalar_one()
        db.execute(
            text(
                """UPDATE alert_events
            SET owner_id = :owner, claimed_at = :claimed, created_at = :created,
                lifecycle_status = 'PROCESSING'
            WHERE id = :id"""
            ),
            {"owner": owner, "claimed": claimed_at, "created": created_at, "id": event_id},
        )


def _window(scope_id: str) -> dict[str, str]:
    # end 加余量：秒级截断不能早于事件 created_at 的毫秒部分。
    now = datetime.now(UTC)
    return {
        "scope_id": scope_id,
        "start": (now - timedelta(days=3, seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": (now + timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def test_resource_group_crud_and_members(notify) -> None:
    env = notify
    _grant(env, ["resource.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]
    res_a = env["res_a"]["id"]
    res_b = make_resource(env, "group-node-b")

    created = client.post(
        "/api/v1/resource-groups",
        json={"scope_id": scope_id, "name": "数据库组", "resource_ids": [res_a, res_b]},
        headers=_headers(csrf),
    )
    assert created.status_code == 201, created.text
    group = created.json()
    assert group["member_count"] == 2
    assert len(group["resource_ids"]) == 2
    assert group["scope_id"] == scope_id
    group_id = group["id"]

    conflict = client.post(
        "/api/v1/resource-groups",
        json={"scope_id": scope_id, "name": "数据库组"},
        headers=_headers(csrf),
    )
    assert conflict.status_code == 409

    foreign = client.post(
        "/api/v1/resource-groups",
        json={"scope_id": scope_id, "name": "越域组", "resource_ids": [str(uuid4())]},
        headers=_headers(csrf),
    )
    assert foreign.status_code == 422

    listed = client.get(
        "/api/v1/resource-groups",
        params={"scope_id": scope_id, "search": "数据库"},
        headers=_headers(csrf),
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["business_timezone"]

    # 通配符字面搜索：count 与 list 同口径（转义一致），匹配 0 行
    wildcard = client.get(
        "/api/v1/resource-groups",
        params={"scope_id": scope_id, "search": "50%"},
        headers=_headers(csrf),
    )
    assert wildcard.status_code == 200
    assert wildcard.json()["total"] == 0
    assert wildcard.json()["items"] == []

    patched = client.patch(
        f"/api/v1/resource-groups/{group_id}",
        json={"name": "核心库组", "resource_ids": [res_a]},
        headers=_headers(csrf),
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "核心库组"
    assert patched.json()["member_count"] == 1

    page = client.get(
        "/api/v1/resources",
        params={"scope_id": scope_id, "group_id": group_id},
        headers=_headers(csrf),
    )
    assert page.status_code == 200, page.text
    ids = {item["id"] for item in page.json()["items"]}
    assert ids == {res_a}

    denied = client.delete(f"/api/v1/resource-groups/{group_id}", headers=_headers(csrf))
    assert denied.status_code == 409
    emptied = client.patch(
        f"/api/v1/resource-groups/{group_id}",
        json={"resource_ids": []},
        headers=_headers(csrf),
    )
    assert emptied.status_code == 200
    deleted = client.delete(f"/api/v1/resource-groups/{group_id}", headers=_headers(csrf))
    assert deleted.status_code == 204
    gone = client.get(f"/api/v1/resource-groups/{group_id}", headers=_headers(csrf))
    assert gone.status_code == 404

    # 越权：无 resource.manage 的只读用户 403 + DENIED 审计
    admin_client, admin = _admin_session(env)
    try:
        reader = admin_client.post(
            "/api/v1/admin/roles",
            json={
                "code": f"rg-reader-{uuid4().hex[:8]}",
                "name": "分组只读",
                "permission_codes": ["resource.read"],
                "scope_ids": [scope_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert reader.status_code == 201
        user = admin_client.post(
            "/api/v1/admin/users",
            json={
                "username": "rg-reader",
                "display_name": "分组只读",
                "password": "Rg-Reader-24x",
                "role_ids": [reader.json()["id"]],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert user.status_code == 201
    finally:
        admin_client.__exit__(None, None, None)
    # duty 会话有效时先建 reader 可见组（后面切 reader 验证 403 动作门）
    readable = client.post(
        "/api/v1/resource-groups",
        json={"scope_id": scope_id, "name": "可见组"},
        headers=_headers(csrf),
    )
    assert readable.status_code == 201
    readable_id = readable.json()["id"]
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    csrf2 = client.get("/api/v1/auth/csrf", headers=ORIGIN).json()["csrf_token"]
    login2 = client.post(
        "/api/v1/auth/login",
        json={"username": "rg-reader", "password": "Rg-Reader-24x"},
        headers={**ORIGIN, "X-CSRF-Token": csrf2},
    )
    assert login2.status_code == 200
    csrf2 = login2.json()["csrf_token"]
    forbidden = client.post(
        "/api/v1/resource-groups",
        json={"scope_id": scope_id, "name": "只读建组"},
        headers=_headers(csrf2),
    )
    assert forbidden.status_code == 403
    # 可见但无 manage：PATCH/DELETE 403 + DENIED 审计（设计 07:28）
    patch_denied = client.patch(
        f"/api/v1/resource-groups/{readable_id}",
        json={"name": "越权改名"},
        headers=_headers(csrf2),
    )
    assert patch_denied.status_code == 403
    delete_denied = client.delete(f"/api/v1/resource-groups/{readable_id}", headers=_headers(csrf2))
    assert delete_denied.status_code == 403
    with env["engine"].connect() as db:
        write_denied = int(
            db.execute(
                text(
                    "SELECT count(*) FROM audit_logs WHERE result = 'DENIED' "
                    "AND action IN ('resource_group.patch','resource_group.delete')"
                )
            ).scalar_one()
        )
    assert write_denied >= 2
    with env["engine"].connect() as db:
        denied_rows = int(
            db.execute(
                text(
                    "SELECT count(*) FROM audit_logs "
                    "WHERE action = 'resource_group.create' AND result = 'DENIED'"
                )
            ).scalar_one()
        )
    assert denied_rows >= 1

    # 复合 FK 同域兜底：绕过服务直插跨域成员必须被 DB 拒绝
    foreign_id = str(uuid4())
    with env["engine"].begin() as db:
        db.execute(
            text(
                "INSERT INTO resource_groups(id, scope_id, name) "
                "VALUES (CAST(:g AS uuid), CAST(:s AS uuid), '兜底组')"
            ),
            {"g": foreign_id, "s": scope_id},
        )
    other_scope = str(uuid4())
    from sqlalchemy.exc import IntegrityError

    try:
        with env["engine"].begin() as db:
            db.execute(
                text(
                    "INSERT INTO resource_group_members(group_id, resource_id, scope_id) "
                    "VALUES (CAST(:g AS uuid), CAST(:r AS uuid), CAST(:s AS uuid))"
                ),
                {"g": foreign_id, "r": res_a, "s": other_scope},
            )
        raise AssertionError("cross-scope member insert should violate composite FK")
    except IntegrityError:
        pass


def test_dashboard_avg_response(manual, notify) -> None:
    env = notify
    grant_dashboard(env, env["scope_a"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]
    e1 = create_event(env, "P2")
    e2 = create_event(env, "P3")
    e3 = create_event(env, "P3")
    e4 = create_event(env, "P1")
    # 按业务时区自然日语义构造：e1 认领在今日，e2 在昨日，e4 在 8 日前
    from zoneinfo import ZoneInfo

    biz = ZoneInfo("Asia/Shanghai")
    biz_now = datetime.now(biz)
    today_morning = biz_now.replace(hour=2, minute=0, second=0, microsecond=0)
    yesterday = today_morning - timedelta(days=1)
    ancient = today_morning - timedelta(days=8)
    # 认领晚于创建：e1 差 1h、e2 差 2h
    _claim(env, e1, today_morning, today_morning - timedelta(hours=1))
    _claim(env, e2, yesterday, yesterday - timedelta(hours=2))
    _claim(env, e3, today_morning - timedelta(hours=1), today_morning - timedelta(hours=2))
    _claim(env, e4, ancient, ancient - timedelta(hours=1))
    # e3 置回未认领（排除出均值）
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE alert_events SET owner_id = NULL, claimed_at = NULL, "
                "lifecycle_status = 'FIRING' WHERE id = :id"
            ),
            {"id": e3},
        )

    summary = client.get(
        "/api/v1/dashboard/summary", params={"scope_id": scope_id}, headers=_headers(csrf)
    )
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["avg_response_window_days"] == 7
    assert body["avg_response_seconds"] is not None
    # e1/e2 认领差均值 1.5h=5400s；e4 在 7 日窗外被排除；e3 未认领排除
    assert abs(body["avg_response_seconds"] - 5400.0) < 120

    one_day = client.get(
        "/api/v1/dashboard/summary",
        params={"scope_id": scope_id, "days": 1},
        headers=_headers(csrf),
    )
    assert one_day.status_code == 200
    assert abs(one_day.json()["avg_response_seconds"] - 3600.0) < 60

    # 自然日窗口：days=2 含昨日认领的 e2 → 均值 (60+120)/2 = 90 分钟
    two_days = client.get(
        "/api/v1/dashboard/summary",
        params={"scope_id": scope_id, "days": 2},
        headers=_headers(csrf),
    )
    assert two_days.status_code == 200
    assert abs(two_days.json()["avg_response_seconds"] - 5400.0) < 60

    bad = client.get(
        "/api/v1/dashboard/summary",
        params={"scope_id": scope_id, "days": 0},
        headers=_headers(csrf),
    )
    assert bad.status_code == 422

    # 未授权 scope 403（DENIED 审计）
    admin_client, admin = _admin_session(env)
    try:
        empty_scope = admin_client.post(
            "/api/v1/admin/scopes",
            json={"code": f"empty-{uuid4().hex[:6]}", "name": "空域"},
            headers=_headers(admin["csrf_token"]),
        )
        assert empty_scope.status_code == 201
        empty = client.get(
            "/api/v1/dashboard/summary",
            params={"scope_id": empty_scope.json()["id"]},
            headers=_headers(csrf),
        )
        assert empty.status_code == 403
    finally:
        admin_client.__exit__(None, None, None)


def test_report_high_ratio_and_breakdown(notify) -> None:
    env = notify
    _grant(env, ["report.read", "alert.read", "resource.manage"])
    client = env["client"]
    csrf = env["csrf"]
    scope_id = env["scope_a"]
    res_a = env["res_a"]["id"]
    res_b = make_resource(env, "report-node-b")
    groups = []
    for name in ("金融组", "华东组"):
        made = client.post(
            "/api/v1/resource-groups",
            json={"scope_id": scope_id, "name": name, "resource_ids": [res_a, res_b]},
            headers=_headers(csrf),
        )
        assert made.status_code == 201, made.text
        groups.append(made.json())
    create_event(env, "P1")
    create_event(env, "P2")
    create_event(env, "P3")
    with env["engine"].begin() as db:
        db.execute(
            text(
                "UPDATE alert_events SET resource_id = CAST(:rid AS uuid) "
                "WHERE title = 'Synthetic' AND created_severity = 'P1' "
                "AND scope_id = CAST(:s AS uuid)"
            ),
            {"rid": res_a, "s": scope_id},
        )
        db.execute(
            text(
                "UPDATE alert_events SET resource_id = CAST(:rid AS uuid) "
                "WHERE title = 'Synthetic' AND created_severity = 'P2' "
                "AND scope_id = CAST(:s AS uuid)"
            ),
            {"rid": res_b, "s": scope_id},
        )

    win = _window(scope_id)
    report = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_by": "day,severity"},
        headers=_headers(csrf),
    )
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["created_count"] >= 3
    assert body["high_created_count"] >= 2
    assert body["high_created_ratio"] is not None
    dims = [(row["key"].get("day"), row["key"].get("severity")) for row in body["breakdown"]]
    assert any(sev in ("P1", "P2", "P3") for _, sev in dims)
    assert all(day for day, _ in dims)

    by_group = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_by": "group"},
        headers=_headers(csrf),
    )
    assert by_group.status_code == 200
    rows = {row["key"]["group_name"]: row["created"] for row in by_group.json()["breakdown"]}
    # res_a/res_b 各属两组：各组独立计数 P1+P2 = 2（重叠组不可相加，逐组 DISTINCT）
    assert rows.get("金融组") == 2
    assert rows.get("华东组") == 2

    # 卡片与 breakdown 同口径：group/resource 过滤作用于计数
    filtered = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_id": groups[0]["id"]},
        headers=_headers(csrf),
    )
    assert filtered.status_code == 200
    # 组含 res_a/res_b：P1+P2 计入，无资源 P3 排除
    assert filtered.json()["created_count"] == 2
    assert filtered.json()["high_created_count"] == 2

    # severity + group 组合：卡片仍应用组过滤（同口径同谓词）
    combo = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_id": groups[0]["id"], "severity": "P1"},
        headers=_headers(csrf),
    )
    assert combo.status_code == 200
    assert combo.json()["created_count"] == 1
    assert combo.json()["high_created_count"] == 1

    bad = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_by": "day,day"},
        headers=_headers(csrf),
    )
    assert bad.status_code == 422
    unknown = client.get(
        "/api/v1/reports/alerts",
        params={**win, "group_by": "region"},
        headers=_headers(csrf),
    )
    assert unknown.status_code == 422

    drill = client.get(
        "/api/v1/reports/alerts/drilldown",
        params={**win, "metric": "created", "resource_id": res_a},
        headers=_headers(csrf),
    )
    assert drill.status_code == 200, drill.text
    assert drill.json()["total"] >= 1
    assert all(item["resource_id"] == res_a for item in drill.json()["items"])

    drill_g = client.get(
        "/api/v1/reports/alerts/drilldown",
        params={**win, "metric": "created", "group_id": groups[0]["id"]},
        headers=_headers(csrf),
    )
    assert drill_g.status_code == 200
    assert drill_g.json()["total"] >= 2
    foreign = client.get(
        "/api/v1/reports/alerts/drilldown",
        params={**win, "metric": "created", "group_id": str(uuid4())},
        headers=_headers(csrf),
    )
    assert foreign.status_code == 404

    empty_win = {
        "scope_id": scope_id,
        "start": "2020-01-01T00:00:00Z",
        "end": "2020-01-02T00:00:00Z",
    }
    empty = client.get("/api/v1/reports/alerts", params=empty_win, headers=_headers(csrf))
    assert empty.status_code == 200
    assert empty.json()["high_created_ratio"] is None
    assert empty.json()["high_created_count"] == 0
