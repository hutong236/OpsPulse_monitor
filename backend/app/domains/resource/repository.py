"""资源仓储。SQL 只接收绑定参数。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection

_TARGET_LATERAL = """
LEFT JOIN LATERAL (
    SELECT MIN(t.scrape_interval_seconds) FILTER (WHERE t.enabled AND t.critical)
               AS scrape_interval_seconds,
           COUNT(*) FILTER (WHERE t.enabled AND t.critical) AS critical_count
    FROM resource_targets t
    WHERE t.resource_id = r.id AND t.deleted_at IS NULL
) age_target ON true
"""

_EVIDENCE_CRITICAL = """
EXISTS (
    SELECT 1
    FROM jsonb_array_elements(COALESCE(h.active_source_evidence, '[]'::jsonb)) item
    WHERE item->>'source_state' = 'ACTIVE'
      AND item->>'severity' IN ('P1', 'P2')
      AND item->>'source_type' IN ('AUTO', 'MANUAL')
      AND (
          item->>'source_type' = 'AUTO'
          OR item->>'lifecycle_status' IN ('FIRING', 'PROCESSING')
      )
)
"""

_EVIDENCE_WARNING = """
EXISTS (
    SELECT 1
    FROM jsonb_array_elements(COALESCE(h.active_source_evidence, '[]'::jsonb)) item
    WHERE item->>'source_state' = 'ACTIVE'
      AND item->>'severity' IN ('P3', 'P4')
      AND item->>'source_type' IN ('AUTO', 'MANUAL')
      AND (
          item->>'source_type' = 'AUTO'
          OR item->>'lifecycle_status' IN ('FIRING', 'PROCESSING')
      )
)
"""


def _metric_expired(name: str) -> str:
    observed = f"h.metrics -> '{name}' ->> 'observed_at'"
    return f"""
    (
        CASE
            WHEN NOT jsonb_exists(COALESCE(h.metrics, '{{}}'::jsonb), '{name}') THEN true
            WHEN COALESCE({observed}, '') = '' THEN true
            ELSE CAST({observed} AS timestamptz)
                 < now() - make_interval(secs => age_target.scrape_interval_seconds * 2)
        END
    )
    """


_SAMPLE_STALE = f"""
(
    h.metrics_observed_at IS NULL
    OR age_target.scrape_interval_seconds IS NULL
    OR h.metrics_observed_at < now() - make_interval(secs => age_target.scrape_interval_seconds * 2)
    OR {_metric_expired("cpu")}
    OR {_metric_expired("memory")}
    OR {_metric_expired("up")}
)
"""

# 读路径有效状态：停用、无关键目标，或样本已超过 2 个 scrape 周期时不再沿用落库的正常/超阈。
_EFFECTIVE_STATUS = f"""
CASE
    WHEN r.enabled AND age_target.critical_count > 0 AND NOT ({_SAMPLE_STALE})
        THEN COALESCE(h.status, 'UNKNOWN')
    WHEN {_EVIDENCE_CRITICAL} THEN 'CRITICAL'
    WHEN {_EVIDENCE_WARNING} THEN 'WARNING'
    ELSE 'UNKNOWN'
END
"""

_STATUS_RANK = f"""
CASE ({_EFFECTIVE_STATUS})
    WHEN 'CRITICAL' THEN 1
    WHEN 'WARNING' THEN 2
    WHEN 'UNKNOWN' THEN 3
    ELSE 4
END
"""

_RESOURCE_FROM = f"""
FROM resources r
LEFT JOIN resource_health h ON h.resource_id = r.id
LEFT JOIN users u ON u.id = r.owner_id
{_TARGET_LATERAL}
"""


def insert_resource(
    conn: Connection,
    *,
    resource_id: UUID,
    scope_id: UUID,
    name: str,
    resource_type: str,
    ip: str | None,
    owner_id: UUID | None,
    environment: str,
    enabled: bool,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO resources (
                id, scope_id, name, type, ip, owner_id, environment, enabled
            ) VALUES (
                :id, :scope_id, :name, :type, CAST(:ip AS inet), :owner_id, :environment, :enabled
            )
            """
        ),
        {
            "id": resource_id,
            "scope_id": scope_id,
            "name": name,
            "type": resource_type,
            "ip": ip,
            "owner_id": owner_id,
            "environment": environment,
            "enabled": enabled,
        },
    )


def insert_health(conn: Connection, *, resource_id: UUID, scope_id: UUID) -> None:
    conn.execute(
        text(
            """
            INSERT INTO resource_health (
                resource_id, scope_id, status, observed_at, freshness, reason, metrics
            ) VALUES (
                :resource_id, :scope_id, 'UNKNOWN', now(), 'MISSING',
                '{"codes": ["no_target"]}'::jsonb, '{}'::jsonb
            )
            """
        ),
        {"resource_id": resource_id, "scope_id": scope_id},
    )


def find_user(conn: Connection, user_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, display_name, enabled
            FROM users
            WHERE id = :id
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row is not None else None


def find_prom_target(conn: Connection, target_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT t.id, t.prom_id, t.scope_id, t.job, t.instance, t.enabled,
                   c.scrape_interval_seconds, c.query_endpoint,
                   m.id AS mapping_id
            FROM prom_targets t
            JOIN prom_clusters c ON c.id = t.prom_id
            LEFT JOIN prom_target_mappings m ON m.target_id = t.id
            WHERE t.id = :id AND t.deleted_at IS NULL
            """
            ),
            {"id": target_id},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row is not None else None


def insert_link(
    conn: Connection,
    *,
    link_id: UUID,
    scope_id: UUID,
    resource_id: UUID,
    prom_id: UUID,
    target_id: UUID,
    job: str,
    instance: str,
    scrape_interval_seconds: int,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO resource_targets (
                id, scope_id, resource_id, prom_id, target_id, job, instance,
                selector, critical, scrape_interval_seconds, enabled
            ) VALUES (
                :id, :scope_id, :resource_id, :prom_id, :target_id, :job, :instance,
                '{}'::jsonb, true, :interval, true
            )
            """
        ),
        {
            "id": link_id,
            "scope_id": scope_id,
            "resource_id": resource_id,
            "prom_id": prom_id,
            "target_id": target_id,
            "job": job,
            "instance": instance,
            "interval": scrape_interval_seconds,
        },
    )


def retire_links(conn: Connection, resource_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE resource_targets
            SET deleted_at = now(), enabled = false, updated_at = now(), version = version + 1
            WHERE resource_id = :resource_id AND deleted_at IS NULL
            """
        ),
        {"resource_id": resource_id},
    )


def update_resource(
    conn: Connection,
    *,
    resource_id: UUID,
    version: int,
    name: str,
    resource_type: str,
    ip: str | None,
    owner_id: UUID | None,
    environment: str,
    enabled: bool,
) -> int | None:
    row = conn.execute(
        text(
            """
            UPDATE resources
            SET name = :name,
                type = :type,
                ip = CAST(:ip AS inet),
                owner_id = :owner_id,
                environment = :environment,
                enabled = :enabled,
                version = version + 1,
                updated_at = now()
            WHERE id = :id AND version = :version AND deleted_at IS NULL
            RETURNING version
            """
        ),
        {
            "id": resource_id,
            "version": version,
            "name": name,
            "type": resource_type,
            "ip": ip,
            "owner_id": owner_id,
            "environment": environment,
            "enabled": enabled,
        },
    ).one_or_none()
    if row is None:
        return None
    return int(row[0])


def soft_delete_resource(conn: Connection, *, resource_id: UUID, version: int) -> int | None:
    row = conn.execute(
        text(
            """
            UPDATE resources
            SET deleted_at = now(), enabled = false, version = version + 1, updated_at = now()
            WHERE id = :id AND version = :version AND deleted_at IS NULL
            RETURNING version
            """
        ),
        {"id": resource_id, "version": version},
    ).one_or_none()
    if row is None:
        return None
    return int(row[0])


def lock_resource(conn: Connection, resource_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT r.id, r.scope_id, r.name, r.type, host(r.ip) AS ip, r.owner_id,
                   u.display_name AS owner_display_name, r.environment, r.enabled,
                   r.deleted_at, r.version,
                   h.status AS health_status, h.observed_at, h.metrics_observed_at,
                   h.freshness, h.reason, h.metrics, h.last_good_metrics,
                   h.active_source_evidence, h.refresh_error_code, h.projection_version
            FROM resources r
            JOIN resource_health h ON h.resource_id = r.id
            LEFT JOIN users u ON u.id = r.owner_id
            WHERE r.id = :id
            FOR UPDATE OF r, h
            """
            ),
            {"id": resource_id},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row is not None else None


def supersede_projection(conn: Connection, resource_id: UUID, *, code: str) -> int | None:
    """推进投影令牌并立即写成未知。保留 last_good，拒绝仍持旧令牌的刷新。"""
    row = conn.execute(
        text(
            """
            UPDATE resource_health
            SET projection_version = projection_version + 1,
                applied_version = projection_version + 1,
                status = 'UNKNOWN',
                observed_at = now(),
                metrics_observed_at = NULL,
                freshness = CASE
                    WHEN last_good_metrics <> '{}'::jsonb THEN 'STALE'
                    ELSE 'MISSING'
                END,
                reason = CAST(:reason AS jsonb),
                metrics = '{}'::jsonb,
                refresh_error_code = NULL
            WHERE resource_id = :id
            RETURNING projection_version
            """
        ),
        {"id": resource_id, "reason": _json({"codes": [code], "targets": []})},
    ).one_or_none()
    if row is None:
        return None
    return int(row[0])


def get_resource(conn: Connection, resource_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT r.id, r.scope_id, r.name, r.type, host(r.ip) AS ip, r.owner_id,
                   u.display_name AS owner_display_name, r.environment, r.enabled,
                   r.deleted_at, r.version,
                   h.status AS health_status, h.observed_at, h.metrics_observed_at,
                   h.freshness, h.reason, h.metrics, h.last_good_metrics,
                   h.active_source_evidence, h.refresh_error_code, h.projection_version
            FROM resources r
            LEFT JOIN resource_health h ON h.resource_id = r.id
            LEFT JOIN users u ON u.id = r.owner_id
            WHERE r.id = :id
            """
            ),
            {"id": resource_id},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row is not None else None


def list_targets(conn: Connection, resource_ids: list[UUID]) -> list[dict[str, Any]]:
    if not resource_ids:
        return []
    rows = conn.execute(
        text(
            """
            SELECT t.id, t.resource_id, t.prom_id, t.target_id, t.job, t.instance,
                   t.critical, t.enabled, t.scrape_interval_seconds,
                   c.query_endpoint, c.scrape_interval_seconds AS cluster_interval
            FROM resource_targets t
            JOIN prom_clusters c ON c.id = t.prom_id
            WHERE t.resource_id IN :ids AND t.deleted_at IS NULL
            ORDER BY t.critical DESC, t.created_at, t.id
            """
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": resource_ids},
    ).mappings()
    return [dict(row) for row in rows]


def list_resources(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    search: str | None,
    status: str | None,
    environment: str | None,
    sort: str,
    limit: int,
    offset: int,
    group_id: UUID | None = None,
) -> tuple[list[dict[str, Any]], int]:
    where, params = _filters(scope_ids, search, status, environment)
    if group_id is not None:
        where += (
            " AND r.id IN (SELECT m.resource_id FROM resource_group_members m"
            " JOIN resource_groups g ON g.id = m.group_id"
            " WHERE m.group_id = CAST(:group_id AS uuid) AND g.deleted_at IS NULL)"
        )
        params["group_id"] = group_id
    if sort == "name":
        order = "r.name ASC, r.id ASC"
    else:
        order = f"{_STATUS_RANK} ASC, r.name ASC, r.id ASC"
    count_sql = text(
        f"""
        SELECT count(*)
        {_RESOURCE_FROM}
        WHERE {where}
        """
    ).bindparams(bindparam("scope_ids", expanding=True))
    total = int(conn.execute(count_sql, params).scalar_one())
    page_sql = text(
        f"""
        SELECT r.id, r.scope_id, r.name, r.type, host(r.ip) AS ip, r.owner_id,
               u.display_name AS owner_display_name, r.environment, r.enabled,
               r.deleted_at, r.version,
               h.status AS health_status, h.observed_at, h.metrics_observed_at,
               h.freshness, h.reason, h.metrics, h.last_good_metrics,
               h.active_source_evidence, h.refresh_error_code, h.projection_version
        {_RESOURCE_FROM}
        WHERE {where}
        ORDER BY {order}
        LIMIT :limit OFFSET :offset
        """
    ).bindparams(bindparam("scope_ids", expanding=True))
    rows = conn.execute(page_sql, {**params, "limit": limit, "offset": offset}).mappings()
    return [dict(row) for row in rows], total


def ids_for_refresh(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    limit: int,
) -> list[UUID]:
    rows = conn.execute(
        text(
            f"""
            SELECT r.id
            {_RESOURCE_FROM}
            WHERE r.deleted_at IS NULL AND r.scope_id IN :scope_ids
            ORDER BY {_STATUS_RANK} ASC, r.name ASC, r.id ASC
            LIMIT :limit
            """
        ).bindparams(bindparam("scope_ids", expanding=True)),
        {"scope_ids": scope_ids, "limit": limit},
    ).scalars()
    return list(rows)


def schedule(conn: Connection, resource_id: UUID) -> dict[str, Any] | None:
    current = (
        conn.execute(
            text(
                """
            SELECT projection_version, last_good_metrics, active_source_evidence
            FROM resource_health
            WHERE resource_id = :id
            FOR UPDATE
            """
            ),
            {"id": resource_id},
        )
        .mappings()
        .one_or_none()
    )
    if current is None:
        return None
    token = int(current["projection_version"]) + 1
    updated = conn.execute(
        text(
            """
            UPDATE resource_health
            SET projection_version = :token
            WHERE resource_id = :id AND projection_version = :current
            RETURNING projection_version
            """
        ),
        {"id": resource_id, "token": token, "current": int(current["projection_version"])},
    ).one_or_none()
    if updated is None:
        return None
    return {
        "token": token,
        "last_good_metrics": current["last_good_metrics"] or {},
        "active_source_evidence": current["active_source_evidence"] or [],
    }


def commit_projection(
    conn: Connection,
    *,
    resource_id: UUID,
    token: int,
    status: str,
    freshness: str,
    reason: dict[str, Any],
    metrics: dict[str, Any],
    last_good_metrics: dict[str, Any],
    metrics_observed_at: datetime | None,
    refresh_error_code: str | None,
) -> bool:
    result = conn.execute(
        text(
            """
            UPDATE resource_health
            SET status = :status,
                observed_at = now(),
                metrics_observed_at = :metrics_observed_at,
                freshness = :freshness,
                reason = CAST(:reason AS jsonb),
                metrics = CAST(:metrics AS jsonb),
                last_good_metrics = CAST(:last_good AS jsonb),
                refresh_error_code = :refresh_error_code,
                applied_version = :token
            WHERE resource_id = :id
              AND projection_version = :token
              AND applied_version <> :token
            """
        ),
        {
            "id": resource_id,
            "token": token,
            "status": status,
            "freshness": freshness,
            "reason": _json(reason),
            "metrics": _json(metrics),
            "last_good": _json(last_good_metrics),
            "metrics_observed_at": metrics_observed_at,
            "refresh_error_code": refresh_error_code,
        },
    )
    return result.rowcount == 1


def db_now(conn: Connection) -> datetime:
    value = conn.execute(text("SELECT now()")).scalar_one()
    if not isinstance(value, datetime):
        raise RuntimeError("数据库没有返回时间")
    return value


def _filters(
    scope_ids: list[UUID],
    search: str | None,
    status: str | None,
    environment: str | None,
) -> tuple[str, dict[str, Any]]:
    clauses = ["r.deleted_at IS NULL", "r.scope_id IN :scope_ids"]
    params: dict[str, Any] = {"scope_ids": scope_ids}
    if search is not None:
        clauses.append(
            """
            (
                r.name ILIKE :search ESCAPE :escape
                OR r.type ILIKE :search ESCAPE :escape
                OR COALESCE(host(r.ip), '') ILIKE :search ESCAPE :escape
                OR COALESCE(u.display_name, '') ILIKE :search ESCAPE :escape
            )
            """
        )
        params["search"] = search
        params["escape"] = "\\"
    if status is not None:
        clauses.append(f"({_EFFECTIVE_STATUS}) = :status")
        params["status"] = status
    if environment is not None:
        clauses.append("r.environment = :environment")
        params["environment"] = environment
    return " AND ".join(clauses), params


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=_json_default)


def _json_default(value: Any) -> str:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)
