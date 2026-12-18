"""同步真实活动告警证据至 resource_health 并重算健康状态（D04 / FR-EVT-05）。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.domains.resource.health import recompute_with_evidence


def sync_resource_health_evidence(conn: Connection, resource_id: UUID | None) -> None:
    """在当前事务内重算指定资源的 active_source_evidence 与健康状态。"""
    if resource_id is None:
        return
    health_row = (
        conn.execute(
            text(
                """
                SELECT h.resource_id, h.metrics_observed_at, h.metrics, h.reason,
                       h.refresh_error_code, r.enabled,
                       (
                           SELECT EXISTS (
                               SELECT 1
                               FROM resource_targets rt
                               WHERE rt.resource_id = r.id
                                 AND rt.enabled = true
                                 AND rt.critical = true
                           )
                       ) AS has_critical_target,
                       (
                           SELECT min(rt.scrape_interval_seconds)
                           FROM resource_targets rt
                           WHERE rt.resource_id = r.id
                             AND rt.enabled = true
                             AND rt.critical = true
                       ) AS scrape_interval_seconds,
                       now() AS db_now
                FROM resource_health h
                JOIN resources r ON r.id = h.resource_id
                WHERE h.resource_id = :resource_id
                FOR UPDATE OF h
                """
            ),
            {"resource_id": resource_id},
        )
        .mappings()
        .one_or_none()
    )
    if health_row is None:
        return

    member_rows = (
        conn.execute(
            text(
                """
                SELECT m.id AS member_id,
                       m.event_id,
                       m.source_key,
                       m.identity_key,
                       m.severity,
                       m.source_state,
                       COALESCE(e.source_type, 'AUTO') AS source_type,
                       COALESCE(e.lifecycle_status, 'FIRING') AS lifecycle_status
                FROM alert_event_members m
                LEFT JOIN alert_events e ON e.id = m.event_id
                WHERE m.resource_id = :resource_id
                  AND m.source_state = 'ACTIVE'
                UNION ALL
                SELECT NULL, id, source_key, identity_key, current_severity, 'ACTIVE',
                       source_type, lifecycle_status
                FROM alert_events
                WHERE resource_id=:resource_id AND source_type='MANUAL'
                  AND lifecycle_status IN ('FIRING','PROCESSING')
                ORDER BY 1,2
                """
            ),
            {"resource_id": resource_id},
        )
        .mappings()
        .all()
    )
    evidence: list[dict[str, Any]] = [
        {
            "member_id": str(item["member_id"]) if item["member_id"] else None,
            "event_id": str(item["event_id"]) if item["event_id"] is not None else None,
            "source_key": str(item["source_key"]),
            "identity_key": str(item["identity_key"]),
            "severity": str(item["severity"]),
            "source_state": str(item["source_state"]),
            "source_type": str(item["source_type"]),
            "lifecycle_status": str(item["lifecycle_status"]),
        }
        for item in member_rows
    ]

    db_now = health_row["db_now"]
    if not isinstance(db_now, datetime):
        raise RuntimeError("数据库没有返回时间")

    status, reason = recompute_with_evidence(
        enabled=bool(health_row["enabled"]),
        has_critical_target=bool(health_row["has_critical_target"]),
        scrape_interval_seconds=(
            int(health_row["scrape_interval_seconds"])
            if health_row["scrape_interval_seconds"] is not None
            else None
        ),
        metrics_observed_at=health_row["metrics_observed_at"],
        metrics=health_row["metrics"],
        evidence=evidence,
        reason=health_row["reason"],
        refresh_error_code=health_row["refresh_error_code"],
        now=db_now,
    )

    conn.execute(
        text(
            """
            UPDATE resource_health
            SET projection_version = projection_version + 1,
                applied_version = projection_version + 1,
                active_source_evidence = CAST(:evidence AS jsonb),
                status = :status,
                reason = CAST(:reason AS jsonb),
                observed_at = now()
            WHERE resource_id = :resource_id
            """
        ),
        {
            "resource_id": resource_id,
            "evidence": json.dumps(evidence, ensure_ascii=False, separators=(",", ":")),
            "status": status,
            "reason": json.dumps(reason, ensure_ascii=False, separators=(",", ":")),
        },
    )
