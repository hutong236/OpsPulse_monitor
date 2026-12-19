"""发布记录只追加。目标状态和 desired/applied 指针由发布流程更新。"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine


def lock_rule_version(conn: Connection, rule_id: UUID, expected: int) -> int | None:
    updated = conn.execute(
        text(
            """
            UPDATE rules
            SET version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id AND version = :expected
            RETURNING version
            """
        ),
        {"id": rule_id, "expected": expected},
    ).scalar_one_or_none()
    if updated is None:
        return None
    return int(updated)


def lock_prom_targets(conn: Connection, prom_ids: list[UUID]) -> None:
    if not prom_ids:
        return
    conn.execute(
        text(
            """
            SELECT rule_id
            FROM rule_targets
            WHERE prom_id IN :prom_ids
            FOR UPDATE
            """
        ).bindparams(bindparam("prom_ids", expanding=True)),
        {"prom_ids": prom_ids},
    )


def load_version(conn: Connection, version_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
                SELECT v.id, v.rule_id, v.scope_id, v.number, v.name, v.mode, v.metric,
                       v.operator, v.threshold, v.expr, v.for_seconds, v.severity,
                       v.labels, v.annotations, v.aggregation_label, v.enabled,
                       v.resource_ids, v.target_prom_ids, v.content_hash, v.conditions,
                       r.stable_alertname
                FROM rule_versions v
                JOIN rules r ON r.id = v.rule_id
                WHERE v.id = :id
                """
            ),
            {"id": version_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def applied_rules(conn: Connection, prom_id: UUID) -> list[dict[str, Any]]:
    rows = (
        conn.execute(
            text(
                """
                SELECT v.id, v.rule_id, v.number, v.name, v.expr, v.for_seconds, v.severity,
                       v.labels, v.annotations, v.enabled, r.stable_alertname
                FROM rule_targets rt
                JOIN rule_versions v ON v.id = rt.applied_version_id AND v.rule_id = rt.rule_id
                JOIN rules r ON r.id = rt.rule_id
                WHERE rt.prom_id = :prom_id
                  AND rt.applied_version_id IS NOT NULL
                """
            ),
            {"prom_id": prom_id},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def load_proms(conn: Connection, scope_id: UUID, prom_ids: list[UUID]) -> list[dict[str, Any]]:
    if not prom_ids:
        return []
    rows = (
        conn.execute(
            text(
                """
                SELECT c.id, c.query_endpoint, c.status
                FROM prom_clusters c
                JOIN integration_scopes s ON s.prom_id = c.id AND s.scope_id = :scope_id
                WHERE c.id IN :prom_ids
                """
            ).bindparams(bindparam("prom_ids", expanding=True)),
            {"scope_id": scope_id, "prom_ids": prom_ids},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def blocking(conn: Connection, prom_ids: list[UUID]) -> list[dict[str, Any]]:
    if not prom_ids:
        return []
    rows = (
        conn.execute(
            text(
                """
                SELECT release_id, prom_id, status
                FROM rule_release_targets
                WHERE prom_id IN :prom_ids
                  AND status IN ('PENDING', 'WRITING', 'RELOADING', 'VERIFYING', 'UNKNOWN')
                """
            ).bindparams(bindparam("prom_ids", expanding=True)),
            {"prom_ids": prom_ids},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def latest_release_id(conn: Connection, rule_id: UUID) -> UUID | None:
    value = conn.execute(
        text(
            """
            SELECT id
            FROM rule_releases
            WHERE rule_id = :rule_id
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """
        ),
        {"rule_id": rule_id},
    ).scalar_one_or_none()
    return value if isinstance(value, UUID) else None


def version_was_applied(conn: Connection, rule_id: UUID, version_id: UUID) -> bool:
    found = conn.execute(
        text(
            """
            SELECT 1
            FROM rule_release_targets t
            JOIN rule_releases rel ON rel.id = t.release_id
            WHERE rel.rule_id = :rule_id
              AND rel.target_version_id = :version_id
              AND t.status = 'APPLIED'
            LIMIT 1
            """
        ),
        {"rule_id": rule_id, "version_id": version_id},
    ).first()
    return found is not None


def insert_release(conn: Connection, row: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO rule_releases (
                id, scope_id, rule_id, release_type, target_version_id, previous_release_id,
                artifact_content, artifact_sha256, requested_by
            ) VALUES (
                :id, :scope_id, :rule_id, :release_type, :target_version_id,
                :previous_release_id, :artifact_content, :artifact_sha256, :requested_by
            )
            """
        ),
        row,
    )


def last_applied_sha(conn: Connection, prom_id: UUID) -> str | None:
    value = conn.execute(
        text(
            """
            SELECT artifact_sha256
            FROM rule_release_targets
            WHERE prom_id = :prom_id
              AND status = 'APPLIED'
            ORDER BY finished_at DESC NULLS LAST, release_id DESC
            LIMIT 1
            """
        ),
        {"prom_id": prom_id},
    ).scalar_one_or_none()
    if value is None:
        return None
    return str(value)


def target_status(conn: Connection, release_id: UUID, prom_id: UUID) -> str | None:
    value = conn.execute(
        text(
            """
            SELECT status
            FROM rule_release_targets
            WHERE release_id = :release_id AND prom_id = :prom_id
            """
        ),
        {"release_id": release_id, "prom_id": prom_id},
    ).scalar_one_or_none()
    if value is None:
        return None
    return str(value)


def advisory_keys(prom_id: UUID) -> tuple[int, int]:
    digest = hashlib.sha256(prom_id.bytes).digest()
    return (
        int.from_bytes(digest[:4], "big", signed=True),
        int.from_bytes(digest[4:8], "big", signed=True),
    )


class PromLease:
    """会话级咨询锁。发布持有期间，对账不能把该集群收成终态。"""

    def __init__(self, engine: Engine, prom_id: UUID) -> None:
        self.keys = advisory_keys(prom_id)
        self.conn = engine.connect()
        self._held = False
        locked = self.conn.execute(
            text("SELECT pg_advisory_lock(:a, :b)"),
            {"a": self.keys[0], "b": self.keys[1]},
        ).scalar_one()
        del locked
        self.conn.commit()
        self._held = True

    def release(self) -> None:
        try:
            if self._held:
                self.conn.execute(
                    text("SELECT pg_advisory_unlock(:a, :b)"),
                    {"a": self.keys[0], "b": self.keys[1]},
                )
                self.conn.commit()
                self._held = False
        finally:
            self.conn.close()


def try_prom_lease(engine: Engine, prom_id: UUID) -> PromLease | None:
    keys = advisory_keys(prom_id)
    conn = engine.connect()
    got = conn.execute(
        text("SELECT pg_try_advisory_lock(:a, :b)"),
        {"a": keys[0], "b": keys[1]},
    ).scalar_one()
    conn.commit()
    if not got:
        conn.close()
        return None
    lease = PromLease.__new__(PromLease)
    lease.keys = keys
    lease.conn = conn
    lease._held = True
    return lease


def insert_target(conn: Connection, row: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO rule_release_targets (
                release_id, prom_id, scope_id, rule_id, status, observed_hash, fence_token,
                expected_fence, expected_hash, previous_sha256, artifact_content,
                artifact_sha256, marker, manifest, error_code, error_message, started_at
            ) VALUES (
                :release_id, :prom_id, :scope_id, :rule_id, :status, :observed_hash,
                :fence_token, :expected_fence, :expected_hash, :previous_sha256,
                :artifact_content, :artifact_sha256, :marker, CAST(:manifest AS jsonb),
                :error_code, :error_message, clock_timestamp()
            )
            """
        ),
        {**row, "manifest": json.dumps(row["manifest"], sort_keys=True, ensure_ascii=False)},
    )


def record_expectation(
    conn: Connection,
    *,
    release_id: UUID,
    prom_id: UUID,
    expected_fence: int,
    expected_hash: str,
    previous_sha256: str,
) -> None:
    conn.execute(
        text(
            """
            UPDATE rule_release_targets
            SET expected_fence = :expected_fence,
                expected_hash = :expected_hash,
                previous_sha256 = :previous_sha256,
                fence_token = :expected_fence
            WHERE release_id = :release_id
              AND prom_id = :prom_id
              AND status = 'PENDING'
            """
        ),
        {
            "release_id": release_id,
            "prom_id": prom_id,
            "expected_fence": expected_fence,
            "expected_hash": expected_hash,
            "previous_sha256": previous_sha256,
        },
    )


def mark_target(
    conn: Connection,
    *,
    release_id: UUID,
    prom_id: UUID,
    status: str,
    observed_hash: str | None,
    fence_token: int,
    error_code: str | None,
    error_message: str | None,
    terminal: bool,
) -> int:
    updated = conn.execute(
        text(
            """
            UPDATE rule_release_targets
            SET status = :status,
                observed_hash = :observed_hash,
                fence_token = :fence_token,
                error_code = :error_code,
                error_message = :error_message,
                finished_at = CASE
                    WHEN :terminal THEN clock_timestamp()
                    ELSE finished_at
                END
            WHERE release_id = :release_id
              AND prom_id = :prom_id
              AND status IN ('PENDING', 'WRITING', 'RELOADING', 'VERIFYING', 'UNKNOWN')
            """
        ),
        {
            "release_id": release_id,
            "prom_id": prom_id,
            "status": status,
            "observed_hash": observed_hash,
            "fence_token": fence_token,
            "error_code": error_code,
            "error_message": error_message,
            "terminal": terminal,
        },
    )
    return int(updated.rowcount)


def mark_applied_pointer(
    conn: Connection, *, rule_id: UUID, prom_id: UUID, version_id: UUID
) -> None:
    conn.execute(
        text(
            """
            UPDATE rule_targets
            SET desired_version_id = :version_id,
                applied_version_id = :version_id
            WHERE rule_id = :rule_id AND prom_id = :prom_id
            """
        ),
        {"rule_id": rule_id, "prom_id": prom_id, "version_id": version_id},
    )
    conn.execute(
        text(
            """
            UPDATE rules
            SET desired_version_id = :version_id,
                updated_at = clock_timestamp()
            WHERE id = :rule_id
            """
        ),
        {"rule_id": rule_id, "version_id": version_id},
    )
    conn.execute(
        text(
            """
            UPDATE rules
            SET applied_version_id = :version_id,
                updated_at = clock_timestamp()
            WHERE id = :rule_id
              AND NOT EXISTS (
                  SELECT 1
                  FROM rule_targets
                  WHERE rule_id = :rule_id
                    AND applied_version_id IS DISTINCT FROM :version_id
              )
            """
        ),
        {"rule_id": rule_id, "version_id": version_id},
    )


def get_release(conn: Connection, release_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
                SELECT id, scope_id, rule_id, release_type, target_version_id,
                       previous_release_id, artifact_sha256, requested_by, created_at
                FROM rule_releases
                WHERE id = :id
                """
            ),
            {"id": release_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_targets(conn: Connection, release_id: UUID) -> list[dict[str, Any]]:
    rows = (
        conn.execute(
            text(
                """
                SELECT release_id, prom_id, scope_id, rule_id, status, observed_hash,
                       fence_token, expected_fence, expected_hash, previous_sha256,
                       artifact_content, artifact_sha256, marker, manifest, error_code,
                       error_message, started_at, finished_at
                FROM rule_release_targets
                WHERE release_id = :id
                ORDER BY prom_id
                """
            ),
            {"id": release_id},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def list_releases(
    conn: Connection, *, rule_id: UUID, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    rows = (
        conn.execute(
            text(
                """
                SELECT id, scope_id, rule_id, release_type, target_version_id,
                       previous_release_id, artifact_sha256, requested_by, created_at
                FROM rule_releases
                WHERE rule_id = :rule_id
                ORDER BY created_at DESC, id DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"rule_id": rule_id, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    total = int(
        conn.execute(
            text("SELECT count(*) FROM rule_releases WHERE rule_id = :rule_id"),
            {"rule_id": rule_id},
        ).scalar_one()
    )
    return [dict(row) for row in rows], total


def rule_version_number(conn: Connection, rule_id: UUID) -> int | None:
    value = conn.execute(
        text("SELECT version FROM rules WHERE id = :id"),
        {"id": rule_id},
    ).scalar_one_or_none()
    if value is None:
        return None
    return int(value)


def open_targets(conn: Connection) -> list[dict[str, Any]]:
    rows = (
        conn.execute(
            text(
                """
                SELECT t.release_id, t.prom_id, t.scope_id, t.rule_id, t.status,
                       t.artifact_content, t.artifact_sha256, t.marker, t.manifest,
                       t.previous_sha256, t.fence_token, c.query_endpoint
                FROM rule_release_targets t
                JOIN prom_clusters c ON c.id = t.prom_id
                WHERE t.status IN ('PENDING', 'WRITING', 'RELOADING', 'VERIFYING', 'UNKNOWN')
                ORDER BY t.started_at NULLS FIRST, t.release_id, t.prom_id
                """
            )
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def db_now(conn: Connection) -> Any:
    return conn.execute(text("SELECT clock_timestamp()")).scalar_one()
