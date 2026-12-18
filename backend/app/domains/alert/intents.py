"""持久化通知意图出箱接口（供 S5 消费）。本模块只落库，绝不执行任何外部通知投递。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection


def enqueue_intent(
    conn: Connection,
    *,
    scope_id: UUID,
    event_id: UUID,
    intent_type: str,
    severity: str,
    lifecycle_status: str,
    source_still_firing: bool,
    dedupe_key: str,
    payload: dict[str, Any],
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO alert_notification_intents (
                id, scope_id, event_id, intent_type, severity,
                lifecycle_status, source_still_firing, status, dedupe_key, payload
            ) VALUES (
                :id, :scope_id, :event_id, :intent_type, :severity,
                :lifecycle_status, :source_still_firing, 'PENDING', :dedupe_key,
                CAST(:payload AS jsonb)
            )
            ON CONFLICT (dedupe_key) DO NOTHING
            """
        ),
        {
            "id": uuid4(),
            "scope_id": scope_id,
            "event_id": event_id,
            "intent_type": intent_type,
            "severity": severity,
            "lifecycle_status": lifecycle_status,
            "source_still_firing": source_still_firing,
            "dedupe_key": dedupe_key[:256],
            "payload": json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str),
        },
    )


def cancel_pending_escalation_intents(conn: Connection, *, event_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE alert_notification_intents
            SET status = 'CANCELLED'
            WHERE event_id = :event_id
              AND status = 'PENDING'
              AND intent_type IN ('EVENT_CREATED', 'EVENT_ESCALATED')
            """
        ),
        {"event_id": event_id},
    )


def list_event_intents(
    conn: Connection,
    *,
    event_id: UUID,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    total = int(
        conn.execute(
            text("SELECT count(*) FROM alert_notification_intents WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
    )
    rows = (
        conn.execute(
            text(
                """
                SELECT id, scope_id, event_id, intent_type, severity,
                       lifecycle_status, source_still_firing, status,
                       dedupe_key, payload, created_at
                FROM alert_notification_intents
                WHERE event_id = :id
                ORDER BY created_at ASC, id ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"id": event_id, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows], total
