"""告警处置服务：并发认领、指派、交接、备注与带原因关闭（FR-ALERT-03..06, D06）。"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.alert import repository as repo
from app.domains.alert.intents import cancel_pending_escalation_intents, enqueue_intent
from app.domains.alert.read import get_event
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.resource.evidence import sync_resource_health_evidence

CLOSE_REASONS = frozenset(
    {"RESOLVED_CONFIRMED", "FALSE_POSITIVE", "DUPLICATE", "KNOWN_ISSUE", "OTHER"}
)
_ACTIVE_LIFECYCLE = frozenset({"FIRING", "PROCESSING"})


def claim_event(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    *,
    expected_version: int,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        event = _authorize_write(
            engine, conn, caller, event_id, "alert.claim", "alert.claim", request_id
        )
        _check_version(event, expected_version)
        if event["lifecycle_status"] != "FIRING" or event["owner_id"] is not None:
            raise AppError(
                409,
                "ALREADY_CLAIMED" if event["owner_id"] is not None else "INVALID_STATE",
                details={
                    "lifecycle_status": event["lifecycle_status"],
                    "current_version": int(event["version"]),
                },
            )
        updated = repo.claim_event_atomic(
            conn,
            event_id=event_id,
            expected_version=expected_version,
            owner_id=caller.user_id,
        )
        if updated is None:
            raise AppError(409, "ALREADY_CLAIMED")
        _append_user_timeline(
            conn,
            event_id=event_id,
            scope_id=event["scope_id"],
            action="CLAIMED",
            actor_id=caller.user_id,
            metadata={"owner_id": str(caller.user_id)},
        )
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alert.claim",
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="SUCCESS",
            before={
                "lifecycle_status": event["lifecycle_status"],
                "owner_id": None,
                "version": int(event["version"]),
            },
            after={
                "lifecycle_status": "PROCESSING",
                "owner_id": str(caller.user_id),
                "version": int(updated["version"]),
            },
        )
        enqueue_intent(
            conn,
            scope_id=event["scope_id"],
            event_id=event_id,
            intent_type="EVENT_CLAIMED",
            severity=str(updated["current_severity"]),
            lifecycle_status="PROCESSING",
            source_still_firing=bool(updated["source_still_firing"]),
            dedupe_key=f"claim:{event_id}:v{updated['version']}",
            payload={
                "event_id": str(event_id),
                "owner_id": str(caller.user_id),
                "version": int(updated["version"]),
            },
        )
    return get_event(engine, caller, event_id, request_id)


def assign_event(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    *,
    expected_version: int,
    assignee_id: UUID,
    reason: str | None,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned_reason = _optional_text(reason, "reason", 500)
    with engine.begin() as conn:
        event = _authorize_write(
            engine, conn, caller, event_id, "alert.assign", "alert.assign", request_id
        )
        _check_version(event, expected_version)
        if event["lifecycle_status"] not in _ACTIVE_LIFECYCLE:
            raise AppError(
                409,
                "INVALID_STATE",
                details={"lifecycle_status": event["lifecycle_status"]},
            )
        if not repo.user_has_scope_permission(
            conn,
            user_id=assignee_id,
            scope_id=event["scope_id"],
            permission="alert.read",
        ):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "assignee_id", "reason": "not_authorized_in_scope"},
            )
        updated = repo.assign_event_atomic(
            conn,
            event_id=event_id,
            expected_version=expected_version,
            assignee_id=assignee_id,
        )
        if updated is None:
            raise AppError(409, "VERSION_CONFLICT")
        meta: dict[str, Any] = {
            "from_assignee_id": str(event["assignee_id"]) if event["assignee_id"] else None,
            "to_assignee_id": str(assignee_id),
        }
        if cleaned_reason is not None:
            meta["reason"] = cleaned_reason
        _append_user_timeline(
            conn,
            event_id=event_id,
            scope_id=event["scope_id"],
            action="ASSIGNED",
            actor_id=caller.user_id,
            metadata=meta,
        )
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alert.assign",
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="SUCCESS",
            before={
                "assignee_id": str(event["assignee_id"]) if event["assignee_id"] else None,
                "version": int(event["version"]),
            },
            after={
                "assignee_id": str(assignee_id),
                "version": int(updated["version"]),
            },
        )
        enqueue_intent(
            conn,
            scope_id=event["scope_id"],
            event_id=event_id,
            intent_type="EVENT_ASSIGNED",
            severity=str(updated["current_severity"]),
            lifecycle_status=str(updated["lifecycle_status"]),
            source_still_firing=bool(updated["source_still_firing"]),
            dedupe_key=f"assign:{event_id}:v{updated['version']}",
            payload={
                "event_id": str(event_id),
                "assignee_id": str(assignee_id),
                "actor_id": str(caller.user_id),
                "version": int(updated["version"]),
            },
        )
    return get_event(engine, caller, event_id, request_id)


def handover_event(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    *,
    expected_version: int,
    owner_id: UUID,
    reason: str,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned_reason = _required_text(reason, "reason", 500)
    with engine.begin() as conn:
        event = _authorize_write(
            engine, conn, caller, event_id, "alert.handover", "alert.handover", request_id
        )
        _check_version(event, expected_version)
        if event["lifecycle_status"] != "PROCESSING" or event["owner_id"] is None:
            raise AppError(
                409,
                "INVALID_STATE",
                details={"lifecycle_status": event["lifecycle_status"]},
            )
        if not repo.user_has_scope_permission(
            conn,
            user_id=owner_id,
            scope_id=event["scope_id"],
            permission="alert.claim",
        ):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "owner_id", "reason": "not_authorized_in_scope"},
            )
        updated = repo.handover_event_atomic(
            conn,
            event_id=event_id,
            expected_version=expected_version,
            owner_id=owner_id,
        )
        if updated is None:
            raise AppError(409, "VERSION_CONFLICT")
        _append_user_timeline(
            conn,
            event_id=event_id,
            scope_id=event["scope_id"],
            action="HANDOVER",
            actor_id=caller.user_id,
            metadata={
                "from_owner_id": str(event["owner_id"]),
                "to_owner_id": str(owner_id),
                "reason": cleaned_reason,
            },
        )
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alert.handover",
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="SUCCESS",
            before={
                "owner_id": str(event["owner_id"]),
                "version": int(event["version"]),
            },
            after={
                "owner_id": str(owner_id),
                "version": int(updated["version"]),
            },
        )
        enqueue_intent(
            conn,
            scope_id=event["scope_id"],
            event_id=event_id,
            intent_type="EVENT_HANDOVER",
            severity=str(updated["current_severity"]),
            lifecycle_status="PROCESSING",
            source_still_firing=bool(updated["source_still_firing"]),
            dedupe_key=f"handover:{event_id}:v{updated['version']}",
            payload={
                "event_id": str(event_id),
                "from_owner_id": str(event["owner_id"]),
                "to_owner_id": str(owner_id),
                "reason": cleaned_reason,
                "version": int(updated["version"]),
            },
        )
    return get_event(engine, caller, event_id, request_id)


def add_note(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    *,
    expected_version: int,
    body: str,
    request_id: UUID,
) -> dict[str, Any]:
    cleaned_body = _required_text(body, "body", 2000)
    with engine.begin() as conn:
        event = _authorize_write(
            engine, conn, caller, event_id, "alert.note", "alert.note", request_id
        )
        _check_version(event, expected_version)
        new_version = repo.bump_event_version_atomic(
            conn,
            event_id=event_id,
            expected_version=expected_version,
        )
        if new_version is None:
            raise AppError(409, "VERSION_CONFLICT")
        note_id = uuid4()
        seq = _append_user_timeline(
            conn,
            event_id=event_id,
            scope_id=event["scope_id"],
            action="NOTE",
            actor_id=caller.user_id,
            metadata={"note_id": str(note_id), "body": cleaned_body},
        )
        note_row = repo.insert_note(
            conn,
            note_id=note_id,
            event_id=event_id,
            scope_id=event["scope_id"],
            timeline_seq=seq,
            author_id=caller.user_id,
            body=cleaned_body,
        )
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alert.note",
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="SUCCESS",
            before={"version": int(event["version"])},
            after={"note_id": str(note_id), "version": new_version},
        )
    return {
        "id": note_row["id"],
        "event_id": note_row["event_id"],
        "timeline_seq": int(note_row["timeline_seq"]),
        "author_id": note_row["author_id"],
        "author_display": caller.display_name,
        "body": note_row["body"],
        "created_at": note_row["created_at"],
        "event_version": new_version,
    }


def close_event(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    *,
    expected_version: int,
    reason: str,
    description: str | None,
    request_id: UUID,
) -> dict[str, Any]:
    if reason not in CLOSE_REASONS:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "reason", "reason": "invalid"},
        )
    cleaned_desc = _optional_text(description, "description", 1000)
    with engine.begin() as conn:
        event = _authorize_write(
            engine, conn, caller, event_id, "alert.close", "alert.close", request_id
        )
        _check_version(event, expected_version)
        if event["lifecycle_status"] == "CLOSED":
            raise AppError(
                409,
                "INVALID_STATE",
                details={"lifecycle_status": "CLOSED", "current_version": int(event["version"])},
            )
        has_active_source = repo.active_count(conn, event_id) > 0
        if has_active_source and cleaned_desc is None:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "description", "reason": "required_when_source_active"},
            )
        updated = repo.close_event_atomic(
            conn,
            event_id=event_id,
            expected_version=expected_version,
            reason=reason,
            description=cleaned_desc,
        )
        if updated is None:
            raise AppError(409, "VERSION_CONFLICT")
        # D06: 直接关闭绝不修改 alert_event_members.source_state，也绝不清除 source_still_firing
        if has_active_source and not bool(updated["source_still_firing"]):
            repo.touch_event(
                conn,
                event_id=event_id,
                repeat_delta=0,
                received_at=None,
                touch_firing=False,
                lifecycle=None,
                recover=False,
                current_severity=str(updated["current_severity"]),
                source_still_firing=True,
            )
        meta: dict[str, Any] = {
            "reason": reason,
            "source_still_firing": has_active_source,
        }
        if cleaned_desc is not None:
            meta["description"] = cleaned_desc
        _append_user_timeline(
            conn,
            event_id=event_id,
            scope_id=event["scope_id"],
            action="CLOSED",
            actor_id=caller.user_id,
            metadata=meta,
        )
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alert.close",
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="SUCCESS",
            before={
                "lifecycle_status": event["lifecycle_status"],
                "version": int(event["version"]),
            },
            after={
                "lifecycle_status": "CLOSED",
                "close_reason": reason,
                "source_still_firing": has_active_source,
                "version": int(updated["version"]),
            },
        )
        cancel_pending_escalation_intents(conn, event_id=event_id)
        enqueue_intent(
            conn,
            scope_id=event["scope_id"],
            event_id=event_id,
            intent_type="EVENT_CLOSED",
            severity=str(updated["current_severity"]),
            lifecycle_status="CLOSED",
            source_still_firing=has_active_source,
            dedupe_key=f"close:{event_id}:v{updated['version']}",
            payload={
                "event_id": str(event_id),
                "close_reason": reason,
                "source_still_firing": has_active_source,
                "actor_id": str(caller.user_id),
                "version": int(updated["version"]),
            },
        )
        # 同步资源健康证据（保留 CLOSED 事件上的 ACTIVE 自动源成员，不消除风险）
        sync_resource_health_evidence(conn, event["resource_id"])
    return get_event(engine, caller, event_id, request_id)


def _authorize_write(
    engine: Engine,
    conn: Connection,
    caller: Principal,
    event_id: UUID,
    permission: str,
    audit_action: str,
    request_id: UUID,
) -> dict[str, Any]:
    event = repo.lock_event(conn, event_id)
    if event is None or not allows(caller, "alert.read", event["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    if not allows(caller, permission, event["scope_id"]):
        _audit_denied(engine, caller, event["scope_id"], event_id, audit_action, request_id)
        raise AppError(403, "FORBIDDEN")
    return event


def _audit_denied(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    event_id: UUID,
    action: str,
    request_id: UUID,
) -> None:
    with engine.begin() as audit_conn:
        insert_audit(
            audit_conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type="alert_event",
            object_id=event_id,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )


def _check_version(event: dict[str, Any], expected_version: int) -> None:
    current = int(event["version"])
    if current != expected_version:
        raise AppError(
            409,
            "VERSION_CONFLICT",
            details={"current_version": current},
        )


def _append_user_timeline(
    conn: Connection,
    *,
    event_id: UUID,
    scope_id: UUID,
    action: str,
    actor_id: UUID,
    metadata: dict[str, Any],
) -> int:
    seq = repo.next_seq(conn, event_id)
    repo.insert_timeline(
        conn,
        {
            "id": uuid4(),
            "event_id": event_id,
            "scope_id": scope_id,
            "seq": seq,
            "action": action,
            "actor_type": "USER",
            "actor_id": actor_id,
            "metadata": metadata,
        },
    )
    return seq


def _required_text(value: str, field: str, max_len: int) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_len:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": field, "reason": "length"},
        )
    return cleaned


def _optional_text(value: str | None, field: str, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": field, "reason": "length"},
        )
    return cleaned
