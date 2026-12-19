"""Recipient-scoped reads and audited administrative transitions."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import idempotency_finish, insert_audit
from app.domains.identity.service import canonical_hash, idempotency_enter


def scopes(caller: Principal, *permissions: str) -> list[UUID]:
    result = [
        s
        for p, s in caller.grant_pairs
        if p == "alert.read" and any(allows(caller, perm, s) for perm in permissions)
    ]
    if not result:
        raise AppError(403, "FORBIDDEN")
    return result


@contextmanager
def write(
    engine: Engine, caller: Principal, request_id: UUID, action: str, item: UUID | None
) -> Iterator[tuple[Connection, dict[str, Any]]]:
    context = dict(
        actor_type="USER",
        actor_id=caller.user_id,
        request_id=request_id,
        action=action,
        object_type=action.split(".")[0],
        before=None,
    )
    try:
        with engine.begin() as conn:
            changes: dict[str, Any] = {}
            yield conn, changes
            scope = changes.pop("scope_id", None)
            insert_audit(
                conn,
                **context,
                object_id=changes.pop("audit_object_id", item),
                scope_id=scope,
                result="SUCCESS",
                after=changes,
            )
    except Exception as exc:
        denied = isinstance(exc, AppError) and exc.status_code in (403, 404)
        with engine.begin() as audit:
            insert_audit(
                audit,
                **context,
                scope_id=None,
                object_id=None,
                result="DENIED" if denied else "FAILURE",
                after={},
            )
        raise


def inbox(
    engine: Engine, caller: Principal, unread: bool | None, page: int, size: int
) -> dict[str, Any]:
    permitted = scopes(caller, "inbox.read")
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        params = {
            "user": caller.user_id,
            "scopes": permitted,
            "unread": unread,
            "size": size,
            "offset": (page - 1) * size,
        }
        visible = """FROM inbox_messages m
            JOIN contacts c ON c.scope_id=m.scope_id AND c.user_id=m.recipient_user_id
            WHERE c.enabled AND m.recipient_user_id=:user AND m.scope_id=ANY(:scopes)"""
        match = "(CAST(:unread AS boolean) IS NULL OR (m.read_at IS NULL)=:unread)"
        counts = (
            db.execute(
                text(f"""SELECT count(*) FILTER(WHERE {match}) AS total,
            count(*) FILTER(WHERE m.read_at IS NULL) AS unread_count,now() AS as_of
            {visible}"""),
                params,
            )
            .mappings()
            .one()
        )
        rows = (
            db.execute(
                text(f"""SELECT m.id,m.scope_id,m.event_id,m.subject,m.read_at,m.created_at
            {visible} AND {match} ORDER BY m.created_at DESC,m.id LIMIT :size OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
    return dict(counts, items=rows, page=page, page_size=size)


def mark_read(
    engine: Engine, caller: Principal, request_id: UUID, message_id: UUID
) -> dict[str, Any]:
    with write(engine, caller, request_id, "inbox.mark_read", message_id) as (db, changes):
        permitted = [
            s for s in scopes(caller, "inbox.read") if allows(caller, "inbox.mark_read", s)
        ]
        if not permitted:
            raise AppError(403, "FORBIDDEN")
        row = db.execute(
            text("""UPDATE inbox_messages m SET read_at=COALESCE(read_at,clock_timestamp())
            FROM contacts c WHERE m.id=:id AND m.recipient_user_id=:user
            AND m.scope_id=ANY(:scopes) AND c.scope_id=m.scope_id
            AND c.user_id=m.recipient_user_id AND c.enabled
            RETURNING m.id,m.scope_id,m.read_at"""),
            {"id": message_id, "user": caller.user_id, "scopes": permitted},
        ).first()
        if not row:
            raise AppError(404, "NOT_FOUND")
        changes.update(scope_id=row.scope_id, read=True)
        return {"id": row.id, "read_at": row.read_at}


_FIELDS = "id,event_id,scope_id,channel_kind,status,version,attempt_count,simulated,last_error"


def jobs(
    engine: Engine,
    caller: Principal,
    page: int,
    size: int,
    scope: UUID | None,
    event: UUID | None,
    status: str | None,
    stage: str | None,
) -> dict[str, Any]:
    permitted = scopes(caller, "notification.retry", "notification.reconcile")
    if scope is not None:
        if scope not in permitted:
            raise AppError(403, "FORBIDDEN")
        permitted = [scope]
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        params = {"scopes": permitted, "size": size, "offset": (page - 1) * size}
        sql = "FROM notification_jobs WHERE scope_id=ANY(:scopes)"
        for field, value in (("event_id", event), ("status", status), ("stage", stage)):
            if value is not None:
                sql += f" AND {field}=:{field}"
                params[field] = value
        total = db.scalar(text("SELECT count(*) " + sql), params)
        rows = (
            db.execute(
                text(f"""SELECT {_FIELDS} {sql}
            ORDER BY scheduled_at DESC,id LIMIT :size OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
    return {"items": rows, "total": total, "page": page, "page_size": size}


def change_job(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    job_id: UUID,
    key: str,
    ttl: int,
    body: dict[str, Any],
    *,
    retry: bool,
    app_env: str,
) -> dict[str, Any]:
    action = "notification.retry" if retry else "notification.reconcile"
    with write(engine, caller, request_id, action, job_id) as (db, changes):
        if app_env not in {"test", "local"}:
            raise AppError(403, "FORBIDDEN")
        if not key.strip() or not body["reason"].strip():
            raise AppError(422, "VALIDATION_ERROR")
        row = db.execute(
            text("""SELECT * FROM notification_jobs
            WHERE id=:id AND scope_id=ANY(:scopes) AND simulated FOR UPDATE"""),
            {"id": job_id, "scopes": scopes(caller, action)},
        ).first()
        if not row:
            raise AppError(404, "NOT_FOUND")
        changes["scope_id"] = row.scope_id
        actor = str(caller.user_id)
        replay = idempotency_enter(
            db,
            actor_key=actor,
            operation=action,
            key=key,
            request_hash=canonical_hash({"job": str(job_id), **body}),
            ttl_seconds=ttl,
        )
        if replay:
            changes["replayed"] = True
            return replay["response"]
        if row.version != body["expected_version"]:
            raise AppError(409, "VERSION_CONFLICT")
        if row.status != ("FAILED" if retry else "UNKNOWN"):
            raise AppError(409, "INVALID_STATE")
        # 策略版本失效标注（FR-NOTIFY-05）：显式重解记录所用版本是否已非当前启用版本。
        policy_stale = False
        if row.policy_version_id is not None:
            active = db.execute(
                text("""SELECT id FROM notification_policies
                WHERE enabled AND active_version_id = :vid"""),
                {"vid": row.policy_version_id},
            ).scalar_one_or_none()
            policy_stale = active is None
        changes["policy_version_stale"] = policy_stale
        status = "PENDING" if retry else body["outcome"]
        updated = dict(
            db.execute(
                text(f"""UPDATE notification_jobs
            SET status=:status,version=version+1,available_at=now(),last_error=NULL
            WHERE id=:id RETURNING {_FIELDS}"""),
                {"id": job_id, "status": status},
            )
            .mappings()
            .one()
        )
        for field in ("id", "event_id", "scope_id"):
            updated[field] = str(updated[field])
        changes.update(status=status, reason=body["reason"], evidence_ref=body.get("evidence_ref"))
        idempotency_finish(
            db,
            actor_key=actor,
            operation=action,
            key=key,
            status_code=202 if retry else 200,
            response=updated,
        )
        return updated
