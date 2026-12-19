"""拓扑图 CRUD、节点状态读模型与绑定（S6-03 / #24）。

- 节点状态读取时计算（PRD §5.4.7）：绑定资源有效状态与节点直接活动告警取最大
  （CRITICAL > WARNING > UNKNOWN > NORMAL）；无绑定且无活动告警为 UNKNOWN。
  直接告警不改写资源健康（E2E-12 传播区分）；资源有效状态复用 resource.repository
  片段（与资源列表同一服务）。
- 物理表名沿用 S4 的 topology_nodes（与设计 01 topo_nodes 的偏差已在计划声明）。
- 写路径 topology.manage，读路径 topology.read，均 (permission,scope) 成对默认拒绝。
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.resource.repository import _EFFECTIVE_STATUS, _RESOURCE_FROM

_MAX_NODES = 200
_MAX_EDGES = 500

# 资源有效状态排名：CRITICAL 1 / WARNING 2 / UNKNOWN 3 / NORMAL 4（数值小者优先）。
_STATUS_RANK = """
CASE ({effective})
    WHEN 'CRITICAL' THEN 1
    WHEN 'WARNING' THEN 2
    WHEN 'UNKNOWN' THEN 3
    ELSE 4
END
"""

# 复用资源列表的 FROM 片段，但以绑定表为左侧关联资源。
_BINDING_FROM = _RESOURCE_FROM.replace(
    "FROM resources r", "JOIN resources r ON r.id = b.resource_id", 1
)

_SNAPSHOT_SQL = text(
    f"""
    WITH g AS (
        SELECT id, scope_id, name, version FROM topologies
        WHERE id = CAST(:graph AS uuid)
    ), nodes AS (
        SELECT n.id, n.name, n.type, n.layout, n.version
        FROM topology_nodes n
        JOIN g ON g.id = n.topology_id
        WHERE n.deleted_at IS NULL
    ), bindings AS (
        SELECT tr.node_id, r.id AS resource_id, r.name AS resource_name
        FROM topo_resources tr
        JOIN g ON g.scope_id = tr.scope_id
        JOIN resources r ON r.id = tr.resource_id
            AND r.scope_id = tr.scope_id AND r.deleted_at IS NULL
    ), binding_status AS (
        SELECT b.node_id,
               min({_STATUS_RANK.format(effective=_EFFECTIVE_STATUS)}) AS rank
        FROM bindings b
        {_BINDING_FROM}
        GROUP BY b.node_id
    ), direct_alerts AS (
        SELECT en.node_id,
               min(CASE WHEN e.current_severity IN ('P1','P2') THEN 1
                        WHEN e.current_severity IN ('P3','P4') THEN 2 ELSE 5 END) AS rank
        FROM alert_event_nodes en
        JOIN g ON g.scope_id = en.scope_id
        JOIN alert_events e ON e.id = en.event_id AND e.scope_id = en.scope_id
        WHERE e.lifecycle_status IN ('FIRING','PROCESSING')
        GROUP BY en.node_id
    ), ranked AS (
        SELECT n.*,
            da.rank AS direct_rank,
            LEAST(
                COALESCE(da.rank, 5),
                COALESCE(bs.rank, 5)
            ) AS best_rank
        FROM nodes n
        LEFT JOIN direct_alerts da ON da.node_id = n.id
        LEFT JOIN binding_status bs ON bs.node_id = n.id
    )
    SELECT g.id, g.scope_id, g.name, g.version, now() AS as_of,
        (SELECT jsonb_agg(jsonb_build_object(
            'id', rk.id, 'name', rk.name, 'type', rk.type,
            'health', CASE rk.best_rank
                WHEN 1 THEN 'CRITICAL' WHEN 2 THEN 'WARNING'
                WHEN 4 THEN 'NORMAL' ELSE 'UNKNOWN' END,
            'layout', COALESCE(rk.layout, 'null'::jsonb),
            'resource_ids', COALESCE((
                SELECT jsonb_agg(br.resource_id ORDER BY br.resource_name)
                FROM bindings br WHERE br.node_id = rk.id
            ), '[]'::jsonb),
            'resource_names', COALESCE((
                SELECT jsonb_agg(br.resource_name ORDER BY br.resource_name)
                FROM bindings br WHERE br.node_id = rk.id
            ), '[]'::jsonb),
            'version', rk.version,
            'best_rank', rk.best_rank
        ) ORDER BY rk.name, rk.id)
        FROM ranked rk) AS nodes,
        (SELECT jsonb_agg(jsonb_build_object(
            'id', te.id, 'from_node_id', te.from_node_id,
            'to_node_id', te.to_node_id, 'version', te.version
        ) ORDER BY te.created_at, te.id)
        FROM topo_edges te WHERE te.topology_id = g.id) AS edges
    FROM g
    """
)


def list_graphs(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require_scope(engine, caller, scope_id, request_id, "topology.read")
    with engine.connect() as conn:
        total = conn.execute(
            text("SELECT count(*) FROM topologies WHERE scope_id = CAST(:scope AS uuid)"),
            {"scope": scope_id},
        ).scalar_one()
        rows = conn.execute(
            text("""SELECT id, scope_id, name, version FROM topologies
            WHERE scope_id = CAST(:scope AS uuid)
            ORDER BY name ASC, id ASC LIMIT :limit OFFSET :offset"""),
            {"scope": scope_id, "limit": page_size, "offset": (page - 1) * page_size},
        ).mappings()
        items = [dict(row) for row in rows]
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


def create_graph(
    engine: Engine, caller: Principal, *, scope_id: UUID, name: str, request_id: UUID
) -> dict[str, Any]:
    _require_scope(engine, caller, scope_id, request_id, "topology.manage")
    cleaned = _clean_name(name)
    with engine.begin() as conn:
        exists = conn.execute(
            text("""SELECT 1 FROM topologies
            WHERE scope_id = CAST(:scope AS uuid) AND name = :name FOR KEY SHARE"""),
            {"scope": scope_id, "name": cleaned},
        ).first()
        if exists:
            raise AppError(409, "NAME_EXISTS")
        graph_id = uuid4()
        try:
            conn.execute(
                text("""INSERT INTO topologies(id,scope_id,name) VALUES
                (:id,:scope,:name)"""),
                {"id": graph_id, "scope": scope_id, "name": cleaned},
            )
        except sqlalchemy.exc.IntegrityError as exc:
            raise AppError(409, "NAME_EXISTS") from exc
        record(conn, caller, scope_id, "topology.create", {"name": cleaned}, request_id)
        return _graph_item(conn, graph_id)


def get_graph(
    engine: Engine, caller: Principal, graph_id: UUID, request_id: UUID
) -> dict[str, Any]:
    with engine.connect() as conn:
        scope = conn.execute(
            text("SELECT scope_id FROM topologies WHERE id = CAST(:graph AS uuid)"),
            {"graph": graph_id},
        ).scalar_one_or_none()
    if scope is None or not allows(caller, "topology.read", scope):
        raise AppError(404, "NOT_FOUND")
    return _graph_item(engine, graph_id)


def patch_graph(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    expected_version: int,
    name: str,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned = _clean_name(name)
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text(
                    """SELECT name, version FROM topologies
                    WHERE id = CAST(:graph AS uuid) FOR UPDATE"""
                ),
                {"graph": graph_id},
            )
            .mappings()
            .one()
        )
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        duplicate = conn.execute(
            text("""SELECT 1 FROM topologies
            WHERE scope_id = :scope AND name = :name AND id <> CAST(:graph AS uuid)"""),
            {"scope": scope, "name": cleaned, "graph": graph_id},
        ).first()
        if duplicate:
            raise AppError(409, "NAME_EXISTS")
        conn.execute(
            text("""UPDATE topologies SET name = :name, version = version + 1,
            updated_at = now() WHERE id = CAST(:graph AS uuid)"""),
            {"name": cleaned, "graph": graph_id},
        )
        record(conn, caller, scope, "topology.update", {"name": cleaned}, request_id)
    return _graph_item(engine, graph_id)


def delete_graph(
    engine: Engine, caller: Principal, graph_id: UUID, expected_version: int, request_id: UUID
) -> None:
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text("SELECT version FROM topologies WHERE id = CAST(:graph AS uuid) FOR UPDATE"),
                {"graph": graph_id},
            )
            .mappings()
            .one()
        )
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        active_nodes = conn.execute(
            text("""SELECT count(*) FROM topology_nodes
            WHERE topology_id = CAST(:graph AS uuid) AND deleted_at IS NULL"""),
            {"graph": graph_id},
        ).scalar_one()
        if active_nodes:
            raise AppError(409, "GRAPH_NOT_EMPTY")
        # 软删节点仅在其无任何引用（绑定行或事件历史）时随图清除；
        # 带引用的软删节点保留历史行，删除被拒绝（409）。
        referenced_soft = conn.execute(
            text("""
            SELECT count(*) FROM topology_nodes n
            WHERE n.topology_id = CAST(:graph AS uuid) AND n.deleted_at IS NOT NULL
              AND (
                  EXISTS (
                      SELECT 1 FROM topo_resources tr
                      WHERE tr.scope_id = n.scope_id AND tr.node_id = n.id
                  )
                  OR EXISTS (
                      SELECT 1 FROM alert_event_nodes en
                      WHERE en.scope_id = n.scope_id AND en.node_id = n.id
                  )
              )
            """),
            {"graph": graph_id},
        ).scalar_one()
        if referenced_soft:
            raise AppError(409, "NODE_IN_USE")
        conn.execute(
            text("""DELETE FROM topology_nodes
            WHERE topology_id = CAST(:graph AS uuid) AND deleted_at IS NOT NULL"""),
            {"graph": graph_id},
        )
        conn.execute(
            text("DELETE FROM topologies WHERE id = CAST(:graph AS uuid)"), {"graph": graph_id}
        )
        record(conn, caller, scope, "topology.delete", {}, request_id)


def create_node(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    *,
    name: str,
    type_name: str,
    layout: dict[str, Any] | None,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned, cleaned_type = _clean_node(name, type_name)
    with engine.begin() as conn:
        scope, count = _lock_graph_with_counts(conn, caller, graph_id)
        if count >= _MAX_NODES:
            raise AppError(422, "VALIDATION_ERROR", details={"field": "nodes", "reason": "budget"})
        node_id = uuid4()
        conn.execute(
            text("""INSERT INTO topology_nodes(id,scope_id,name,topology_id,type,layout)
            VALUES (:id,:scope,:name,:graph,:type,
                CAST(:layout AS jsonb))"""),
            {
                "id": node_id,
                "scope": scope,
                "name": cleaned,
                "graph": graph_id,
                "type": cleaned_type,
                "layout": json.dumps(layout) if layout is not None else None,
            },
        )
        record(conn, caller, scope, "topology.node.create", {"name": cleaned}, request_id)
        return _node_item(conn, graph_id, node_id, caller)


def patch_node(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    node_id: UUID,
    expected_version: int,
    *,
    name: str | None,
    type_name: str | None,
    layout: dict[str, Any] | None,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned = _clean_node(name, type_name) if (name or type_name) else (None, None)
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text("""SELECT name, type, version FROM topology_nodes
            WHERE id = CAST(:node AS uuid) AND topology_id = CAST(:graph AS uuid)
            AND deleted_at IS NULL FOR UPDATE"""),
                {"node": node_id, "graph": graph_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AppError(404, "NOT_FOUND")
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        conn.execute(
            text("""UPDATE topology_nodes SET name = COALESCE(:name, name),
            type = COALESCE(:type, type),
            layout = COALESCE(CAST(:layout AS jsonb), layout),
            version = version + 1 WHERE id = CAST(:node AS uuid)"""),
            {
                "name": cleaned[0],
                "type": cleaned[1],
                "layout": json.dumps(layout) if layout is not None else None,
                "node": node_id,
            },
        )
        record(
            conn,
            caller,
            scope,
            "topology.node.update",
            {"name": cleaned[0] or row["name"]},
            request_id,
        )
        return _node_item(conn, graph_id, node_id, caller)


def delete_node(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    node_id: UUID,
    expected_version: int,
    request_id: UUID,
) -> None:
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text("""SELECT version FROM topology_nodes
            WHERE id = CAST(:node AS uuid) AND topology_id = CAST(:graph AS uuid)
            AND deleted_at IS NULL FOR UPDATE"""),
                {"node": node_id, "graph": graph_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AppError(404, "NOT_FOUND")
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        edges = conn.execute(
            text("""SELECT count(*) FROM topo_edges
            WHERE topology_id = CAST(:graph AS uuid)
              AND (from_node_id = CAST(:node AS uuid) OR to_node_id = CAST(:node AS uuid))"""),
            {"graph": graph_id, "node": node_id},
        ).scalar_one()
        if edges:
            raise AppError(409, "NODE_IN_USE")
        active = conn.execute(
            text("""SELECT count(*) FROM alert_event_nodes en
            JOIN alert_events e ON e.id = en.event_id AND e.scope_id = en.scope_id
            WHERE en.scope_id = :scope AND en.node_id = CAST(:node AS uuid)
              AND e.lifecycle_status <> 'CLOSED'"""),
            {"scope": scope, "node": node_id},
        ).scalar_one()
        if active:
            raise AppError(409, "NODE_IN_USE")
        conn.execute(
            text("""UPDATE topology_nodes SET deleted_at = now()
            WHERE id = CAST(:node AS uuid)"""),
            {"node": node_id},
        )
        record(conn, caller, scope, "topology.node.delete", {}, request_id)


def list_nodes(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _authorize_graph(engine, caller, graph_id, request_id, "topology.read")
    with engine.connect() as conn:
        total = conn.execute(
            text("""SELECT count(*) FROM topology_nodes
            WHERE topology_id = CAST(:graph AS uuid) AND deleted_at IS NULL"""),
            {"graph": graph_id},
        ).scalar_one()
        rows = conn.execute(
            text("""SELECT id, name, type, layout, version FROM topology_nodes
            WHERE topology_id = CAST(:graph AS uuid) AND deleted_at IS NULL
            ORDER BY name ASC, id ASC LIMIT :limit OFFSET :offset"""),
            {"graph": graph_id, "limit": page_size, "offset": (page - 1) * page_size},
        ).mappings()
        items = [dict(row) for row in rows]
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


def list_edges(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _authorize_graph(engine, caller, graph_id, request_id, "topology.read")
    with engine.connect() as conn:
        total = conn.execute(
            text("SELECT count(*) FROM topo_edges WHERE topology_id = CAST(:graph AS uuid)"),
            {"graph": graph_id},
        ).scalar_one()
        rows = conn.execute(
            text("""SELECT id, from_node_id, to_node_id, version FROM topo_edges
            WHERE topology_id = CAST(:graph AS uuid)
            ORDER BY created_at ASC, id ASC LIMIT :limit OFFSET :offset"""),
            {"graph": graph_id, "limit": page_size, "offset": (page - 1) * page_size},
        ).mappings()
        items = [dict(row) for row in rows]
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


def create_edge(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    *,
    from_node_id: UUID,
    to_node_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        scope, count = _lock_graph_with_counts(conn, caller, graph_id, edges=True)
        if count >= _MAX_EDGES:
            raise AppError(422, "VALIDATION_ERROR", details={"field": "edges", "reason": "budget"})
        if from_node_id == to_node_id:
            raise AppError(
                422, "VALIDATION_ERROR", details={"field": "to_node_id", "reason": "self"}
            )
        _lock_node(conn, graph_id, from_node_id)
        _lock_node(conn, graph_id, to_node_id)
        duplicate = conn.execute(
            text("""SELECT 1 FROM topo_edges WHERE topology_id = CAST(:graph AS uuid)
            AND from_node_id = CAST(:from AS uuid) AND to_node_id = CAST(:to AS uuid)"""),
            {"graph": graph_id, "from": from_node_id, "to": to_node_id},
        ).first()
        if duplicate:
            raise AppError(409, "EDGE_EXISTS")
        edge_id = uuid4()
        try:
            conn.execute(
                text("""INSERT INTO topo_edges(id,topology_id,from_node_id,to_node_id)
                VALUES (:id,CAST(:graph AS uuid),CAST(:from AS uuid),CAST(:to AS uuid))"""),
                {"id": edge_id, "graph": graph_id, "from": from_node_id, "to": to_node_id},
            )
        except sqlalchemy.exc.IntegrityError as exc:
            raise AppError(409, "EDGE_EXISTS") from exc
        record(conn, caller, scope, "topology.edge.create", {}, request_id)
    return _edge_item(engine, edge_id)


def patch_edge(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    edge_id: UUID,
    expected_version: int,
    *,
    from_node_id: UUID,
    to_node_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text("""SELECT version FROM topo_edges
            WHERE id = CAST(:edge AS uuid) AND topology_id = CAST(:graph AS uuid) FOR UPDATE"""),
                {"edge": edge_id, "graph": graph_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AppError(404, "NOT_FOUND")
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        if from_node_id == to_node_id:
            raise AppError(
                422, "VALIDATION_ERROR", details={"field": "to_node_id", "reason": "self"}
            )
        _lock_node(conn, graph_id, from_node_id)
        _lock_node(conn, graph_id, to_node_id)
        duplicate = conn.execute(
            text("""SELECT 1 FROM topo_edges WHERE topology_id = CAST(:graph AS uuid)
            AND from_node_id = CAST(:from AS uuid) AND to_node_id = CAST(:to AS uuid)
            AND id <> CAST(:edge AS uuid)"""),
            {"graph": graph_id, "from": from_node_id, "to": to_node_id, "edge": edge_id},
        ).first()
        if duplicate:
            raise AppError(409, "EDGE_EXISTS")
        conn.execute(
            text("""UPDATE topo_edges SET from_node_id = CAST(:from AS uuid),
            to_node_id = CAST(:to AS uuid), version = version + 1
            WHERE id = CAST(:edge AS uuid)"""),
            {"from": from_node_id, "to": to_node_id, "edge": edge_id},
        )
        record(conn, caller, scope, "topology.edge.update", {}, request_id)
    return _edge_item(engine, edge_id)


def delete_edge(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    edge_id: UUID,
    expected_version: int,
    request_id: UUID,
) -> None:
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        row = (
            conn.execute(
                text("""SELECT version FROM topo_edges
            WHERE id = CAST(:edge AS uuid) AND topology_id = CAST(:graph AS uuid) FOR UPDATE"""),
                {"edge": edge_id, "graph": graph_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AppError(404, "NOT_FOUND")
        if row["version"] != expected_version:
            raise AppError(409, "VERSION_CONFLICT")
        conn.execute(
            text("DELETE FROM topo_edges WHERE id = CAST(:edge AS uuid)"), {"edge": edge_id}
        )
        record(conn, caller, scope, "topology.edge.delete", {}, request_id)


def put_bindings(
    engine: Engine,
    caller: Principal,
    graph_id: UUID,
    node_id: UUID,
    resource_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        scope = _lock_graph(conn, caller, graph_id)
        node = _lock_node(conn, graph_id, node_id)
        unique_ids = sorted(set(resource_ids))
        if unique_ids:
            bound_scopes = (
                conn.execute(
                    text(
                        """SELECT id, scope_id FROM resources
                    WHERE id = ANY(CAST(:ids AS uuid[]))
                      AND deleted_at IS NULL FOR SHARE"""
                    ).bindparams(bindparam("ids", expanding=False)),
                    {"ids": unique_ids},
                )
                .mappings()
                .all()
            )
            if len(bound_scopes) != len(unique_ids):
                raise AppError(
                    422, "VALIDATION_ERROR", details={"field": "resource_ids", "reason": "missing"}
                )
            foreign = [str(row["id"]) for row in bound_scopes if row["scope_id"] != scope]
            if foreign:
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": "resource_ids", "reason": "cross_scope"},
                )
        conn.execute(
            text("DELETE FROM topo_resources WHERE node_id = CAST(:node AS uuid)"),
            {"node": node_id},
        )
        for resource_id in unique_ids:
            conn.execute(
                text("""INSERT INTO topo_resources(node_id,resource_id,scope_id)
                VALUES (CAST(:node AS uuid),CAST(:resource AS uuid),:scope)
                ON CONFLICT (node_id,resource_id) DO NOTHING"""),
                {"node": node_id, "resource": resource_id, "scope": scope},
            )
        conn.execute(
            text("""UPDATE topology_nodes SET version = version + 1
            WHERE id = CAST(:node AS uuid)"""),
            {"node": node_id},
        )
        record(conn, caller, scope, "topology.node.bind", {"node": str(node["name"])}, request_id)
        return _node_item(conn, graph_id, node_id, caller)


def _lock_graph(conn: Connection, caller: Principal, graph_id: UUID) -> UUID:
    row = conn.execute(
        text("SELECT scope_id FROM topologies WHERE id = CAST(:graph AS uuid) FOR SHARE"),
        {"graph": graph_id},
    ).first()
    if row is None or not allows(caller, "topology.manage", row.scope_id):
        raise AppError(404, "NOT_FOUND")
    return row.scope_id


def _lock_graph_with_counts(
    conn: Connection, caller: Principal, graph_id: UUID, *, edges: bool = False
) -> tuple[UUID, int]:
    scope = _lock_graph(conn, caller, graph_id)
    table = "topo_edges" if edges else "topology_nodes"
    deleted_filter = "AND deleted_at IS NULL" if not edges else ""
    count = conn.execute(
        text(
            f"SELECT count(*) FROM {table} "
            f"WHERE topology_id = CAST(:graph AS uuid) {deleted_filter}"
        ),
        {"graph": graph_id},
    ).scalar_one()
    return scope, int(count)


def _lock_node(conn: Connection, graph_id: UUID, node_id: UUID) -> dict[str, Any]:
    row = (
        conn.execute(
            text("""SELECT id, name FROM topology_nodes
        WHERE id = CAST(:node AS uuid) AND topology_id = CAST(:graph AS uuid)
        AND deleted_at IS NULL FOR SHARE"""),
            {"node": node_id, "graph": graph_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "node_id", "reason": "graph"})
    return dict(row)


def _authorize_graph(
    engine: Engine, caller: Principal, graph_id: UUID, request_id: UUID, permission: str
) -> None:
    with engine.connect() as conn:
        scope = conn.execute(
            text("SELECT scope_id FROM topologies WHERE id = CAST(:graph AS uuid)"),
            {"graph": graph_id},
        ).scalar_one_or_none()
    if scope is None or not allows(caller, permission, scope):
        raise AppError(404, "NOT_FOUND")


def _affected_edge_ids(edges: list[dict[str, Any]], node_ranks: dict[str, int]) -> set[str]:
    """异常源（CRITICAL/WARNING）下游边的 BFS 标记，seen 防循环（总体设计 §9）。

    边 affected = 起点已被波及（异常或位于异常下游）；波及 ≠ 自身故障，
    不改写任何资源/节点状态（PRD §5.4.7）。
    """
    seen = {nid for nid, rank in node_ranks.items() if rank in (1, 2)}
    affected: set[str] = set()
    frontier = list(seen)
    while frontier:
        downstream = []
        for edge in edges:
            from_id = str(edge["from_node_id"])
            to_id = str(edge["to_node_id"])
            if from_id in seen:
                affected.add(str(edge["id"]))
                if to_id not in seen:
                    seen.add(to_id)
                    downstream.append(to_id)
        frontier = downstream
    return affected


_SUGGESTION_TEXTS = (
    (("database", "db", "mysql"), "检查连接数、慢 SQL、连接池和 CPU 负载。"),
    (("gateway", "auth", "认证"), "检查认证服务超时、网关错误率与所依赖 DB 的连接。"),
    (("mq", "queue", "kafka"), "检查消费者组状态与消息延迟。"),
)
_SUGGESTION_FALLBACK = "检查本节点运行指标、关联依赖与近期变更。"
_SUGGESTION_NOTE = "（示例，不代表根因）"


def suggestion_for(type_name: str) -> str:
    """FR-NODE-03：内置定位建议模板（文案来源 PRD:452），静态不含敏感数据。"""
    cleaned = (type_name or "").lower()
    body = _SUGGESTION_FALLBACK
    for keywords, text_value in _SUGGESTION_TEXTS:
        if any(keyword in cleaned for keyword in keywords):
            body = text_value
            break
    return f"{body}{_SUGGESTION_NOTE}"


def _graph_item(source: Engine | Connection, graph_id: UUID) -> dict[str, Any]:
    if isinstance(source, Engine):
        with source.connect() as conn:
            return _graph_item(conn, graph_id)
    row = source.execute(_SNAPSHOT_SQL, {"graph": graph_id}).mappings().one()
    item = dict(row)
    for key in ("nodes", "edges"):
        value = item[key]
        if isinstance(value, str):
            item[key] = json.loads(value) if value else []
        else:
            item[key] = value or []
    node_ranks = {
        str(node["id"]): int(node.pop("best_rank")) for node in item["nodes"] if "best_rank" in node
    }
    affected = _affected_edge_ids(item["edges"], node_ranks)
    for edge in item["edges"]:
        edge["affected"] = str(edge["id"]) in affected
    return item


def _node_item(engine: Engine, graph_id: UUID, node_id: UUID, caller: Principal) -> dict[str, Any]:
    snapshot = _graph_item(engine, graph_id)
    for node in snapshot["nodes"]:
        if str(node["id"]) == str(node_id):
            return node
    raise AppError(404, "NOT_FOUND")


def _edge_item(engine: Engine, edge_id: UUID) -> dict[str, Any]:
    row = None
    with engine.connect() as conn:
        row = (
            conn.execute(
                text("""SELECT id, topology_id, from_node_id, to_node_id, version
            FROM topo_edges WHERE id = CAST(:edge AS uuid)"""),
                {"edge": edge_id},
            )
            .mappings()
            .one()
        )
        graph_id = row["topology_id"]
    snapshot = _graph_item(engine, graph_id)
    for edge in snapshot["edges"]:
        if str(edge["id"]) == str(edge_id):
            return edge
    raise AppError(404, "NOT_FOUND")


def _clean_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned or len(cleaned) > 128:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "name", "reason": "invalid"})
    return cleaned


def _clean_node(name: str | None, type_name: str | None) -> tuple[str | None, str | None]:
    cleaned_name = name.strip() if isinstance(name, str) else None
    if cleaned_name is not None and not (1 <= len(cleaned_name) <= 256):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "name", "reason": "invalid"})
    cleaned_type = type_name.strip() if isinstance(type_name, str) else None
    if cleaned_type is not None and not (1 <= len(cleaned_type) <= 64):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "type", "reason": "invalid"})
    return cleaned_name, cleaned_type


def record(
    conn: Connection,
    caller: Principal,
    scope_id: UUID,
    action: str,
    after: dict[str, Any],
    request_id: UUID,
) -> None:
    insert_audit(
        conn,
        scope_id=scope_id,
        actor_id=caller.user_id,
        actor_type="USER",
        action=action,
        object_type="topology",
        object_id=None,
        request_id=request_id,
        result="SUCCESS",
        before=None,
        after=after,
    )


def _require_scope(
    engine: Engine, caller: Principal, scope_id: UUID, request_id: UUID, permission: str
) -> None:
    if not allows(caller, permission, scope_id):
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=None,
                actor_id=caller.user_id,
                actor_type="USER",
                action=permission,
                object_type="topology",
                object_id=None,
                request_id=request_id,
                result="DENIED",
                before=None,
                after={},
            )
        raise AppError(403, "FORBIDDEN")
