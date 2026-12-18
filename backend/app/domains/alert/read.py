"""告警事件查询。范围过滤先于任何字段返回。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.alert import repository as repo
from app.domains.alert.intents import list_event_intents
from app.domains.alert.suggestions import build_suggestions
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.rule.snapshot import load_snapshot

_LIFECYCLE = frozenset({"FIRING", "PROCESSING", "RECOVERED", "CLOSED"})
_ACTIVE_LIFECYCLE = frozenset({"FIRING", "PROCESSING"})
_SEVERITY = frozenset({"P1", "P2", "P3", "P4"})
_SECRET_PARTS = ("token", "password", "secret", "authorization", "cookie")
_RULE_SNAPSHOT = {
    "status": "UNAVAILABLE",
    "reason": "HISTORICAL_EXPR_UNVERIFIED",
    "rule_id": None,
    "version_id": None,
    "release_id": None,
    "expr": None,
    "severity": None,
    "for_seconds": None,
    "labels": None,
}


def list_events(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    search: str | None,
    severity: str | None,
    created_severity: str | None = None,
    lifecycle: str | None,
    source_key: str | None,
    owner_id: UUID | None = None,
    assignee_id: UUID | None = None,
    resource_id: UUID | None = None,
    residual: bool | None = None,
    muted: bool | None = None,
    node_id: UUID | None = None,
    source_still_firing: bool | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    closed_from: datetime | None = None,
    closed_to: datetime | None = None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    scopes = _scopes(engine, caller, scope_id, request_id, "alert.list")
    pattern = _like(search)
    cleaned_severity = _choice(severity, _SEVERITY, "severity")
    cleaned_created_severity = _choice(created_severity, _SEVERITY, "created_severity")
    cleaned_lifecycle = _lifecycle_values(lifecycle)
    cleaned_source = _source(source_key)
    if muted is not None:
        requested = set(cleaned_lifecycle.split(",")) if cleaned_lifecycle else set()
        # 静默筛选只作用于活动事件：与非活动生命周期或残留组合属冲突谓词。
        if (requested and not requested <= _ACTIVE_LIFECYCLE) or residual is True:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "muted", "reason": "conflict"},
            )
    if created_from and created_to and created_from > created_to:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "created_from", "reason": "range"},
        )
    if closed_from and closed_to and closed_from > closed_to:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "closed_from", "reason": "range"},
        )
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        rows, total = repo.list_events(
            conn,
            scope_ids=scopes,
            resource_scopes=[s for s in scopes if allows(caller, "resource.read", s)],
            search=pattern,
            severity=cleaned_severity,
            created_severity=cleaned_created_severity,
            lifecycle=cleaned_lifecycle,
            source_key=cleaned_source,
            owner_id=owner_id,
            assignee_id=assignee_id,
            resource_id=resource_id,
            residual=residual,
            muted=muted,
            node_id=node_id,
            source_still_firing=source_still_firing,
            created_from=created_from,
            created_to=created_to,
            closed_from=closed_from,
            closed_to=closed_to,
            limit=page_size,
            offset=offset,
        )
        as_of = repo.db_now(conn)
    return _page(
        [_event_item(_visible(row, caller)) for row in rows],
        total,
        page,
        page_size,
        as_of,
        settings.business_tz,
    )


def _visible(row: dict[str, Any], caller: Principal) -> dict[str, Any]:
    if row["source_type"] == "MANUAL" and not allows(caller, "resource.read", row["scope_id"]):
        row["resource_name"] = None
        row["resource_id"] = None
    return row


def get_event(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row = repo.get_event(conn, event_id)
        if row is None or not allows(caller, "alert.read", row["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        if not allows(caller, "topology.read", row["scope_id"]):
            row["node_ids"] = []
            row["node_names"] = []
        member = repo.representative_member(conn, event_id)
        snapshot = load_snapshot(conn, event_id)
    return _detail(_visible(row, caller), member, snapshot)


def list_annotations(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    detail = get_event(engine, caller, event_id, request_id)
    return {
        "event_id": detail["id"],
        "annotations": detail["annotations"],
        "expr_status": detail["expr_status"],
        "expr": detail["expr"],
        "rule_snapshot": detail["rule_snapshot"],
    }


def get_suggestions(
    engine: Engine,
    caller: Principal,
    event_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    detail = get_event(engine, caller, event_id, request_id)
    return {
        "event_id": detail["id"],
        "disclaimer": detail["suggestion_disclaimer"],
        "items": detail["suggestions"],
    }


def list_notes(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    event_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        event = repo.get_event(conn, event_id)
        if event is None or not allows(caller, "alert.read", event["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        rows, total = repo.list_notes(
            conn, event_id=event_id, limit=page_size, offset=(page - 1) * page_size
        )
        as_of = repo.db_now(conn)
    return _page(
        [_note_item(row) for row in rows],
        total,
        page,
        page_size,
        as_of,
        settings.business_tz,
    )


def list_notification_intents(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    event_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        event = repo.get_event(conn, event_id)
        if event is None or not allows(caller, "alert.read", event["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        rows, total = list_event_intents(
            conn, event_id=event_id, limit=page_size, offset=(page - 1) * page_size
        )
        as_of = repo.db_now(conn)
    return _page(
        [_intent_item(row) for row in rows],
        total,
        page,
        page_size,
        as_of,
        settings.business_tz,
    )


def list_members(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    event_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        event = repo.get_event(conn, event_id)
        if event is None or not allows(caller, "alert.read", event["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        rows, total = repo.list_members(
            conn, event_id=event_id, limit=page_size, offset=(page - 1) * page_size
        )
        as_of = repo.db_now(conn)
    return _page(
        [_member(row) for row in rows],
        total,
        page,
        page_size,
        as_of,
        settings.business_tz,
    )


def list_timeline(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    event_id: UUID,
    *,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        event = repo.get_event(conn, event_id)
        if event is None or not allows(caller, "alert.read", event["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        rows, total = repo.list_timeline(
            conn, event_id=event_id, limit=page_size, offset=(page - 1) * page_size
        )
        as_of = repo.db_now(conn)
    return _page(
        [_timeline(row) for row in rows],
        total,
        page,
        page_size,
        as_of,
        settings.business_tz,
    )


def list_quarantine(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
) -> dict[str, Any]:
    if "raw.unbound.read" not in caller.global_permissions:
        _deny(engine, caller, request_id, "alert.quarantine")
    with engine.connect() as conn:
        rows = repo.list_quarantine(conn, limit=100)
        as_of = repo.db_now(conn)
    return {
        "items": [
            {
                "id": row["id"],
                "isolation_reason": row["isolation_reason"],
                "severity": row["severity"],
                "original_severity": row["original_severity"],
                "source_key": row["source_key"],
                "alertname": row["alertname"],
                "received_at": row["received_at"],
            }
            for row in rows
        ],
        "as_of": as_of,
    }


def _detail(
    row: dict[str, Any],
    member: dict[str, Any] | None,
    snapshot: dict[str, Any] | None,
) -> dict[str, Any]:
    labels = _public_labels(member.get("labels") if member else None)
    raw_annotations = (
        member.get("annotations") if member and isinstance(member.get("annotations"), dict) else {}
    )
    annotations = {str(key): str(value) for key, value in raw_annotations.items()}
    body = _event_item(row)
    frozen = _snapshot_payload(snapshot)
    suggestions, disclaimer = build_suggestions(body, labels, annotations)
    body.update(
        {
            "description": row["description"],
            "node_ids": row["node_ids"],
            "node_names": row["node_names"],
            "labels": labels,
            "annotations": annotations,
            "expr_status": "VERIFIED" if snapshot else "UNAVAILABLE",
            "expr": None if snapshot is None else snapshot["expr"],
            "rule_snapshot": frozen,
            "suggestions": suggestions,
            "suggestion_disclaimer": disclaimer,
        }
    )
    return body


def _snapshot_payload(snapshot: dict[str, Any] | None) -> dict[str, Any]:
    if snapshot is None:
        return dict(_RULE_SNAPSHOT)
    return {
        "status": "VERIFIED",
        "reason": "PUBLISHED_VERSION",
        "rule_id": snapshot["rule_id"],
        "version_id": snapshot["rule_version_id"],
        "release_id": snapshot["rule_release_id"],
        "expr": snapshot["expr"],
        "severity": snapshot["severity"],
        "for_seconds": int(snapshot["for_seconds"]),
        "labels": {
            "platform_rule_id": str(snapshot["rule_id"]),
            "severity": str(snapshot["severity"]),
        },
    }


def _event_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "source_type": row["source_type"],
        "title": row["title"],
        "alertname": row["alertname"],
        "resource_id": row["resource_id"],
        "resource_name": row["resource_name"],
        "severity": row["current_severity"],
        "created_severity": row["created_severity"],
        "lifecycle_status": row["lifecycle_status"],
        "notification_muted": row["notification_muted"],
        "source_still_firing": bool(row["source_still_firing"]),
        "source_residual": bool(row["source_residual"]),
        "owner_id": row["owner_id"],
        "assignee_id": row["assignee_id"],
        "created_at": row["created_at"],
        "claimed_at": row["claimed_at"],
        "resolved_at": row["resolved_at"],
        "closed_at": row["closed_at"],
        "last_firing_at": row["last_firing_at"],
        "repeat_count": int(row["repeat_count"]),
        "close_reason": row["close_reason"],
        "close_description": row["close_description"],
        "aggregation_key": row["aggregation_key"],
        "version": int(row["version"]),
        "mapping_state": row["mapping_state"],
        "severity_anomaly": bool(row["severity_anomaly"]),
        "fingerprint": row["fingerprint"],
        "identity_key": row["identity_key"],
        "source_key": row["source_key"],
    }


def _member(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "source_key": row["source_key"],
        "identity_key": row["identity_key"],
        "starts_at": row["starts_at"],
        "starts_at_exact": row["starts_at_exact"],
        "severity": row["severity"],
        "severity_anomaly": bool(row["severity_anomaly"]),
        "original_severity": row["original_severity"],
        "source_state": row["source_state"],
        "resource_id": row["resource_id"],
        "last_received_at": row["last_received_at"],
        "resolved_at": row["resolved_at"],
        "labels": _public_labels(row["labels"]),
    }


def _timeline(row: dict[str, Any]) -> dict[str, Any]:
    metadata = row["metadata"] if isinstance(row["metadata"], dict) else {}
    return {
        "id": row["id"],
        "seq": int(row["seq"]),
        "action": row["action"],
        "actor_type": row["actor_type"],
        "actor_id": row["actor_id"],
        "occurred_at": row["occurred_at"],
        "metadata": metadata,
    }


def _note_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event_id": row["event_id"],
        "timeline_seq": int(row["timeline_seq"]),
        "author_id": row["author_id"],
        "author_display": row["author_display"],
        "body": row["body"],
        "created_at": row["created_at"],
    }


def _intent_item(row: dict[str, Any]) -> dict[str, Any]:
    payload = row["payload"] if isinstance(row["payload"], dict) else {}
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "event_id": row["event_id"],
        "intent_type": row["intent_type"],
        "severity": row["severity"],
        "lifecycle_status": row["lifecycle_status"],
        "source_still_firing": bool(row["source_still_firing"]),
        "status": row["status"],
        "dedupe_key": row["dedupe_key"],
        "payload": payload,
        "created_at": row["created_at"],
    }


def _public_labels(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            continue
        lowered = key.lower()
        if any(part in lowered for part in _SECRET_PARTS):
            continue
        cleaned[key] = item
    return cleaned


def _page(
    items: list[dict[str, Any]],
    total: int,
    page: int,
    page_size: int,
    as_of: Any,
    timezone_name: str,
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": timezone_name,
    }


def _scopes(
    engine: Engine,
    caller: Principal,
    scope_id: UUID | None,
    request_id: UUID,
    action: str,
) -> list[UUID]:
    granted = [scope for permission, scope in caller.grant_pairs if permission == "alert.read"]
    if scope_id is not None:
        if scope_id not in granted:
            _deny(engine, caller, request_id, action)
        return [scope_id]
    if not granted:
        _deny(engine, caller, request_id, action)
    return granted


def _deny(engine: Engine, caller: Principal, request_id: UUID, action: str) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type="alert_event",
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")


def _choice(value: str | None, allowed: frozenset[str], field: str) -> str | None:
    if value is None or value == "":
        return None
    if value not in allowed:
        raise AppError(422, "VALIDATION_ERROR", details={"field": field, "reason": "invalid"})
    return value


def _lifecycle_values(value: str | None) -> str | None:
    """接受逗号分隔的多值生命周期（如 FIRING,PROCESSING），去重并校验。"""
    if value is None or value == "":
        return None
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if not parts or any(part not in _LIFECYCLE for part in parts):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "lifecycle", "reason": "invalid"})
    return ",".join(dict.fromkeys(parts))


def _source(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned == "":
        return None
    if len(cleaned) > 320:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "source", "reason": "length"})
    return cleaned


def _like(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned == "":
        return None
    if len(cleaned) > 128:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "search", "reason": "length"})
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
