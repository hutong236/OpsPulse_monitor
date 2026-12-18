"""Scoped, read-only manual alert targets."""

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows


def _scopes(caller: Principal, permission: str) -> list[UUID]:
    granted = [
        s for p, s in caller.grant_pairs if p == "alert.manual" and allows(caller, "alert.read", s)
    ]
    if not granted:
        raise AppError(403, "FORBIDDEN")
    return [s for s in granted if allows(caller, permission, s)]


def targets(conn: Connection, caller: Principal, search: str, page: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        text("""
      SELECT * FROM (
        SELECT 'node' AS kind,id,scope_id,name FROM topology_nodes
        WHERE scope_id=ANY(:nodes) AND deleted_at IS NULL
        UNION ALL
        SELECT 'resource',id,scope_id,name FROM resources
        WHERE scope_id=ANY(:resources) AND deleted_at IS NULL
      ) t WHERE strpos(lower(name),lower(:search))>0
      ORDER BY name,kind,id LIMIT 100 OFFSET :offset"""),
        {
            "nodes": _scopes(caller, "topology.read"),
            "resources": _scopes(caller, "resource.read"),
            "search": search,
            "offset": 100 * (page - 1),
        },
    ).mappings()
    return [dict(row) for row in rows]


def lock_targets(
    conn: Connection, caller: Principal, resource_id: UUID | None, node_ids: list[UUID]
) -> UUID:
    rows = (
        conn.execute(
            text("""
        SELECT scope_id FROM topology_nodes WHERE id=ANY(:ids)
        AND deleted_at IS NULL AND scope_id=ANY(:scopes) ORDER BY id FOR SHARE
    """),
            {"ids": node_ids, "scopes": _scopes(caller, "topology.read")},
        )
        .scalars()
        .all()
    )
    if len(rows) != len(node_ids):
        raise AppError(422, "VALIDATION_ERROR")
    scopes = set(rows)
    if resource_id:
        scope = conn.scalar(
            text("""
            SELECT scope_id FROM resources WHERE id=:id AND deleted_at IS NULL
            AND scope_id=ANY(:scopes) FOR SHARE
        """),
            {"id": resource_id, "scopes": _scopes(caller, "resource.read")},
        )
        if scope is None:
            raise AppError(422, "VALIDATION_ERROR")
        scopes.add(scope)
    if len(scopes) != 1:
        raise AppError(422, "VALIDATION_ERROR")
    return scopes.pop()
