"""把已发布规则的不可变 expr 挂到事件上。注解里的文本不能冒充历史表达式。"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

_ALERTNAME = re.compile(r"^op_[0-9a-f]{32}$")
_HASH = re.compile(r"^[0-9a-f]{64}$")


def resolve_published(
    conn: Connection,
    *,
    scope_id: UUID,
    labels: dict[str, str],
    annotations: dict[str, str],
) -> dict[str, Any] | None:
    alertname = labels.get("alertname", "")
    if _ALERTNAME.fullmatch(alertname) is None:
        return None
    number_text = annotations.get("platform_rule_version", "")
    marker = annotations.get("opspulse_release_hash", "")
    if not number_text.isdigit() or _HASH.fullmatch(marker) is None:
        return None
    row = (
        conn.execute(
            text(
                """
                SELECT v.id AS version_id, v.rule_id, v.expr, v.severity, v.for_seconds,
                       v.aggregation_label, t.release_id
                FROM rules r
                JOIN rule_versions v
                  ON v.rule_id = r.id AND v.number = :number
                JOIN rule_release_targets t
                  ON t.status = 'APPLIED' AND t.marker = :marker
                WHERE r.stable_alertname = :alertname
                  AND r.scope_id = :scope_id
                  AND EXISTS (
                      SELECT 1
                      FROM jsonb_array_elements(t.manifest -> 'rules') elem
                      WHERE elem ->> 'version_id' = CAST(v.id AS text)
                        AND elem ->> 'alertname' = r.stable_alertname
                  )
                LIMIT 1
                """
            ),
            {
                "number": int(number_text),
                "marker": marker,
                "alertname": alertname,
                "scope_id": scope_id,
            },
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def insert_snapshot(conn: Connection, event_id: UUID, found: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO alert_rule_snapshots (
                event_id, rule_id, rule_version_id, rule_release_id, expr, severity, for_seconds
            ) VALUES (
                :event_id, :rule_id, :version_id, :release_id, :expr, :severity, :for_seconds
            )
            ON CONFLICT (event_id) DO NOTHING
            """
        ),
        {
            "event_id": event_id,
            "rule_id": found["rule_id"],
            "version_id": found["version_id"],
            "release_id": found["release_id"],
            "expr": found["expr"],
            "severity": found["severity"],
            "for_seconds": int(found["for_seconds"]),
        },
    )


def attach_event_snapshot(
    conn: Connection,
    raw: dict[str, Any],
    event_id: UUID | None,
) -> dict[str, Any] | None:
    scope_id = raw.get("scope_id")
    if event_id is not None:
        found_scope = conn.execute(
            text("SELECT scope_id FROM alert_events WHERE id = :id"),
            {"id": event_id},
        ).scalar_one_or_none()
        if isinstance(found_scope, UUID):
            scope_id = found_scope
    if not isinstance(scope_id, UUID):
        return None
    found = resolve_published(
        conn,
        scope_id=scope_id,
        labels=_strings(raw.get("labels")),
        annotations=_strings(raw.get("annotations")),
    )
    if found is not None and event_id is not None:
        insert_snapshot(conn, event_id, found)
    return found


def _strings(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(item, str)}


def load_snapshot(conn: Connection, event_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
                SELECT event_id, rule_id, rule_version_id, rule_release_id, expr, severity,
                       for_seconds
                FROM alert_rule_snapshots
                WHERE event_id = :id
                """
            ),
            {"id": event_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None
