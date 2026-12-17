"""接入表访问。只使用调用方给出的连接，不自行提交。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _one(result: Any) -> dict[str, Any] | None:
    row = result.mappings().first()
    return dict(row) if row is not None else None


def _all(result: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in result.mappings()]


def insert_cluster(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO prom_clusters (
                id, logical_source_id, name, query_endpoint, credential_ref, adapter_type,
                config_locator_ref, config_epoch, ready_epoch, status, scrape_interval_seconds
            ) VALUES (
                :id, :logical_source_id, :name, :query_endpoint, :credential_ref, 'file',
                :config_locator_ref, 1, NULL, 'REGISTERED', :scrape_interval_seconds
            )
            """
        ),
        values,
    )


def insert_scope_link(conn: Connection, *, link_id: UUID, scope_id: UUID, prom_id: UUID) -> None:
    conn.execute(
        text(
            """
            INSERT INTO integration_scopes (id, kind, scope_id, prom_id, am_id)
            VALUES (:id, 'prometheus', :scope_id, :prom_id, NULL)
            """
        ),
        {"id": link_id, "scope_id": scope_id, "prom_id": prom_id},
    )


def insert_state(conn: Connection, prom_id: UUID) -> None:
    conn.execute(
        text(
            """
            INSERT INTO cluster_config_state (prom_id, fence, blocked, state)
            VALUES (:prom_id, 0, false, 'IDLE')
            """
        ),
        {"prom_id": prom_id},
    )


def lock_cluster(conn: Connection, prom_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT c.id, c.logical_source_id, c.name, c.query_endpoint, c.credential_ref,
                       c.adapter_type, c.config_locator_ref, c.config_epoch, c.ready_epoch,
                       c.status, c.scrape_interval_seconds, c.version,
                       s.fence, s.blocked, s.state AS config_state, s.desired_artifact_id,
                       s.applied_artifact_id, s.version AS state_version, s.observed_hash
                FROM prom_clusters c
                JOIN cluster_config_state s ON s.prom_id = c.id
                WHERE c.id = :id
                FOR UPDATE OF c, s
                """
            ),
            {"id": prom_id},
        )
    )


def get_cluster(conn: Connection, prom_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT c.id, c.logical_source_id, c.name, c.query_endpoint, c.credential_ref,
                       c.adapter_type, c.config_locator_ref, c.config_epoch, c.ready_epoch,
                       c.status, c.scrape_interval_seconds, c.version,
                       s.fence, s.blocked, s.state AS config_state, s.desired_artifact_id,
                       s.applied_artifact_id, s.observed_hash
                FROM prom_clusters c
                JOIN cluster_config_state s ON s.prom_id = c.id
                WHERE c.id = :id
                """
            ),
            {"id": prom_id},
        )
    )


def scope_ids(conn: Connection, prom_id: UUID) -> list[UUID]:
    rows = conn.execute(
        text("SELECT scope_id FROM integration_scopes WHERE prom_id = :id ORDER BY scope_id"),
        {"id": prom_id},
    ).scalars()
    return list(rows)


def list_clusters(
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
    where = (
        "c.id IN (SELECT prom_id FROM integration_scopes WHERE scope_id IN ("
        + ", ".join(holders)
        + "))"
    )
    if status is not None:
        where += " AND c.status = :status"
        params["status"] = status
    total = conn.execute(
        text(
            f"""
            SELECT count(*)
            FROM prom_clusters c
            WHERE {where}
            """
        ),
        params,
    ).scalar_one()
    rows = _all(
        conn.execute(
            text(
                f"""
                SELECT c.id
                FROM prom_clusters c
                WHERE {where}
                ORDER BY c.created_at, c.id
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
    )
    return rows, int(total)


def upsert_check(
    conn: Connection,
    *,
    prom_id: UUID,
    config_epoch: int,
    step: str,
    result: str,
    error_code: str | None,
    detail: dict[str, Any],
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO integration_checks (
                id, kind, cluster_id, config_epoch, step, checked_at, result, error_code, detail
            ) VALUES (
                :id, 'prometheus', :prom_id, :epoch, :step, now(), :result, :error_code,
                CAST(:detail AS jsonb)
            )
            ON CONFLICT (kind, cluster_id, config_epoch, step)
            DO UPDATE SET
                checked_at = now(),
                result = EXCLUDED.result,
                error_code = EXCLUDED.error_code,
                detail = EXCLUDED.detail
            """
        ),
        {
            "id": uuid4(),
            "prom_id": prom_id,
            "epoch": config_epoch,
            "step": step,
            "result": result,
            "error_code": error_code,
            "detail": _json(detail),
        },
    )


def list_checks(conn: Connection, prom_id: UUID, config_epoch: int) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT config_epoch, step, result, error_code, detail, checked_at
                FROM integration_checks
                WHERE kind = 'prometheus' AND cluster_id = :id AND config_epoch = :epoch
                ORDER BY step
                """
            ),
            {"id": prom_id, "epoch": config_epoch},
        )
    )


def passing_steps(conn: Connection, prom_id: UUID, config_epoch: int) -> set[str]:
    rows = conn.execute(
        text(
            """
            SELECT step FROM integration_checks
            WHERE kind = 'prometheus' AND cluster_id = :id
              AND config_epoch = :epoch AND result = 'PASS'
            """
        ),
        {"id": prom_id, "epoch": config_epoch},
    ).scalars()
    return set(rows)


def mark_ready(conn: Connection, prom_id: UUID, config_epoch: int) -> int:
    result = conn.execute(
        text(
            """
            UPDATE prom_clusters
            SET status = 'READY', ready_epoch = config_epoch, version = version + 1,
                updated_at = now()
            WHERE id = :id AND config_epoch = :epoch AND status <> 'UNKNOWN'
            """
        ),
        {"id": prom_id, "epoch": config_epoch},
    )
    return int(result.rowcount or 0)


def set_status(conn: Connection, prom_id: UUID, config_epoch: int, status: str) -> int:
    clearing = ", ready_epoch = NULL" if status != "READY" else ""
    result = conn.execute(
        text(
            f"""
            UPDATE prom_clusters
            SET status = :status, updated_at = now(){clearing}
            WHERE id = :id AND config_epoch = :epoch
            """
        ),
        {"id": prom_id, "epoch": config_epoch, "status": status},
    )
    return int(result.rowcount or 0)


def insert_target(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO prom_targets (id, prom_id, scope_id, job, instance, enabled)
            VALUES (:id, :prom_id, :scope_id, :job, :instance, true)
            """
        ),
        values,
    )


def insert_mapping(conn: Connection, values: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO prom_target_mappings (
                id, prom_id, target_id, scope_id, source_key, map_label
            ) VALUES (
                :id, :prom_id, :target_id, :scope_id, :source_key, :map_label
            )
            """
        ),
        values,
    )


def list_targets(conn: Connection, prom_id: UUID) -> list[dict[str, Any]]:
    return _all(
        conn.execute(
            text(
                """
                SELECT t.id, t.prom_id, t.scope_id, t.job, t.instance, t.enabled, t.version,
                       m.id AS mapping_id, m.source_key, m.map_label
                FROM prom_targets t
                LEFT JOIN prom_target_mappings m ON m.target_id = t.id
                WHERE t.prom_id = :id AND t.deleted_at IS NULL
                ORDER BY t.job, t.instance, t.id
                """
            ),
            {"id": prom_id},
        )
    )


def get_target(conn: Connection, prom_id: UUID, target_id: UUID) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                SELECT id, prom_id, scope_id, job, instance, enabled, version
                FROM prom_targets
                WHERE prom_id = :prom_id AND id = :id AND deleted_at IS NULL
                """
            ),
            {"prom_id": prom_id, "id": target_id},
        )
    )


def bump_epoch(conn: Connection, prom_id: UUID, version: int) -> dict[str, Any] | None:
    return _one(
        conn.execute(
            text(
                """
                UPDATE prom_clusters
                SET config_epoch = config_epoch + 1,
                    ready_epoch = NULL,
                    status = 'REGISTERED',
                    version = version + 1,
                    updated_at = now()
                WHERE id = :id AND version = :version
                RETURNING config_epoch, version, status, ready_epoch
                """
            ),
            {"id": prom_id, "version": version},
        )
    )


def claim_cluster_version(conn: Connection, prom_id: UUID, version: int) -> int | None:
    row = _one(
        conn.execute(
            text(
                """
                UPDATE prom_clusters
                SET version = version + 1, updated_at = now()
                WHERE id = :id AND version = :version
                RETURNING version
                """
            ),
            {"id": prom_id, "version": version},
        )
    )
    if row is None:
        return None
    return int(row["version"])


def cas_config_state(
    conn: Connection,
    prom_id: UUID,
    *,
    baseline_fence: int,
    values: dict[str, Any],
) -> int:
    if not values:
        return 0
    assignments = ["version = version + 1", "updated_at = now()"]
    params: dict[str, Any] = {"prom_id": prom_id, "baseline_fence": baseline_fence}
    for key, value in values.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    result = conn.execute(
        text(
            f"""
            UPDATE cluster_config_state
            SET {", ".join(assignments)}
            WHERE prom_id = :prom_id
              AND fence = :baseline_fence
              AND state = 'APPLYING'
            """
        ),
        params,
    )
    return int(result.rowcount or 0)


def patch_cluster(
    conn: Connection,
    *,
    prom_id: UUID,
    version: int,
    fields: dict[str, Any],
    bump: bool,
) -> dict[str, Any] | None:
    assignments = ["version = version + 1", "updated_at = now()"]
    params: dict[str, Any] = {"id": prom_id, "version": version}
    for key, value in fields.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    if bump:
        assignments.extend(
            [
                "config_epoch = config_epoch + 1",
                "ready_epoch = NULL",
                "status = 'REGISTERED'",
            ]
        )
    return _one(
        conn.execute(
            text(
                f"""
                UPDATE prom_clusters
                SET {", ".join(assignments)}
                WHERE id = :id AND version = :version
                RETURNING config_epoch, version, status, ready_epoch, query_endpoint,
                          credential_ref, scrape_interval_seconds, name
                """
            ),
            params,
        )
    )


def next_revision(conn: Connection, prom_id: UUID) -> int:
    value = conn.execute(
        text("SELECT COALESCE(MAX(revision), 0) + 1 FROM config_artifacts WHERE prom_id = :id"),
        {"id": prom_id},
    ).scalar_one()
    return int(value)


def artifact_revision(conn: Connection, artifact_id: UUID | None) -> int:
    if artifact_id is None:
        return 0
    value = conn.execute(
        text("SELECT revision FROM config_artifacts WHERE id = :id"),
        {"id": artifact_id},
    ).scalar_one()
    return int(value)


def insert_artifact(conn: Connection, values: dict[str, Any]) -> None:
    values = dict(values)
    values["manifest"] = _json(values["manifest"])
    conn.execute(
        text(
            """
            INSERT INTO config_artifacts (
                id, prom_id, revision, sha256, marker, manifest, storage_ref,
                previous_artifact_id, created_by
            ) VALUES (
                :id, :prom_id, :revision, :sha256, :marker, CAST(:manifest AS jsonb),
                :storage_ref, :previous_artifact_id, :created_by
            )
            """
        ),
        values,
    )


def update_state(conn: Connection, prom_id: UUID, values: dict[str, Any]) -> None:
    assignments = ["version = version + 1", "updated_at = now()"]
    params: dict[str, Any] = {"prom_id": prom_id}
    for key, value in values.items():
        assignments.append(f"{key} = :{key}")
        params[key] = value
    conn.execute(
        text(
            f"""
            UPDATE cluster_config_state
            SET {", ".join(assignments)}
            WHERE prom_id = :prom_id
            """
        ),
        params,
    )


def insert_fence_event(conn: Connection, values: dict[str, Any]) -> None:
    values = dict(values)
    values["detail"] = _json(values["detail"])
    values["id"] = values.get("id") or uuid4()
    conn.execute(
        text(
            """
            INSERT INTO config_fence_events (
                id, prom_id, fence, artifact_id, phase, outcome, detail
            ) VALUES (
                :id, :prom_id, :fence, :artifact_id, :phase, :outcome, CAST(:detail AS jsonb)
            )
            """
        ),
        values,
    )


def upsert_health(
    conn: Connection,
    *,
    prom_id: UUID,
    target_id: UUID,
    config_epoch: int,
    status: str,
    up_value: str | None,
    detail: dict[str, Any],
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO prom_target_health (
                id, target_id, prom_id, config_epoch, status, up_value, observed_at, detail
            ) VALUES (
                :id, :target_id, :prom_id, :epoch, :status, :up_value, now(),
                CAST(:detail AS jsonb)
            )
            ON CONFLICT (target_id, config_epoch)
            DO UPDATE SET
                status = EXCLUDED.status,
                up_value = EXCLUDED.up_value,
                observed_at = now(),
                detail = EXCLUDED.detail
            """
        ),
        {
            "id": uuid4(),
            "target_id": target_id,
            "prom_id": prom_id,
            "epoch": config_epoch,
            "status": status,
            "up_value": up_value,
            "detail": _json(detail),
        },
    )


def db_now(conn: Connection) -> Any:
    return conn.execute(text("SELECT now()")).scalar_one()
