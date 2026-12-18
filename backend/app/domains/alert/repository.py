"""事件化表的 SQL。调用方负责事务和锁顺序。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection

_RAW_COLUMNS = """
    id, batch_id, bucket, received_at, receipt_scope_id, scope_id, source_key,
    identity_key, source_status, starts_at, starts_at_exact, labels, annotations,
    original_severity, severity, resource_id, event_id, attempts, lease_token,
    fingerprint, truncation_flags
"""


def lock_raw(conn: Connection, raw_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                f"""
                SELECT {_RAW_COLUMNS}
                FROM raw_alerts
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": raw_id},
        )
    )


def source_rows(conn: Connection, batch_id: UUID) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT a.id AS am_id, a.status AS am_status, p.logical_source_id
                FROM webhook_batches b
                JOIN am_clusters a ON a.id = b.am_id
                LEFT JOIN prom_am_bindings m ON m.am_id = a.id
                LEFT JOIN prom_clusters p ON p.id = m.prom_id
                WHERE b.id = :batch_id
                """
            ),
            {"batch_id": batch_id},
        )
    )


def resources_for_id(conn: Connection, source_key: str, resource_id: UUID) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT DISTINCT r.id, r.scope_id
                FROM resources r
                JOIN resource_targets t
                  ON t.resource_id = r.id AND t.scope_id = r.scope_id
                JOIN prom_clusters p ON p.id = t.prom_id
                WHERE p.logical_source_id = :source_key
                  AND r.id = :resource_id
                  AND r.deleted_at IS NULL
                  AND t.deleted_at IS NULL
                  AND t.enabled
                """
            ),
            {"source_key": source_key, "resource_id": resource_id},
        )
    )


def resources_for_job(
    conn: Connection, source_key: str, job: str, instance: str
) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT DISTINCT r.id, r.scope_id
                FROM resource_targets t
                JOIN resources r ON r.id = t.resource_id AND r.scope_id = t.scope_id
                JOIN prom_clusters p ON p.id = t.prom_id
                WHERE p.logical_source_id = :source_key
                  AND t.job = :job
                  AND t.instance = :instance
                  AND t.deleted_at IS NULL
                  AND t.enabled
                  AND r.deleted_at IS NULL
                """
            ),
            {"source_key": source_key, "job": job, "instance": instance},
        )
    )


def selector_targets(conn: Connection, source_key: str) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT r.id, r.scope_id, t.selector
                FROM resource_targets t
                JOIN resources r ON r.id = t.resource_id AND r.scope_id = t.scope_id
                JOIN prom_clusters p ON p.id = t.prom_id
                WHERE p.logical_source_id = :source_key
                  AND t.deleted_at IS NULL
                  AND t.enabled
                  AND r.deleted_at IS NULL
                  AND t.selector <> '{}'::jsonb
                """
            ),
            {"source_key": source_key},
        )
    )


def insert_identity(
    conn: Connection,
    *,
    identity_id: UUID,
    source_key: str,
    identity_key: str,
    scope_id: UUID,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO alert_identities (
                id, source_key, identity_key, scope_id, last_seen_at
            ) VALUES (
                :id, :source_key, :identity_key, :scope_id, clock_timestamp()
            )
            ON CONFLICT (source_key, identity_key) DO NOTHING
            """
        ),
        {
            "id": identity_id,
            "source_key": source_key,
            "identity_key": identity_key,
            "scope_id": scope_id,
        },
    )


def lock_identity(conn: Connection, source_key: str, identity_key: str) -> dict[str, Any]:
    row = _one(
        conn.execute(
            text(
                """
                SELECT id, source_key, identity_key, scope_id, resource_id, mapping_state,
                       bound_severity, severity_anomaly, latest_starts_at,
                       latest_starts_at_exact, generation_status, current_member_id, version
                FROM alert_identities
                WHERE source_key = :source_key AND identity_key = :identity_key
                FOR UPDATE
                """
            ),
            {"source_key": source_key, "identity_key": identity_key},
        )
    )
    if row is None:
        raise RuntimeError("identity row missing after insert")
    return row


def delete_unused_identity(conn: Connection, identity_id: UUID) -> None:
    conn.execute(
        text(
            """
            DELETE FROM alert_identities i
            WHERE i.id = :id
              AND i.mapping_state IS NULL
              AND i.generation_status IS NULL
              AND NOT EXISTS (
                    SELECT 1 FROM alert_event_members m WHERE m.identity_id = i.id
              )
            """
        ),
        {"id": identity_id},
    )


def lock_member(conn: Connection, member_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, identity_id, event_id, scope_id, source_state, severity,
                       starts_at_exact
                FROM alert_event_members
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": member_id},
        )
    )


def lock_event(conn: Connection, event_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, scope_id, lifecycle_status, repeat_count, last_firing_at,
                       current_severity, created_severity, version, resource_id, mapping_state
                FROM alert_events
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": event_id},
        )
    )


def insert_event(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO alert_events (
                id, scope_id, source_type, title, alertname, source_key, identity_key,
                fingerprint, resource_id, created_severity, current_severity,
                lifecycle_status, notification_muted, last_firing_at, repeat_count,
                mapping_state, severity_anomaly
            ) VALUES (
                :id, :scope_id, 'AUTO', :title, :alertname, :source_key, :identity_key,
                :fingerprint, :resource_id, :created_severity, :current_severity,
                'FIRING', false, :last_firing_at, 0, :mapping_state, :severity_anomaly
            )
            """
        ),
        values,
    )


def insert_member(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["labels"] = _json(values["labels"])
    payload["annotations"] = _json(values["annotations"])
    conn.execute(
        text(
            """
            INSERT INTO alert_event_members (
                id, identity_id, source_key, identity_key, starts_at, starts_at_exact,
                event_id, scope_id, resource_id, severity, severity_anomaly,
                original_severity, source_state, last_received_at, resolved_at,
                raw_id, labels, annotations
            ) VALUES (
                :id, :identity_id, :source_key, :identity_key, :starts_at, :starts_at_exact,
                :event_id, :scope_id, :resource_id, :severity, :severity_anomaly,
                :original_severity, :source_state, :last_received_at,
                CASE WHEN :source_state = 'RESOLVED' THEN clock_timestamp() ELSE NULL END,
                :raw_id, CAST(:labels AS jsonb), CAST(:annotations AS jsonb)
            )
            """
        ),
        payload,
    )


def insert_timeline(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["metadata"] = _json(values["metadata"])
    conn.execute(
        text(
            """
            INSERT INTO alert_timelines (
                id, event_id, scope_id, seq, action, actor_type, metadata
            ) VALUES (
                :id, :event_id, :scope_id, :seq, :action, 'SYSTEM', CAST(:metadata AS jsonb)
            )
            """
        ),
        payload,
    )


def next_seq(conn: Connection, event_id: UUID) -> int:
    value = conn.execute(
        text("SELECT COALESCE(MAX(seq), 0) + 1 FROM alert_timelines WHERE event_id = :id"),
        {"id": event_id},
    ).scalar_one()
    return int(value)


def mark_member(
    conn: Connection,
    *,
    member_id: UUID,
    source_state: str,
    received_at: Any,
) -> None:
    conn.execute(
        text(
            """
            UPDATE alert_event_members
            SET source_state = :source_state,
                last_received_at = :received_at,
                resolved_at = CASE
                    WHEN :source_state = 'RESOLVED' THEN COALESCE(resolved_at, clock_timestamp())
                    WHEN :source_state = 'ACTIVE' THEN NULL
                    ELSE resolved_at
                END
            WHERE id = :id
            """
        ),
        {"id": member_id, "source_state": source_state, "received_at": received_at},
    )


def active_severities(conn: Connection, event_id: UUID) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT severity
            FROM alert_event_members
            WHERE event_id = :id AND source_state = 'ACTIVE'
            """
        ),
        {"id": event_id},
    ).scalars()
    return [str(item) for item in rows]


def active_count(conn: Connection, event_id: UUID) -> int:
    return int(
        conn.execute(
            text(
                """
                SELECT count(*)
                FROM alert_event_members
                WHERE event_id = :id AND source_state = 'ACTIVE'
                """
            ),
            {"id": event_id},
        ).scalar_one()
    )


def touch_event(
    conn: Connection,
    *,
    event_id: UUID,
    repeat_delta: int,
    received_at: Any,
    touch_firing: bool,
    lifecycle: str | None,
    recover: bool,
    current_severity: str,
) -> None:
    conn.execute(
        text(
            """
            UPDATE alert_events
            SET repeat_count = repeat_count + :repeat_delta,
                last_firing_at = CASE
                    WHEN :touch_firing AND (last_firing_at IS NULL OR last_firing_at < :received_at)
                        THEN :received_at
                    ELSE last_firing_at
                END,
                lifecycle_status = COALESCE(:lifecycle, lifecycle_status),
                resolved_at = CASE
                    WHEN :recover THEN clock_timestamp()
                    ELSE resolved_at
                END,
                current_severity = :current_severity,
                version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id
            """
        ),
        {
            "id": event_id,
            "repeat_delta": repeat_delta,
            "received_at": received_at,
            "touch_firing": touch_firing,
            "lifecycle": lifecycle,
            "recover": recover,
            "current_severity": current_severity,
        },
    )


def update_identity(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            UPDATE alert_identities
            SET mapping_state = COALESCE(mapping_state, :mapping_state),
                bound_severity = COALESCE(bound_severity, :severity),
                resource_id = CASE
                    WHEN mapping_state IS NULL THEN :resource_id
                    ELSE resource_id
                END,
                severity_anomaly = severity_anomaly OR :anomaly,
                latest_starts_at = :starts_at,
                latest_starts_at_exact = :exact,
                generation_status = :generation_status,
                current_member_id = :member_id,
                last_seen_at = clock_timestamp(),
                version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id
            """
        ),
        values,
    )


def remember_identity(conn: Connection, identity_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE alert_identities
            SET last_seen_at = clock_timestamp(),
                version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id
            """
        ),
        {"id": identity_id},
    )


def outcome_for(conn: Connection, raw_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT raw_id, result_bucket, binding_state, isolation_reason, event_id,
                       member_id, resource_id, source_key, identity_key
                FROM alert_raw_outcomes
                WHERE raw_id = :id
                """
            ),
            {"id": raw_id},
        )
    )


def insert_outcome(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO alert_raw_outcomes (
                raw_id, result_bucket, binding_state, isolation_reason, event_id,
                member_id, resource_id, source_key, identity_key
            ) VALUES (
                :raw_id, :result_bucket, :binding_state, :isolation_reason, :event_id,
                :member_id, :resource_id, :source_key, :identity_key
            )
            """
        ),
        values,
    )


def finish_raw(conn: Connection, values: dict[str, Any]) -> None:
    updated = conn.execute(
        text(
            """
            UPDATE raw_alerts
            SET bucket = :bucket,
                binding_state = :binding_state,
                isolation_reason = :isolation_reason,
                event_id = :event_id,
                resource_id = :resource_id,
                source_key = :source_key,
                identity_key = :identity_key,
                rule_version_id = CASE
                    WHEN :set_rule_link THEN CAST(:rule_version_id AS uuid)
                    ELSE rule_version_id
                END,
                rule_release_id = CASE
                    WHEN :set_rule_link THEN CAST(:rule_release_id AS uuid)
                    ELSE rule_release_id
                END,
                processed_at = clock_timestamp(),
                lease_token = NULL,
                lease_until = NULL,
                error_code = NULL
            WHERE id = :id
              AND lease_token = :lease_token
              AND bucket = 'PENDING'
            """
        ),
        values,
    )
    if updated.rowcount != 1:
        raise RuntimeError("raw lease lost before commit")


def schedule_failure(
    conn: Connection,
    *,
    raw_id: UUID,
    lease_token: UUID,
    dead: bool,
    delay_seconds: int,
) -> None:
    conn.execute(
        text(
            """
            UPDATE raw_alerts
            SET bucket = CASE WHEN :dead THEN 'DEAD_LETTER' ELSE 'PENDING' END,
                error_code = 'PROCESSING_FAILED',
                lease_token = NULL,
                lease_until = NULL,
                processed_at = CASE WHEN :dead THEN clock_timestamp() ELSE processed_at END,
                available_at = CASE
                    WHEN :dead THEN clock_timestamp()
                    ELSE clock_timestamp() + make_interval(secs => :delay_seconds)
                END
            WHERE id = :id
              AND lease_token = :lease_token
              AND bucket = 'PENDING'
            """
        ),
        {
            "id": raw_id,
            "lease_token": lease_token,
            "dead": dead,
            "delay_seconds": delay_seconds,
        },
    )


def list_events(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    search: str | None,
    severity: str | None,
    lifecycle: str | None,
    source_key: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    statement = text(
        """
        SELECT e.id, e.scope_id, e.source_type, e.title, e.alertname, e.resource_id,
               r.name AS resource_name, e.current_severity, e.created_severity,
               e.lifecycle_status, e.notification_muted, e.owner_id, e.assignee_id,
               e.created_at, e.claimed_at, e.resolved_at, e.closed_at, e.last_firing_at,
               e.repeat_count, e.version, e.mapping_state, e.severity_anomaly,
               e.fingerprint, e.identity_key, e.source_key,
               EXISTS (
                   SELECT 1 FROM alert_event_members m
                   WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
               ) AND e.lifecycle_status = 'CLOSED' AS source_residual
        FROM alert_events e
        LEFT JOIN resources r ON r.id = e.resource_id
        WHERE e.scope_id IN :scope_ids
          AND (CAST(:severity AS text) IS NULL OR e.current_severity = CAST(:severity AS text))
          AND (CAST(:lifecycle AS text) IS NULL OR e.lifecycle_status = CAST(:lifecycle AS text))
          AND (CAST(:source_key AS text) IS NULL OR e.source_key = CAST(:source_key AS text))
          AND (
                CAST(:search AS text) IS NULL
                OR e.title ILIKE CAST(:search AS text) ESCAPE :escape
                OR COALESCE(e.alertname, '') ILIKE CAST(:search AS text) ESCAPE :escape
                OR COALESCE(r.name, '') ILIKE CAST(:search AS text) ESCAPE :escape
          )
        ORDER BY e.severity_rank ASC, e.created_at DESC, e.id ASC
        LIMIT :limit OFFSET :offset
        """
    ).bindparams(bindparam("scope_ids", expanding=True))
    params = {
        "scope_ids": scope_ids,
        "severity": severity,
        "lifecycle": lifecycle,
        "source_key": source_key,
        "search": search,
        "escape": "\\",
        "limit": limit,
        "offset": offset,
    }
    rows = _all(conn.execute(statement, params))
    count_sql = text(
        """
        SELECT count(*)
        FROM alert_events e
        LEFT JOIN resources r ON r.id = e.resource_id
        WHERE e.scope_id IN :scope_ids
          AND (CAST(:severity AS text) IS NULL OR e.current_severity = CAST(:severity AS text))
          AND (CAST(:lifecycle AS text) IS NULL OR e.lifecycle_status = CAST(:lifecycle AS text))
          AND (CAST(:source_key AS text) IS NULL OR e.source_key = CAST(:source_key AS text))
          AND (
                CAST(:search AS text) IS NULL
                OR e.title ILIKE CAST(:search AS text) ESCAPE :escape
                OR COALESCE(e.alertname, '') ILIKE CAST(:search AS text) ESCAPE :escape
                OR COALESCE(r.name, '') ILIKE CAST(:search AS text) ESCAPE :escape
          )
        """
    ).bindparams(bindparam("scope_ids", expanding=True))
    total = int(conn.execute(count_sql, params).scalar_one())
    return rows, total


def get_event(conn: Connection, event_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT e.id, e.scope_id, e.source_type, e.title, e.alertname, e.resource_id,
                       r.name AS resource_name, e.current_severity, e.created_severity,
                       e.lifecycle_status, e.notification_muted, e.owner_id, e.assignee_id,
                       e.created_at, e.claimed_at, e.resolved_at, e.closed_at,
                       e.last_firing_at, e.repeat_count, e.version, e.mapping_state,
                       e.severity_anomaly, e.fingerprint, e.identity_key, e.source_key,
                       e.description,
                       EXISTS (
                           SELECT 1 FROM alert_event_members m
                           WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
                       ) AND e.lifecycle_status = 'CLOSED' AS source_residual
                FROM alert_events e
                LEFT JOIN resources r ON r.id = e.resource_id
                WHERE e.id = :id
                """
            ),
            {"id": event_id},
        )
    )


def representative_member(conn: Connection, event_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, labels, annotations, severity, severity_anomaly, original_severity,
                       source_state, identity_key, source_key
                FROM alert_event_members
                WHERE event_id = :id
                ORDER BY CASE WHEN source_state = 'ACTIVE' THEN 0 ELSE 1 END,
                         starts_at DESC, id
                LIMIT 1
                """
            ),
            {"id": event_id},
        )
    )


def list_members(
    conn: Connection, *, event_id: UUID, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    rows = _all(
        conn.execute(
            text(
                """
                SELECT id, source_key, identity_key, starts_at, starts_at_exact, severity,
                       severity_anomaly, original_severity, source_state, resource_id,
                       last_received_at, resolved_at, labels
                FROM alert_event_members
                WHERE event_id = :id
                ORDER BY starts_at DESC, id
                LIMIT :limit OFFSET :offset
                """
            ),
            {"id": event_id, "limit": limit, "offset": offset},
        )
    )
    total = int(
        conn.execute(
            text("SELECT count(*) FROM alert_event_members WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
    )
    return rows, total


def list_timeline(
    conn: Connection, *, event_id: UUID, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    rows = _all(
        conn.execute(
            text(
                """
                SELECT id, seq, action, actor_type, actor_id, occurred_at, metadata
                FROM alert_timelines
                WHERE event_id = :id
                ORDER BY seq ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"id": event_id, "limit": limit, "offset": offset},
        )
    )
    total = int(
        conn.execute(
            text("SELECT count(*) FROM alert_timelines WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
    )
    return rows, total


def list_quarantine(conn: Connection, *, limit: int) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT id, isolation_reason, severity, original_severity, source_key,
                       received_at, labels->>'alertname' AS alertname
                FROM raw_alerts
                WHERE bucket = 'QUARANTINE'
                ORDER BY received_at DESC, id
                LIMIT :limit
                """
            ),
            {"limit": limit},
        )
    )


def db_now(conn: Connection) -> Any:
    return conn.execute(text("SELECT clock_timestamp()")).scalar_one()


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _one(result: Any) -> dict[str, Any] | None:
    row = result.mappings().first()
    if row is None:
        return None
    return dict(row)


def _all(result: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in result.mappings().all()]
