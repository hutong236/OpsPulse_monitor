"""Alertmanager 与 Webhook inbox 的表访问。连接由调用方提交。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _one(result: Any) -> dict[str, Any] | None:
    row = result.mappings().first()
    return dict(row) if row is not None else None


def _all(result: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in result.mappings()]


def insert_am(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO am_clusters (
                id, name, api_endpoint, credential_ref, webhook_token_hash,
                config_epoch, status, version
            ) VALUES (
                :id, :name, :api_endpoint, :credential_ref, :webhook_token_hash,
                1, 'REGISTERED', 1
            )
            """
        ),
        values,
    )


def insert_am_scope(conn: Connection, *, link_id: UUID, am_id: UUID, scope_id: UUID) -> None:
    conn.execute(
        text(
            """
            INSERT INTO am_scopes (id, am_id, scope_id)
            VALUES (:id, :am_id, :scope_id)
            """
        ),
        {"id": link_id, "am_id": am_id, "scope_id": scope_id},
    )


def scope_kind(conn: Connection, scope_id: UUID) -> str | None:
    return conn.execute(
        text("SELECT kind FROM scopes WHERE id = :id"),
        {"id": scope_id},
    ).scalar_one_or_none()


def get_am(conn: Connection, am_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, name, api_endpoint, credential_ref, config_epoch, ready_epoch,
                       status, version, created_at, updated_at
                FROM am_clusters
                WHERE id = :id
                """
            ),
            {"id": am_id},
        )
    )


def lock_am_auth(conn: Connection, am_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, name, status, config_epoch, version,
                       webhook_token_hash, previous_token_hash,
                       (previous_token_hash IS NOT NULL
                        AND previous_valid_until > clock_timestamp()) AS previous_live
                FROM am_clusters
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": am_id},
        )
    )


def lock_am(conn: Connection, am_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, name, api_endpoint, credential_ref, config_epoch, ready_epoch,
                       status, version
                FROM am_clusters
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": am_id},
        )
    )


def am_scope_ids(conn: Connection, am_id: UUID) -> list[UUID]:
    rows = conn.execute(
        text("SELECT scope_id FROM am_scopes WHERE am_id = :id ORDER BY scope_id"),
        {"id": am_id},
    ).scalars()
    return list(rows)


def list_ams(
    conn: Connection,
    *,
    scope_ids_filter: list[UUID],
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    if not scope_ids_filter:
        return [], 0
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    holders = []
    for index, scope_id in enumerate(scope_ids_filter):
        key = f"scope_{index}"
        holders.append(f":{key}")
        params[key] = scope_id
    where = "s.scope_id IN (" + ", ".join(holders) + ")"
    if status is not None:
        where += " AND c.status = :status"
        params["status"] = status
    total = int(
        conn.execute(
            text(
                f"""
                SELECT count(DISTINCT c.id)
                FROM am_clusters c
                JOIN am_scopes s ON s.am_id = c.id
                WHERE {where}
                """
            ),
            params,
        ).scalar_one()
    )
    rows = _all(
        conn.execute(
            text(
                f"""
                SELECT DISTINCT c.id, c.name, c.updated_at
                FROM am_clusters c
                JOIN am_scopes s ON s.am_id = c.id
                WHERE {where}
                ORDER BY c.updated_at DESC, c.name
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
    )
    return rows, total


def update_am(
    conn: Connection,
    *,
    am_id: UUID,
    version: int,
    fields: dict[str, Any],
    bump: bool,
) -> dict[str, Any] | None:
    assignments = ["version = version + 1", "updated_at = clock_timestamp()"]
    params: dict[str, Any] = {"id": am_id, "version": version}
    for key, value in fields.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    if bump:
        assignments.append("config_epoch = config_epoch + 1")
        assignments.append("ready_epoch = NULL")
    return _one(
        conn.execute(
            text(
                f"""
                UPDATE am_clusters
                SET {", ".join(assignments)}
                WHERE id = :id AND version = :version
                RETURNING id, name, api_endpoint, credential_ref, config_epoch,
                          ready_epoch, status, version
                """
            ),
            params,
        )
    )


def rotate_token(
    conn: Connection,
    *,
    am_id: UUID,
    version: int,
    new_hash: bytes,
    overlap_seconds: int,
) -> dict[str, Any] | None:
    if overlap_seconds == 0:
        previous_sql = "NULL"
        until_sql = "NULL"
        params: dict[str, Any] = {"id": am_id, "version": version, "new_hash": new_hash}
    else:
        previous_sql = "webhook_token_hash"
        until_sql = "clock_timestamp() + make_interval(secs => :overlap)"
        params = {
            "id": am_id,
            "version": version,
            "new_hash": new_hash,
            "overlap": overlap_seconds,
        }
    return _one(
        conn.execute(
            text(
                f"""
                UPDATE am_clusters
                SET previous_token_hash = {previous_sql},
                    previous_valid_until = {until_sql},
                    webhook_token_hash = :new_hash,
                    config_epoch = config_epoch + 1,
                    ready_epoch = NULL,
                    version = version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id AND version = :version
                RETURNING id, config_epoch, version, previous_valid_until
                """
            ),
            params,
        )
    )


def bound_prom_ids(conn: Connection, am_id: UUID) -> list[UUID]:
    rows = conn.execute(
        text("SELECT prom_id FROM prom_am_bindings WHERE am_id = :id ORDER BY prom_id"),
        {"id": am_id},
    ).scalars()
    return list(rows)


def logical_sources(conn: Connection, am_id: UUID) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT c.logical_source_id
            FROM prom_am_bindings b
            JOIN prom_clusters c ON c.id = b.prom_id
            WHERE b.am_id = :id
            ORDER BY c.logical_source_id
            """
        ),
        {"id": am_id},
    ).scalars()
    return [str(item) for item in rows]


def lock_prom(conn: Connection, prom_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, logical_source_id, status, version
                FROM prom_clusters
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": prom_id},
        )
    )


def lock_binding_for_prom(conn: Connection, prom_id: UUID) -> UUID | None:
    return conn.execute(
        text("SELECT am_id FROM prom_am_bindings WHERE prom_id = :id FOR UPDATE"),
        {"id": prom_id},
    ).scalar_one_or_none()


def delete_binding(conn: Connection, *, am_id: UUID, prom_id: UUID) -> None:
    conn.execute(
        text("DELETE FROM prom_am_bindings WHERE am_id = :am_id AND prom_id = :prom_id"),
        {"am_id": am_id, "prom_id": prom_id},
    )


def insert_binding(
    conn: Connection,
    *,
    binding_id: UUID,
    prom_id: UUID,
    am_id: UUID,
    scope_id: UUID,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO prom_am_bindings (id, prom_id, am_id, scope_id)
            VALUES (:id, :prom_id, :am_id, :scope_id)
            """
        ),
        {"id": binding_id, "prom_id": prom_id, "am_id": am_id, "scope_id": scope_id},
    )


def invalidate_prom_epoch(conn: Connection, prom_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE prom_clusters
            SET config_epoch = config_epoch + 1,
                ready_epoch = NULL,
                status = CASE WHEN status = 'READY' THEN 'REGISTERED' ELSE status END,
                version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id
            """
        ),
        {"id": prom_id},
    )


def insert_batch(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["payload"] = _json(values["payload"])
    conn.execute(
        text(
            """
            INSERT INTO webhook_batches (
                id, am_id, received_at, version, payload, truncated_count,
                truncation_marker, request_id, alert_count, group_key, receiver
            ) VALUES (
                :id, :am_id, clock_timestamp(), '4', CAST(:payload AS jsonb),
                :truncated_count, :truncation_marker, :request_id, :alert_count,
                :group_key, :receiver
            )
            """
        ),
        payload,
    )


def insert_raw(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["labels"] = _json(values["labels"])
    payload["annotations"] = _json(values["annotations"])
    payload["field_truncations"] = _json(values["field_truncations"])
    payload["truncation_flags"] = "{" + ",".join(values["truncation_flags"]) + "}"
    conn.execute(
        text(
            """
            INSERT INTO raw_alerts (
                id, batch_id, item_index, received_at, receipt_scope_id, scope_id,
                source_key, identity_key, source_status, starts_at, starts_at_exact,
                ends_at, ends_at_exact, labels, annotations, original_severity, severity,
                bucket, binding_state, isolation_reason, attempts, available_at,
                fingerprint, generator_url, truncation_flags, field_truncations
            ) VALUES (
                :id, :batch_id, :item_index, :received_at, :receipt_scope_id, :scope_id,
                :source_key, :identity_key, :source_status, :starts_at, :starts_at_exact,
                :ends_at, :ends_at_exact, CAST(:labels AS jsonb), CAST(:annotations AS jsonb),
                :original_severity, :severity, :bucket, :binding_state, :isolation_reason,
                0, clock_timestamp(), :fingerprint, :generator_url,
                CAST(:truncation_flags AS text[]), CAST(:field_truncations AS jsonb)
            )
            """
        ),
        payload,
    )


def insert_receipt(conn: Connection, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["detail"] = _json(values["detail"])
    conn.execute(
        text(
            """
            INSERT INTO webhook_test_receipts (
                id, am_id, prom_id, scope_id, config_epoch, marker_hash, status, detail
            ) VALUES (
                :id, :am_id, :prom_id, :scope_id, :config_epoch, :marker_hash, 'PENDING',
                CAST(:detail AS jsonb)
            )
            """
        ),
        payload,
    )


def lock_receipt_by_hash(
    conn: Connection, *, am_id: UUID, marker_hash: bytes
) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, am_id, config_epoch, status
                FROM webhook_test_receipts
                WHERE am_id = :am_id AND marker_hash = :marker_hash
                FOR UPDATE
                """
            ),
            {"am_id": am_id, "marker_hash": marker_hash},
        )
    )


def mark_receipt(
    conn: Connection,
    *,
    receipt_id: UUID,
    status: str,
    batch_id: UUID,
) -> None:
    conn.execute(
        text(
            """
            UPDATE webhook_test_receipts
            SET status = :status,
                batch_id = :batch_id,
                received_at = clock_timestamp()
            WHERE id = :id AND status = 'PENDING'
            """
        ),
        {"id": receipt_id, "status": status, "batch_id": batch_id},
    )


def list_receipts(conn: Connection, am_id: UUID) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT id, am_id, prom_id, config_epoch, status, created_at, received_at
                FROM webhook_test_receipts
                WHERE am_id = :id
                ORDER BY created_at DESC, id
                """
            ),
            {"id": am_id},
        )
    )


def claim_pending(
    conn: Connection,
    *,
    lease_token: UUID,
    lease_seconds: int,
    claim_limit: int,
) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                WITH picked AS (
                    SELECT id
                    FROM raw_alerts
                    WHERE bucket = 'PENDING'
                      AND available_at <= clock_timestamp()
                      AND (lease_until IS NULL OR lease_until <= clock_timestamp())
                    ORDER BY available_at, id
                    FOR UPDATE SKIP LOCKED
                    LIMIT :claim_limit
                )
                UPDATE raw_alerts AS target
                SET lease_token = :lease_token,
                    lease_until = clock_timestamp() + make_interval(secs => :lease_seconds),
                    attempts = target.attempts + 1
                FROM picked
                WHERE target.id = picked.id
                RETURNING target.id, target.batch_id, target.lease_token, target.attempts
                """
            ),
            {
                "lease_token": lease_token,
                "lease_seconds": lease_seconds,
                "claim_limit": claim_limit,
            },
        )
    )


def lock_raw(conn: Connection, raw_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, batch_id, bucket, received_at, labels, attempts, lease_token,
                       receipt_scope_id, source_key, starts_at_exact
                FROM raw_alerts
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": raw_id},
        )
    )


def replay_raw(conn: Connection, raw_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                UPDATE raw_alerts
                SET bucket = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN 'PENDING'
                        ELSE bucket
                    END,
                    binding_state = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN 'UNBOUND'
                        ELSE binding_state
                    END,
                    isolation_reason = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE isolation_reason
                    END,
                    lease_token = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE lease_token
                    END,
                    lease_until = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE lease_until
                    END,
                    error_code = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE error_code
                    END,
                    processed_at = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE processed_at
                    END,
                    event_id = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE event_id
                    END,
                    resource_id = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN NULL
                        ELSE resource_id
                    END,
                    attempts = CASE
                        WHEN bucket = 'DEAD_LETTER' THEN 0
                        ELSE attempts
                    END,
                    available_at = CASE
                        WHEN bucket IN (
                            'PENDING', 'DEAD_LETTER', 'NEW_EVENT', 'MERGED', 'STALE',
                            'CLOSED_ACTIVE', 'RESOLVED'
                        ) THEN clock_timestamp()
                        ELSE available_at
                    END
                WHERE id = :id
                RETURNING id, batch_id, bucket, received_at, attempts, labels
                """
            ),
            {"id": raw_id},
        )
    )


def count_table(conn: Connection, table: str) -> int:
    if table not in {"webhook_batches", "raw_alerts", "webhook_test_receipts", "am_clusters"}:
        raise RuntimeError("拒绝未登记的计数表")
    return int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())
