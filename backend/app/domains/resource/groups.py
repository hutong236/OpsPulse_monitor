"""资源分组与同域成员（S7-02 / #27 / FR-RES-05）。

契约 docs/design/01:23（表）、02:84-85（路由，resource.read/manage 成对复用，
不新增权限点）。成员必须与分组同 scope 且未删除；分组重叠的资源在报表聚合
按 DISTINCT 去重（FRS :197）。列表/详情对越权与不存在一律 404 掩码。
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit

_LIST_SQL = text(
    """
    SELECT g.id, g.scope_id, g.name, g.created_at,
           count(m.resource_id) AS member_count,
           array_agg(m.resource_id ORDER BY m.resource_id)
               FILTER (WHERE m.resource_id IS NOT NULL) AS resource_ids
    FROM resource_groups g
    LEFT JOIN resource_group_members m ON m.group_id = g.id
    WHERE g.scope_id = CAST(:scope AS uuid) AND g.deleted_at IS NULL
      AND (CAST(:search AS text) IS NULL OR g.name ILIKE
           '%' || CAST(:search AS text) || '%' ESCAPE '\\')
    GROUP BY g.id
    ORDER BY g.created_at DESC, g.id ASC
    LIMIT CAST(:limit AS int) OFFSET CAST(:offset AS int)
    """
)

_COUNT_SQL = text(
    """
    SELECT count(*) FROM resource_groups g
    WHERE g.scope_id = CAST(:scope AS uuid) AND g.deleted_at IS NULL
      AND (CAST(:search AS text) IS NULL OR g.name ILIKE
           '%' || CAST(:search AS text) || '%' ESCAPE '\\')
    """
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _require(
    engine: Engine,
    caller: Principal,
    permission: str,
    scope_id: UUID,
    request_id: UUID,
    action: str,
) -> None:
    if not allows(caller, permission, scope_id):
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="resource_group",
                object_id=None,
                request_id=request_id,
                result="DENIED",
                before=None,
                after={},
            )
        raise AppError(403, "FORBIDDEN")


def _payload(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "name": row["name"],
        "member_count": int(row["member_count"]),
        "resource_ids": [str(r) for r in (row["resource_ids"] or [])],
        "created_at": row["created_at"],
    }


def _locked_visible(conn: Connection, caller: Principal, group_id: UUID):
    """可见性门：不存在/软删/无读权限一律 404 掩码。"""
    row = (
        conn.execute(
            text("SELECT * FROM resource_groups WHERE id = CAST(:id AS uuid) FOR UPDATE"),
            {"id": str(group_id)},
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["deleted_at"] is not None:
        raise AppError(404, "NOT_FOUND")
    if not (
        allows(caller, "resource.read", row["scope_id"])
        or allows(caller, "resource.manage", row["scope_id"])
    ):
        raise AppError(404, "NOT_FOUND")
    return row


def _require_manage(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    request_id: UUID,
    action: str,
    object_id: UUID,
) -> None:
    """动作门：有读无写 403 + DENIED 审计（设计 07:28，与 resource 域先例一致）。"""
    if not allows(caller, "resource.manage", scope_id):
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="resource_group",
                object_id=object_id,
                request_id=request_id,
                result="DENIED",
                before=None,
                after={},
            )
        raise AppError(403, "FORBIDDEN")


def _validate_members(conn: Connection, scope_id: UUID, resource_ids: list[UUID]) -> list[UUID]:
    unique = sorted({r for r in resource_ids})
    if not unique:
        return []
    rows = (
        conn.execute(
            text(
                """SELECT id FROM resources
        WHERE scope_id = CAST(:scope AS uuid) AND deleted_at IS NULL
          AND id = ANY(CAST(:ids AS uuid[]))"""
            ),
            {"scope": str(scope_id), "ids": [str(r) for r in unique]},
        )
        .scalars()
        .all()
    )
    found = {r for r in rows}
    missing = [str(r) for r in unique if r not in found]
    if missing:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={
                "field": "resource_ids",
                "reason": "unknown_or_cross_scope",
                "missing": missing,
            },
        )
    return unique


def _replace_members(
    conn: Connection, group_id: UUID, scope_id: UUID, current: set[UUID], target: list[UUID]
) -> None:
    target_set = {r for r in target}
    to_remove = current - target_set
    to_add = target_set - current
    if to_remove:
        conn.execute(
            text(
                """DELETE FROM resource_group_members
        WHERE group_id = CAST(:gid AS uuid)
          AND resource_id = ANY(CAST(:ids AS uuid[]))"""
            ),
            {"gid": str(group_id), "ids": [str(r) for r in to_remove]},
        )
    for resource_id in sorted(to_add):
        # scope_id 双写以落实复合 FK 同域兜底（设计 01:23）。
        conn.execute(
            text(
                """INSERT INTO resource_group_members(group_id, resource_id, scope_id)
        VALUES (CAST(:gid AS uuid), CAST(:rid AS uuid), CAST(:sid AS uuid))
        ON CONFLICT DO NOTHING"""
            ),
            {"gid": str(group_id), "rid": str(resource_id), "sid": str(scope_id)},
        )


def _current_members(conn: Connection, group_id: UUID) -> set[UUID]:
    rows = conn.execute(
        text("SELECT resource_id FROM resource_group_members WHERE group_id = CAST(:id AS uuid)"),
        {"id": str(group_id)},
    ).scalars()
    return {r for r in rows}


def list_groups(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    search: str | None,
    page: int,
    page_size: int,
    business_tz: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "resource.read", scope_id, request_id, "resource_group.list")
    # count 与 list 必须共用同一转义口径，否则通配符搜索下 total 与分页不一致。
    escaped_search = _escape_like(search.strip()) if search and search.strip() else None
    with engine.connect() as conn:
        total = conn.execute(
            _COUNT_SQL,
            {"scope": str(scope_id), "search": escaped_search},
        ).scalar_one()
        rows = (
            conn.execute(
                _LIST_SQL,
                {
                    "scope": str(scope_id),
                    "search": escaped_search,
                    "limit": page_size,
                    "offset": (page - 1) * page_size,
                },
            )
            .mappings()
            .all()
        )
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    return {
        "items": [_payload(row) for row in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": business_tz,
    }


def create_group(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    name: str,
    resource_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "resource.manage", scope_id, request_id, "resource_group.create")
    cleaned = (name or "").strip()
    if not cleaned or len(cleaned) > 128:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "name", "reason": "invalid"})
    group_id = uuid4()
    try:
        with engine.begin() as conn:
            members = _validate_members(conn, scope_id, resource_ids)
            conn.execute(
                text(
                    """INSERT INTO resource_groups(id, scope_id, name)
            VALUES (CAST(:id AS uuid), CAST(:scope AS uuid), :name)"""
                ),
                {"id": group_id, "scope": str(scope_id), "name": cleaned},
            )
            _replace_members(conn, group_id, scope_id, set(), members)
            row = (
                conn.execute(
                    text(
                        """SELECT g.id, g.scope_id, g.name, g.created_at,
                   count(m.resource_id) AS member_count,
                   array_agg(m.resource_id ORDER BY m.resource_id)
                       FILTER (WHERE m.resource_id IS NOT NULL) AS resource_ids
            FROM resource_groups g
            LEFT JOIN resource_group_members m ON m.group_id = g.id
            WHERE g.id = CAST(:id AS uuid) GROUP BY g.id"""
                    ),
                    {"id": str(group_id)},
                )
                .mappings()
                .one()
            )
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="resource_group.create",
                object_type="resource_group",
                object_id=group_id,
                request_id=request_id,
                result="SUCCESS",
                before=None,
                after={"name": cleaned, "members": len(members)},
            )
    except IntegrityError as exc:
        raise AppError(
            409,
            "NAME_CONFLICT",
            details={"reason": "name_taken_in_scope", "field": "name"},
        ) from exc
    return _payload(row)


def get_group(
    engine: Engine, caller: Principal, group_id: UUID, request_id: UUID
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    """SELECT g.id, g.scope_id, g.name, g.created_at,
               count(m.resource_id) AS member_count,
               array_agg(m.resource_id ORDER BY m.resource_id)
                   FILTER (WHERE m.resource_id IS NOT NULL) AS resource_ids
        FROM resource_groups g
        LEFT JOIN resource_group_members m ON m.group_id = g.id
        WHERE g.id = CAST(:id AS uuid) AND g.deleted_at IS NULL GROUP BY g.id"""
                ),
                {"id": str(group_id)},
            )
            .mappings()
            .one_or_none()
        )
    if row is None or not (
        allows(caller, "resource.read", row["scope_id"])
        or allows(caller, "resource.manage", row["scope_id"])
    ):
        raise AppError(404, "NOT_FOUND")
    return _payload(row)


def patch_group(
    engine: Engine,
    caller: Principal,
    *,
    group_id: UUID,
    name: str | None,
    resource_ids: list[UUID] | None,
    request_id: UUID,
) -> dict[str, Any]:
    try:
        with engine.begin() as conn:
            row = _locked_visible(conn, caller, group_id)
            _require_manage(
                engine,
                caller,
                row["scope_id"],
                request_id,
                "resource_group.patch",
                group_id,
            )
            if name is not None:
                cleaned = name.strip()
                if not cleaned or len(cleaned) > 128:
                    raise AppError(
                        422, "VALIDATION_ERROR", details={"field": "name", "reason": "invalid"}
                    )
                conn.execute(
                    text("UPDATE resource_groups SET name = :name WHERE id = CAST(:id AS uuid)"),
                    {"name": cleaned, "id": str(group_id)},
                )
            if resource_ids is not None:
                members = _validate_members(conn, row["scope_id"], resource_ids)
                _replace_members(
                    conn, group_id, row["scope_id"], _current_members(conn, group_id), members
                )
            updated = (
                conn.execute(
                    text(
                        """SELECT g.id, g.scope_id, g.name, g.created_at,
                   count(m.resource_id) AS member_count,
                   array_agg(m.resource_id ORDER BY m.resource_id)
                       FILTER (WHERE m.resource_id IS NOT NULL) AS resource_ids
            FROM resource_groups g
            LEFT JOIN resource_group_members m ON m.group_id = g.id
            WHERE g.id = CAST(:id AS uuid) GROUP BY g.id"""
                    ),
                    {"id": str(group_id)},
                )
                .mappings()
                .one()
            )
            insert_audit(
                conn,
                scope_id=row["scope_id"],
                actor_id=caller.user_id,
                actor_type="USER",
                action="resource_group.patch",
                object_type="resource_group",
                object_id=group_id,
                request_id=request_id,
                result="SUCCESS",
                before={"name": row["name"]},
                after={
                    "name": updated["name"],
                    "members": int(updated["member_count"]),
                },
            )
    except IntegrityError as exc:
        raise AppError(
            409,
            "NAME_CONFLICT",
            details={"reason": "name_taken_in_scope", "field": "name"},
        ) from exc
    return _payload(updated)


def delete_group(engine: Engine, caller: Principal, group_id: UUID, request_id: UUID) -> None:
    with engine.begin() as conn:
        row = _locked_visible(conn, caller, group_id)
        _require_manage(
            engine, caller, row["scope_id"], request_id, "resource_group.delete", group_id
        )
        members = _current_members(conn, group_id)
        if members:
            raise AppError(
                409,
                "GROUP_NOT_EMPTY",
                details={"reason": "clear_members_first", "members": len(members)},
            )
        conn.execute(
            text("UPDATE resource_groups SET deleted_at = now() WHERE id = CAST(:id AS uuid)"),
            {"id": str(group_id)},
        )
        insert_audit(
            conn,
            scope_id=row["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="resource_group.delete",
            object_type="resource_group",
            object_id=group_id,
            request_id=request_id,
            result="SUCCESS",
            before={"name": row["name"]},
            after=None,
        )
