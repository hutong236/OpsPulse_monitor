"""Scoped preview windows. These records never change Alertmanager or event state."""

from datetime import UTC
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import idempotency_finish
from app.domains.identity.service import canonical_hash, idempotency_enter
from app.domains.notification.service import write

# 读取时静默评估。e 为 alert_events 别名，须位于包含该片段的语句作用域内。
# notification_muted 列当前没有写者，且窗口记录从不改变事件状态（#21 边界），
# 因此静默判定按 enabled 窗口在 now() 读取时评估，不写事件表。
# 与 escalation 的匹配口径一致（severity/resource 任一维度可选）；
# 该候选解释待 D07/DD-05 批准时复核，调度与列写入另行评审。
_MUTED_MATCH = """
EXISTS (
    SELECT 1 FROM notification_windows w
    WHERE w.enabled AND w.scope_id = e.scope_id
      AND (w.severity IS NULL OR w.severity = e.created_severity)
      AND (w.resource_id IS NULL
          OR (e.resource_id IS NOT NULL AND w.resource_id = e.resource_id))
      AND w.starts_at <= now() AND w.ends_at > now()
)
"""


def muted_match() -> str:
    """Return the read-time mute evaluation SQL fragment."""
    return _MUTED_MATCH


def _visible(caller: Principal, scope: UUID) -> bool:
    return allows(caller, "resource.read", scope) or allows(caller, "resource.manage", scope)


def _item(row: Any) -> dict[str, Any]:
    item = dict(row)
    item["matchers"] = {k: item.pop(k) for k in ("severity", "resource_id", "all_scope")}
    return item


def _get(db: Connection, caller: Principal, id: UUID, lock: bool = False) -> dict[str, Any]:
    row = (
        db.execute(
            text(
                "SELECT * FROM notification_windows WHERE id=:id" + (" FOR UPDATE" if lock else "")
            ),
            {"id": id},
        )
        .mappings()
        .first()
    )
    if (
        not row
        or not allows(caller, "policy.manage", row["scope_id"])
        or (row["resource_id"] and not _visible(caller, row["scope_id"]))
    ):
        raise AppError(404, "NOT_FOUND")
    return _item(row)


def get(engine: Engine, caller: Principal, id: UUID) -> dict[str, Any]:
    with engine.connect() as db:
        return _get(db, caller, id)


def listing(
    engine: Engine, caller: Principal, scope: UUID, active: bool | None, page: int, size: int
) -> dict[str, Any]:
    if not allows(caller, "policy.manage", scope):
        raise AppError(403, "FORBIDDEN")
    query = """ FROM notification_windows WHERE scope_id=:scope
        AND (:resources OR resource_id IS NULL)
        AND (CAST(:active AS boolean) IS NULL OR
            (enabled AND starts_at<=now() AND ends_at>now())=:active)"""
    params = {
        "scope": scope,
        "active": active,
        "resources": _visible(caller, scope),
        "size": size,
        "offset": (page - 1) * size,
    }
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        total = db.scalar(text("SELECT count(*)" + query), params)
        rows = db.execute(
            text("SELECT *" + query + " ORDER BY starts_at DESC,id LIMIT :size OFFSET :offset"),
            params,
        ).mappings()
        return dict(items=[_item(row) for row in rows], page=page, page_size=size, total=total)


def _validated(
    db: Connection, caller: Principal, body: dict[str, Any], *, disabling: bool = False
) -> dict[str, Any]:
    scope = body["scope_id"]
    if not allows(caller, "policy.manage", scope):
        raise AppError(403, "FORBIDDEN")
    if body["starts_at"] >= body["ends_at"]:
        raise AppError(422, "VALIDATION_ERROR")
    filters = body["matchers"]
    resource = filters["resource_id"]
    if filters["all_scope"] == bool(resource or filters["severity"]):
        raise AppError(422, "VALIDATION_ERROR")
    if (
        resource
        and not disabling
        and (
            not _visible(caller, scope)
            or not db.scalar(
                text("""
        SELECT 1 FROM resources WHERE scope_id=:scope AND id=:id
          AND deleted_at IS NULL FOR SHARE"""),
                {"scope": scope, "id": resource},
            )
        )
    ):
        raise AppError(422, "VALIDATION_ERROR")
    return {
        "scope": scope,
        "start": body["starts_at"].astimezone(UTC),
        "end": body["ends_at"].astimezone(UTC),
        "enabled": body["enabled"],
        **filters,
    }


def create(
    engine: Engine, caller: Principal, request_id: UUID, body: dict[str, Any], key: str, ttl: int
) -> dict[str, Any]:
    id = uuid4()
    action = "notification_window.create"
    with write(engine, caller, request_id, action, id) as (db, changes):
        params = _validated(db, caller, body)
        if not key.strip():
            raise AppError(422, "VALIDATION_ERROR")
        actor = str(caller.user_id)
        digest = canonical_hash({k: str(v) for k, v in params.items()})
        replay = idempotency_enter(
            db, actor_key=actor, operation=action, key=key, request_hash=digest, ttl_seconds=ttl
        )
        changes.update(scope_id=params["scope"])
        if replay:
            changes["replayed"] = True
            changes["audit_object_id"] = UUID(replay["response"]["id"])
            return _get(db, caller, UUID(replay["response"]["id"]))
        db.execute(
            text("""INSERT INTO notification_windows
            (id,scope_id,starts_at,ends_at,enabled,resource_id,severity,all_scope)
            VALUES (:id,:scope,:start,:end,:enabled,:resource_id,:severity,:all_scope)"""),
            dict(params, id=id),
        )
        idempotency_finish(
            db,
            actor_key=actor,
            operation=action,
            key=key,
            status_code=201,
            response={"id": str(id)},
        )
        changes.update(version=1, enabled=params["enabled"], digest=digest)
        return _get(db, caller, id)


def patch(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    id: UUID,
    version: int,
    updates: dict[str, Any],
) -> dict[str, Any]:
    with write(engine, caller, request_id, "notification_window.update", id) as (db, changes):
        row = _get(db, caller, id, True)
        if row["version"] != version:
            raise AppError(409, "VERSION_CONFLICT")
        if not updates or None in updates.values():
            raise AppError(422, "VALIDATION_ERROR")
        row.update(updates)
        params = _validated(db, caller, row, disabling=updates == {"enabled": False})
        db.execute(
            text("""UPDATE notification_windows SET starts_at=:start,ends_at=:end,
            enabled=:enabled,resource_id=:resource_id,severity=:severity,
            all_scope=:all_scope,version=version+1 WHERE id=:id"""),
            dict(params, id=id),
        )
        changes.update(
            scope_id=params["scope"],
            version=version + 1,
            enabled=params["enabled"],
            fields=sorted(updates),
        )
        return _get(db, caller, id)
