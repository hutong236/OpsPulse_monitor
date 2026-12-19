"""管理端运维可观测读模型（S7-06 / FR-ADMIN-04）。只读聚合，无外部调用。

- health.read（GLOBAL）：/admin/health 聚合与 /admin/logs 运行日志流。
- job.replay（GLOBAL）：/admin/dead-letters 列表与重放入口（重放复用既有
  alertmanager_service.replay_raw 的 raw 沿用语义，本模块仅补 reason 审计）。
- LogEntry 为「接入与发送运行日志」投影（integration_checks 失败 +
  notification_jobs FAILED/UNKNOWN），非通用文本日志采集（口径声明）。
"""

from __future__ import annotations

import base64
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal
from app.domains.identity.repository import insert_audit

_HEALTH_SQL = text(
    """
    SELECT now() AS as_of,
        (SELECT max(CAST(extract(epoch FROM (now() - available_at)) AS int))
         FROM notification_jobs
         WHERE status IN ('PENDING','RETRY_WAIT')) AS oldest_pending_age,
        (SELECT count(*) FROM raw_alerts WHERE bucket = 'DEAD_LETTER') AS dead_letters,
        (SELECT count(*) FROM prom_clusters) AS prom_total,
        (SELECT count(*) FROM am_clusters) AS am_total,
        (SELECT count(*) FROM prom_clusters WHERE status <> 'READY')
            + (SELECT count(*) FROM am_clusters WHERE status <> 'READY') AS integrations_not_ready,
        (SELECT count(*) FROM notification_jobs WHERE status = 'FAILED') AS failed_jobs,
        (SELECT count(*) FROM notification_jobs WHERE status = 'UNKNOWN') AS unknown_jobs,
        (SELECT count(*) FROM rule_release_targets WHERE status <> 'APPLIED') AS drift_targets,
        (SELECT max(finished_at) FROM notification_results) AS worker_heartbeat
    """
)

_DEAD_LETTERS_SQL = text(
    """
    SELECT id, received_at, scope_id, source_key, severity, attempts,
           error_code, processed_at
    FROM raw_alerts
    WHERE bucket = 'DEAD_LETTER'
      AND (CAST(:scope AS uuid) IS NULL OR scope_id = CAST(:scope AS uuid))
      AND (CAST(:cursor_at AS timestamptz) IS NULL
           OR received_at < CAST(:cursor_at AS timestamptz)
           OR (received_at = CAST(:cursor_at AS timestamptz)
               AND id < CAST(:cursor_id AS uuid)))
    ORDER BY received_at DESC, id DESC
    LIMIT CAST(:limit AS int)
    """
)

_LOGS_SQL = text(
    """
    SELECT * FROM (
        SELECT 'integration' AS component, 'error' AS level,
               CAST(NULL AS uuid) AS request_id,
               COALESCE(error_code, step) AS message, checked_at AS occurred_at,
               CAST(id AS text) AS id_key
        FROM integration_checks
        WHERE result = 'FAIL'
          AND (CAST(:component AS text) IS NULL
               OR 'integration' = CAST(:component AS text))
          AND (CAST(:level AS text) IS NULL OR 'error' = CAST(:level AS text))
          AND CAST(:request_id AS uuid) IS NULL
          AND (CAST(:start AS timestamptz) IS NULL OR checked_at >= CAST(:start AS timestamptz))
          AND (CAST(:end AS timestamptz) IS NULL OR checked_at < CAST(:end AS timestamptz))
          AND (CAST(:cursor_at AS timestamptz) IS NULL
               OR checked_at < CAST(:cursor_at AS timestamptz)
               OR (checked_at = CAST(:cursor_at AS timestamptz)
                   AND CAST(id AS text) < CAST(:cursor_key AS text)))
        UNION ALL
        SELECT 'notification' AS component,
               CASE WHEN status = 'FAILED' THEN 'error' ELSE 'warn' END AS level,
               CAST(NULL AS uuid) AS request_id,
               COALESCE(last_error, status) AS message, available_at AS occurred_at,
               CAST(id AS text) AS id_key
        FROM notification_jobs
        WHERE status IN ('FAILED','UNKNOWN')
          AND (CAST(:component AS text) IS NULL
               OR 'notification' = CAST(:component AS text))
          AND (CAST(:level AS text) IS NULL
               OR 'error' = CAST(:level AS text)
               OR (CAST(:level AS text) = 'warn' AND status = 'UNKNOWN'))
          AND CAST(:request_id AS uuid) IS NULL
          AND (CAST(:start AS timestamptz) IS NULL OR available_at >= CAST(:start AS timestamptz))
          AND (CAST(:end AS timestamptz) IS NULL OR available_at < CAST(:end AS timestamptz))
          AND (CAST(:cursor_at AS timestamptz) IS NULL
               OR available_at < CAST(:cursor_at AS timestamptz)
               OR (available_at = CAST(:cursor_at AS timestamptz)
                   AND CAST(id AS text) < CAST(:cursor_key AS text)))
    ) entries
    ORDER BY occurred_at DESC, id_key
    LIMIT CAST(:limit AS int)
    """
)


def ops_health(engine: Engine, caller: Principal, *, request_id: UUID) -> dict[str, Any]:
    _require(caller, "health.read", request_id)
    with engine.connect() as conn:
        row = conn.execute(_HEALTH_SQL).mappings().one()
    oldest = row["oldest_pending_age"]
    return {
        "as_of": row["as_of"],
        "queue_lag_seconds": oldest,
        "dead_letters": int(row["dead_letters"]),
        "integrations": {
            "prom_total": int(row["prom_total"]),
            "am_total": int(row["am_total"]),
            "not_ready": int(row["integrations_not_ready"]),
        },
        "notification_failures": {
            "failed": int(row["failed_jobs"]),
            "unknown": int(row["unknown_jobs"]),
        },
        "drift": {"targets_not_applied": int(row["drift_targets"])},
        "worker_heartbeat": row["worker_heartbeat"],
    }


def ops_dead_letters(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID | None,
    cursor: str | None,
    limit: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require(caller, "job.replay", request_id)
    cursor_at, cursor_id = _decode_cursor(cursor)
    with engine.connect() as conn:
        rows = (
            conn.execute(
                _DEAD_LETTERS_SQL,
                {
                    "scope": str(scope_id) if scope_id else None,
                    "cursor_at": cursor_at,
                    "cursor_id": cursor_id,
                    "limit": limit + 1,
                },
            )
            .mappings()
            .all()
        )
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    materialized = [dict(row) for row in rows]
    next_cursor = None
    if len(materialized) > limit:
        materialized = materialized[:limit]
        last = materialized[-1]
        next_cursor = _encode_cursor(last["received_at"], last["id"])
    items = [
        {
            "id": row["id"],
            "received_at": row["received_at"],
            "scope_id": row["scope_id"],
            "source_key": row["source_key"],
            "severity": row["severity"],
            "bucket": "DEAD_LETTER",
            "attempts": int(row["attempts"]),
            "error_code": row["error_code"],
            "processed_at": row["processed_at"],
        }
        for row in materialized
    ]
    return {"items": items, "cursor": next_cursor, "as_of": as_of}


def ops_replay_dead_letter(
    engine: Engine,
    replay_fn,
    caller: Principal,
    *,
    raw_id: UUID,
    reason: str,
    request_id: UUID,
) -> dict[str, Any]:
    if not reason.strip():
        raise AppError(422, "VALIDATION_ERROR", details={"field": "reason", "reason": "invalid"})
    result = replay_fn(engine, caller, raw_id=raw_id, request_id=request_id)
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="dead_letter.replay",
            object_type="raw_alert",
            object_id=raw_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"reason": reason.strip()},
        )
    return result


def ops_logs(
    engine: Engine,
    caller: Principal,
    *,
    component: str | None,
    level: str | None,
    request_id: UUID | None,
    request_id_filter: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    cursor: str | None,
    limit: int,
) -> dict[str, Any]:
    _require(caller, "health.read", request_id)
    if level is not None and level not in ("error", "warn"):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "level", "reason": "invalid"})
    cursor_at, cursor_key = _decode_cursor(cursor)
    with engine.connect() as conn:
        rows = (
            conn.execute(
                _LOGS_SQL,
                {
                    "component": component,
                    "level": level,
                    "request_id": request_id_filter,
                    "start": start,
                    "end": end,
                    "cursor_at": cursor_at,
                    "cursor_key": cursor_key,
                    "limit": limit + 1,
                },
            )
            .mappings()
            .all()
        )
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    materialized = [dict(row) for row in rows]
    next_cursor = None
    if len(materialized) > limit:
        materialized = materialized[:limit]
        last = materialized[-1]
        next_cursor = _encode_cursor(last["occurred_at"], last["id_key"])
    items = [
        {
            "component": row["component"],
            "level": row["level"],
            "request_id": row["request_id"],
            "message": row["message"],
            "occurred_at": row["occurred_at"],
        }
        for row in materialized
    ]
    return {"items": items, "cursor": next_cursor, "as_of": as_of}


def _require(caller: Principal, permission: str, request_id: UUID) -> None:
    if permission not in caller.global_permissions:
        raise AppError(403, "FORBIDDEN")


def _encode_cursor(occurred_at: Any, row_id: UUID) -> str:
    payload = f"{occurred_at.isoformat()}|{row_id}"
    return base64.urlsafe_b64encode(payload.encode()).decode()


def _decode_cursor(cursor: str | None) -> tuple[Any | None, str | None]:
    if cursor is None or cursor == "":
        return None, None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        at_text, key_text = raw.rsplit("|", 1)
        return at_text, key_text
    except (ValueError, UnicodeDecodeError) as exc:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "cursor", "reason": "invalid"}
        ) from exc
