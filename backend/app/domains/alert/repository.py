"""事件化表的 SQL。调用方负责事务和锁顺序。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection

from app.domains.notification.windows import muted_match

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
                SELECT id, scope_id, source_type, title, alertname, lifecycle_status,
                       repeat_count, last_firing_at, current_severity, created_severity,
                       version, resource_id, mapping_state, owner_id, assignee_id,
                       claimed_at, resolved_at, closed_at, close_reason, close_description,
                       source_still_firing, aggregation_key
                FROM alert_events
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": event_id},
        )
    )


def insert_event(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload.setdefault("aggregation_key", None)
    payload.setdefault("source_still_firing", True)
    conn.execute(
        text(
            """
            INSERT INTO alert_events (
                id, scope_id, source_type, title, alertname, source_key, identity_key,
                fingerprint, resource_id, created_severity, current_severity,
                lifecycle_status, notification_muted, last_firing_at, repeat_count,
                mapping_state, severity_anomaly, aggregation_key, source_still_firing
            ) VALUES (
                :id, :scope_id, 'AUTO', :title, :alertname, :source_key, :identity_key,
                :fingerprint, :resource_id, :created_severity, :current_severity,
                'FIRING', false, :last_firing_at, 0, :mapping_state, :severity_anomaly,
                :aggregation_key, :source_still_firing
            )
            """
        ),
        payload,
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
    payload.setdefault("actor_type", "SYSTEM")
    payload.setdefault("actor_id", None)
    conn.execute(
        text(
            """
            INSERT INTO alert_timelines (
                id, event_id, scope_id, seq, action, actor_type, actor_id, metadata
            ) VALUES (
                :id, :event_id, :scope_id, :seq, :action, :actor_type, :actor_id,
                CAST(:metadata AS jsonb)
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
    source_still_firing: bool | None = None,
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
                source_still_firing = COALESCE(:source_still_firing, source_still_firing),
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
            "source_still_firing": source_still_firing,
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
    resource_scopes: list[UUID],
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
    created_from: Any = None,
    created_to: Any = None,
    closed_from: Any = None,
    closed_to: Any = None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where_clause = (
        """
        WHERE e.scope_id IN :scope_ids
          AND (CAST(:severity AS text) IS NULL OR e.current_severity = CAST(:severity AS text))
          AND (
                CAST(:created_severity AS text) IS NULL
                OR e.created_severity = CAST(:created_severity AS text)
          )
          AND (
                CAST(:lifecycle AS text) IS NULL
                OR e.lifecycle_status = ANY(
                    string_to_array(CAST(:lifecycle AS text), ',')
                )
          )
          AND (CAST(:source_key AS text) IS NULL OR e.source_key = CAST(:source_key AS text))
          AND (CAST(:owner_id AS uuid) IS NULL OR e.owner_id = CAST(:owner_id AS uuid))
          AND (CAST(:assignee_id AS uuid) IS NULL OR e.assignee_id = CAST(:assignee_id AS uuid))
          AND (CAST(:resource_id AS uuid) IS NULL OR
              (e.scope_id=ANY(:resource_scopes) AND e.resource_id = CAST(:resource_id AS uuid)))
          AND (
                CAST(:source_still_firing AS boolean) IS NULL
                OR (e.source_type='AUTO' AND (
                    EXISTS (
                        SELECT 1 FROM alert_event_members m
                        WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
                    )
                ) = CAST(:source_still_firing AS boolean))
          )
          AND (
                CAST(:residual AS boolean) IS NULL
                OR (
                    e.lifecycle_status = 'CLOSED'
                    AND EXISTS (
                        SELECT 1 FROM alert_event_members m
                        WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
                    )
                ) = CAST(:residual AS boolean)
          )
          AND (
                CAST(:node_id AS uuid) IS NULL
                OR EXISTS (
                    SELECT 1 FROM alert_event_nodes en
                    WHERE en.scope_id = e.scope_id AND en.event_id = e.id
                      AND en.node_id = CAST(:node_id AS uuid)
                )
          )
          AND (
                CAST(:muted AS boolean) IS NULL
                OR (
                    e.lifecycle_status IN ('FIRING','PROCESSING')
                    AND """
        + muted_match()
        + """
                ) = CAST(:muted AS boolean)
          )
          AND (
                CAST(:created_from AS timestamptz) IS NULL
                OR e.created_at >= CAST(:created_from AS timestamptz)
          )
          AND (
                CAST(:created_to AS timestamptz) IS NULL
                OR e.created_at <= CAST(:created_to AS timestamptz)
          )
          AND (
                CAST(:closed_from AS timestamptz) IS NULL
                OR e.closed_at >= CAST(:closed_from AS timestamptz)
          )
          AND (
                CAST(:closed_to AS timestamptz) IS NULL
                OR e.closed_at <= CAST(:closed_to AS timestamptz)
          )
          AND (
                CAST(:search AS text) IS NULL
                OR e.title ILIKE CAST(:search AS text) ESCAPE :escape
                OR COALESCE(e.alertname, '') ILIKE CAST(:search AS text) ESCAPE :escape
                OR (e.scope_id=ANY(:resource_scopes) AND
                    COALESCE(r.name, '') ILIKE CAST(:search AS text) ESCAPE :escape)
          )
    """
    )
    statement = text(
        f"""
        SELECT e.id, e.scope_id, e.source_type, e.title, e.alertname, e.resource_id,
               r.name AS resource_name, e.current_severity, e.created_severity,
               e.lifecycle_status, e.notification_muted, e.owner_id, e.assignee_id,
               e.created_at, e.claimed_at, e.resolved_at, e.closed_at, e.last_firing_at,
               e.repeat_count, e.version, e.mapping_state, e.severity_anomaly,
               e.fingerprint, e.identity_key, e.source_key,
               e.close_reason, e.close_description, e.aggregation_key,
               EXISTS (
                   SELECT 1 FROM alert_event_members m
                   WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
               ) AS source_still_firing,
               EXISTS (
                   SELECT 1 FROM alert_event_members m
                   WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
               ) AND e.lifecycle_status = 'CLOSED' AS source_residual
        FROM alert_events e
        LEFT JOIN resources r ON r.id = e.resource_id
        {where_clause}
        ORDER BY e.severity_rank ASC, e.created_at DESC, e.id ASC
        LIMIT :limit OFFSET :offset
        """
    ).bindparams(bindparam("scope_ids", expanding=True))
    params = {
        "scope_ids": scope_ids,
        "resource_scopes": resource_scopes,
        "severity": severity,
        "created_severity": created_severity,
        "lifecycle": lifecycle,
        "source_key": source_key,
        "owner_id": owner_id,
        "assignee_id": assignee_id,
        "resource_id": resource_id,
        "residual": residual,
        "muted": muted,
        "node_id": node_id,
        "source_still_firing": source_still_firing,
        "created_from": created_from,
        "created_to": created_to,
        "closed_from": closed_from,
        "closed_to": closed_to,
        "search": search,
        "escape": "\\",
        "limit": limit,
        "offset": offset,
    }
    rows = _all(conn.execute(statement, params))
    count_sql = text(
        f"""
        SELECT count(*)
        FROM alert_events e
        LEFT JOIN resources r ON r.id = e.resource_id
        {where_clause}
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
                       ARRAY(SELECT n.node_id FROM alert_event_nodes n
                             WHERE n.scope_id=e.scope_id AND n.event_id=e.id
                             ORDER BY n.node_id) AS node_ids,
                       ARRAY(SELECT t.name FROM alert_event_nodes n
                             JOIN topology_nodes t ON t.id=n.node_id AND t.scope_id=n.scope_id
                             WHERE n.scope_id=e.scope_id AND n.event_id=e.id
                             ORDER BY n.node_id) AS node_names,
                       e.close_reason, e.close_description, e.aggregation_key,
                       EXISTS (
                           SELECT 1 FROM alert_event_members m
                           WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
                       ) AS source_still_firing,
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


def lock_aggregation_group(conn: Connection, *, group_key: str, scope_id: UUID) -> None:
    conn.execute(
        text(
            """
            INSERT INTO aggregation_locks (group_key, scope_id, last_used_at)
            VALUES (:group_key, :scope_id, now())
            ON CONFLICT (group_key) DO UPDATE SET last_used_at = now()
            """
        ),
        {"group_key": group_key, "scope_id": scope_id},
    )
    conn.execute(
        text("SELECT group_key FROM aggregation_locks WHERE group_key = :group_key FOR UPDATE"),
        {"group_key": group_key},
    )


def find_aggregatable_event(
    conn: Connection,
    *,
    scope_id: UUID,
    aggregation_key: str,
) -> dict[str, Any] | None:
    """在锁保护下查找同域固定 5 分钟窗口内最早活动事件。

    用 clock_timestamp() 而非 now()：now() 是事务开始时间，先开始事务的等待者在拿到
    聚合锁后会因 now() < created_at 漏掉后开始但先提交的事件，导致重复建事件。
    已提交事件的 created_at 不会晚于当前 clock_timestamp()，因此不再比较下界。
    """
    return _one(
        conn.execute(
            text(
                """
                SELECT id, scope_id, lifecycle_status, repeat_count, last_firing_at,
                       current_severity, created_severity, version, resource_id, mapping_state,
                       owner_id, assignee_id, claimed_at, source_still_firing, aggregation_key
                FROM alert_events
                WHERE scope_id = :scope_id
                  AND aggregation_key = :aggregation_key
                  AND lifecycle_status IN ('FIRING', 'PROCESSING')
                  AND clock_timestamp() < created_at + interval '5 minutes'
                ORDER BY created_at ASC, id ASC
                LIMIT 1
                FOR UPDATE
                """
            ),
            {"scope_id": scope_id, "aggregation_key": aggregation_key},
        )
    )


def claim_event_atomic(
    conn: Connection,
    *,
    event_id: UUID,
    expected_version: int,
    owner_id: UUID,
) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                UPDATE alert_events
                SET lifecycle_status = 'PROCESSING',
                    owner_id = :owner_id,
                    claimed_at = clock_timestamp(),
                    version = version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id
                  AND version = :expected_version
                  AND lifecycle_status = 'FIRING'
                  AND owner_id IS NULL
                RETURNING id, scope_id, lifecycle_status, owner_id, claimed_at,
                          version, current_severity, source_still_firing
                """
            ),
            {"id": event_id, "expected_version": expected_version, "owner_id": owner_id},
        )
    )


def assign_event_atomic(
    conn: Connection,
    *,
    event_id: UUID,
    expected_version: int,
    assignee_id: UUID,
) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                UPDATE alert_events
                SET assignee_id = :assignee_id,
                    version = version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id
                  AND version = :expected_version
                  AND lifecycle_status IN ('FIRING', 'PROCESSING')
                RETURNING id, scope_id, lifecycle_status, assignee_id,
                          version, current_severity, source_still_firing
                """
            ),
            {
                "id": event_id,
                "expected_version": expected_version,
                "assignee_id": assignee_id,
            },
        )
    )


def handover_event_atomic(
    conn: Connection,
    *,
    event_id: UUID,
    expected_version: int,
    owner_id: UUID,
) -> dict[str, Any] | None:
    """交接只变更 owner_id，严禁覆盖首次 claimed_at。"""
    return _one(
        conn.execute(
            text(
                """
                UPDATE alert_events
                SET owner_id = :owner_id,
                    version = version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id
                  AND version = :expected_version
                  AND lifecycle_status = 'PROCESSING'
                  AND owner_id IS NOT NULL
                RETURNING id, scope_id, lifecycle_status, owner_id, claimed_at,
                          version, current_severity, source_still_firing
                """
            ),
            {"id": event_id, "expected_version": expected_version, "owner_id": owner_id},
        )
    )


def bump_event_version_atomic(
    conn: Connection,
    *,
    event_id: UUID,
    expected_version: int,
) -> int | None:
    row = conn.execute(
        text(
            """
            UPDATE alert_events
            SET version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id AND version = :expected_version
            RETURNING version
            """
        ),
        {"id": event_id, "expected_version": expected_version},
    ).scalar_one_or_none()
    return int(row) if row is not None else None


def close_event_atomic(
    conn: Connection,
    *,
    event_id: UUID,
    expected_version: int,
    reason: str,
    description: str | None,
    source_still_firing: bool,
) -> dict[str, Any] | None:
    """直接关闭只变更事件状态与关闭原因，绝不修改成员或清除 source_still_firing。

    source_still_firing 按关闭时是否仍有 ACTIVE 成员在同一条 UPDATE 内同步，
    避免二次 touch_event 额外递增 version。
    """
    return _one(
        conn.execute(
            text(
                """
                UPDATE alert_events
                SET lifecycle_status = 'CLOSED',
                    closed_at = clock_timestamp(),
                    close_reason = :reason,
                    close_description = :description,
                    source_still_firing = :source_still_firing,
                    version = version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id
                  AND version = :expected_version
                  AND lifecycle_status <> 'CLOSED'
                RETURNING id, scope_id, lifecycle_status, closed_at, close_reason,
                          close_description, version, current_severity, source_still_firing
                """
            ),
            {
                "id": event_id,
                "expected_version": expected_version,
                "reason": reason,
                "description": description,
                "source_still_firing": source_still_firing,
            },
        )
    )


def insert_note(
    conn: Connection,
    *,
    note_id: UUID,
    event_id: UUID,
    scope_id: UUID,
    timeline_seq: int,
    author_id: UUID,
    body: str,
) -> dict[str, Any]:
    row = _one(
        conn.execute(
            text(
                """
                INSERT INTO alert_notes (
                    id, event_id, scope_id, timeline_seq, author_id, body
                ) VALUES (
                    :id, :event_id, :scope_id, :timeline_seq, :author_id, :body
                )
                RETURNING id, event_id, scope_id, timeline_seq, author_id, body, created_at
                """
            ),
            {
                "id": note_id,
                "event_id": event_id,
                "scope_id": scope_id,
                "timeline_seq": timeline_seq,
                "author_id": author_id,
                "body": body,
            },
        )
    )
    if row is None:
        raise RuntimeError("note insert failed")
    return row


def list_notes(
    conn: Connection,
    *,
    event_id: UUID,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    rows = _all(
        conn.execute(
            text(
                """
                SELECT n.id, n.event_id, n.scope_id, n.timeline_seq, n.author_id,
                       u.display_name AS author_display, n.body, n.created_at
                FROM alert_notes n
                JOIN users u ON u.id = n.author_id
                WHERE n.event_id = :id
                ORDER BY n.timeline_seq ASC, n.id ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"id": event_id, "limit": limit, "offset": offset},
        )
    )
    total = int(
        conn.execute(
            text("SELECT count(*) FROM alert_notes WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
    )
    return rows, total


def user_has_scope_permission(
    conn: Connection,
    *,
    user_id: UUID,
    scope_id: UUID,
    permission: str,
) -> bool:
    row = conn.execute(
        text(
            """
            SELECT 1
            FROM users u
            JOIN user_roles ur ON ur.user_id = u.id
            JOIN role_permissions rp ON rp.role_id = ur.role_id
            JOIN permissions p ON p.id = rp.permission_id
            JOIN role_scopes rs ON rs.role_id = ur.role_id
            WHERE u.id = :user_id
              AND u.enabled = true
              AND p.code = :permission
              AND rs.scope_id = :scope_id
            LIMIT 1
            """
        ),
        {"user_id": user_id, "scope_id": scope_id, "permission": permission},
    ).first()
    return row is not None
