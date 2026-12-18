"""人工事件不生成 Webhook、源成员、自动恢复或聚合记录。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.alert import repository as repo
from app.domains.alert.disposal import _append_user_timeline, _check_version
from app.domains.alert.intents import cancel_pending_escalation_intents, enqueue_intent
from app.domains.alert.read import get_event
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import idempotency_finish, insert_audit
from app.domains.identity.service import canonical_hash, idempotency_enter
from app.domains.resource.evidence import sync_resource_health_evidence
from app.domains.topology.selection import lock_targets


@contextmanager
def _transaction(
    engine: Engine, caller: Principal, request_id: UUID, action: str
) -> Iterator[Connection]:
    try:
        with engine.begin() as conn:
            yield conn
    except Exception as exc:
        denied = isinstance(exc, AppError) and exc.status_code in (403, 404)
        with engine.begin() as audit:
            insert_audit(
                audit,
                scope_id=None,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="alert_event",
                object_id=None,
                request_id=request_id,
                result="DENIED" if denied else "FAILURE",
                before=None,
                after={},
            )
        raise


def _record(
    conn: Connection,
    caller: Principal,
    event_id: UUID,
    request_id: UUID,
    before: dict[str, Any] | None = None,
) -> None:
    event = repo.lock_event(conn, event_id)
    assert event
    action = "RECOVERED" if before else "CREATED"
    meta = {
        "lifecycle_status": event["lifecycle_status"],
        "version": event["version"],
        "severity": event["current_severity"],
    }
    scope = event["scope_id"]
    _append_user_timeline(
        conn,
        event_id=event_id,
        scope_id=scope,
        action=action,
        actor_id=caller.user_id,
        metadata=meta,
    )
    insert_audit(
        conn,
        scope_id=scope,
        actor_id=caller.user_id,
        actor_type="USER",
        action="alert.recover" if before else "alert.manual",
        object_type="alert_event",
        object_id=event_id,
        request_id=request_id,
        result="SUCCESS",
        before=before,
        after=meta,
    )
    enqueue_intent(
        conn,
        scope_id=scope,
        event_id=event_id,
        intent_type="EVENT_" + action,
        severity=event["current_severity"],
        lifecycle_status=event["lifecycle_status"],
        source_still_firing=False,
        dedupe_key=f"manual:{event_id}:{action}",
        payload={"event_id": str(event_id), "actor_id": str(caller.user_id), **meta},
    )
    sync_resource_health_evidence(conn, event["resource_id"])


def register(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    *,
    key: str,
    ttl: int,
    title: str,
    severity: str,
    resource_id: UUID | None,
    node_ids: list[UUID],
    description: str | None,
) -> dict[str, Any]:
    with _transaction(engine, caller, request_id, "alert.manual") as conn:
        title = title.strip()
        if not title or not key.strip() or "\x00" in title + (description or ""):
            raise AppError(422, "VALIDATION_ERROR")
        node_ids = sorted(set(node_ids))
        scope = lock_targets(conn, caller, resource_id, node_ids)
        digest = canonical_hash(
            {
                "title": title,
                "severity": severity,
                "resource": str(resource_id),
                "nodes": list(map(str, node_ids)),
                "description": description,
            }
        )
        actor = str(caller.user_id)
        replay = idempotency_enter(
            conn,
            actor_key=actor,
            operation="alert.manual",
            key=key,
            request_hash=digest,
            ttl_seconds=ttl,
        )
        if replay:
            event_id = UUID(replay["response"]["id"])
            if replay["response"]["scope_id"] != str(scope):
                raise AppError(409, "IDEMPOTENCY_CONFLICT")
        else:
            event_id = uuid4()
            conn.execute(
                text("""
                INSERT INTO alert_events(id,scope_id,source_type,title,description,
                    source_key,identity_key,resource_id,created_severity,current_severity,
                    lifecycle_status,mapping_state,anchor_node_id)
                VALUES(:id,:scope,'MANUAL',:title,:description,'manual',:identity,
                    :resource,:severity,:severity,'FIRING','BOUND',:anchor)
            """),
                {
                    "id": event_id,
                    "scope": scope,
                    "title": title,
                    "description": description,
                    "identity": str(event_id),
                    "resource": resource_id,
                    "severity": severity,
                    "anchor": node_ids[0] if node_ids else None,
                },
            )
            if node_ids:
                conn.execute(
                    text("""INSERT INTO alert_event_nodes(scope_id,event_id,node_id)
                    VALUES (:scope,:event,:node)"""),
                    [{"scope": scope, "event": event_id, "node": node} for node in node_ids],
                )
            _record(conn, caller, event_id, request_id)
            idempotency_finish(
                conn,
                actor_key=actor,
                operation="alert.manual",
                key=key,
                status_code=201,
                response={"id": str(event_id), "scope_id": str(scope)},
            )
    return get_event(engine, caller, event_id, request_id)


def recover(
    engine: Engine, caller: Principal, event_id: UUID, request_id: UUID, version: int
) -> dict[str, Any]:
    with _transaction(engine, caller, request_id, "alert.recover") as conn:
        event = repo.lock_event(conn, event_id)
        if not event or not allows(caller, "alert.read", event["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        if not allows(caller, "alert.recover", event["scope_id"]):
            raise AppError(403, "FORBIDDEN")
        _check_version(event, version)
        if event["source_type"] != "MANUAL" or event["lifecycle_status"] not in (
            "FIRING",
            "PROCESSING",
        ):
            raise AppError(409, "INVALID_STATE")
        conn.execute(
            text("""UPDATE alert_events SET lifecycle_status='RECOVERED',
            resolved_at=clock_timestamp(),updated_at=clock_timestamp(),version=version+1
            WHERE id=:id"""),
            {"id": event_id},
        )
        cancel_pending_escalation_intents(conn, event_id=event_id)
        _record(
            conn,
            caller,
            event_id,
            request_id,
            {"version": version, "lifecycle_status": event["lifecycle_status"]},
        )
    return get_event(engine, caller, event_id, request_id)
