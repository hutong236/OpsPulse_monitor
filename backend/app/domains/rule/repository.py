"""规则表访问。草稿不更新 desired_version_id 或 applied_version_id。"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection

_RULE_COLUMNS = """
    r.id, r.scope_id, r.stable_alertname, r.name, r.enabled_desired,
    r.latest_version, r.draft_version_id, r.desired_version_id, r.applied_version_id,
    r.version, r.created_at, r.updated_at,
    v.number AS version_number, v.mode, v.metric, v.operator, v.threshold, v.expr,
    v.for_seconds, v.severity, v.labels, v.annotations, v.aggregation_label, v.enabled,
    v.resource_ids, v.target_prom_ids, v.content_hash, v.author_id, v.conditions,
    v.created_at AS version_created_at
"""


def insert_rule(
    conn: Connection,
    *,
    rule_id: UUID,
    scope_id: UUID,
    stable_alertname: str,
    name: str,
    enabled: bool,
    draft_version_id: UUID,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO rules (
                id, scope_id, stable_alertname, name, enabled_desired,
                latest_version, draft_version_id, version
            ) VALUES (
                :id, :scope_id, :stable_alertname, :name, :enabled,
                1, :draft_version_id, 1
            )
            """
        ),
        {
            "id": rule_id,
            "scope_id": scope_id,
            "stable_alertname": stable_alertname,
            "name": name,
            "enabled": enabled,
            "draft_version_id": draft_version_id,
        },
    )


def insert_version(conn: Connection, row: dict[str, Any]) -> None:
    conn.execute(
        text(
            """
            INSERT INTO rule_versions (
                id, rule_id, scope_id, number, name, mode, metric, operator, threshold,
                conditions,
                expr, for_seconds, severity, labels, annotations, aggregation_label,
                enabled, resource_ids, target_prom_ids, content_hash, author_id
            ) VALUES (
                :id, :rule_id, :scope_id, :number, :name, :mode, :metric, :operator,
                :threshold, CAST(:conditions AS jsonb), :expr, :for_seconds, :severity,
                CAST(:labels AS jsonb), CAST(:annotations AS jsonb), :aggregation_label,
                :enabled, CAST(:resource_ids AS jsonb), CAST(:target_prom_ids AS jsonb),
                :content_hash, :author_id
            )
            """
        ),
        {
            **row,
            # conditions 由调用方传 list（CompiledDraft.conditions 为 json 字符串时
            # 先解码）；此处与 labels/annotations 同法单次序列化。
            "conditions": json.dumps(row["conditions"], ensure_ascii=False)
            if isinstance(row.get("conditions"), (list, dict))
            else None,
            "labels": json.dumps(row["labels"], ensure_ascii=False, sort_keys=True),
            "annotations": json.dumps(row["annotations"], ensure_ascii=False, sort_keys=True),
            "resource_ids": json.dumps(row["resource_ids"]),
            "target_prom_ids": json.dumps(row["target_prom_ids"]),
        },
    )


def update_draft(
    conn: Connection,
    *,
    rule_id: UUID,
    expected_version: int,
    name: str,
    enabled: bool,
    latest_version: int,
    draft_version_id: UUID,
) -> int | None:
    updated = conn.execute(
        text(
            """
            UPDATE rules
            SET name = :name,
                enabled_desired = :enabled,
                latest_version = :latest_version,
                draft_version_id = :draft_version_id,
                version = version + 1,
                updated_at = clock_timestamp()
            WHERE id = :id AND version = :expected
            RETURNING version
            """
        ),
        {
            "id": rule_id,
            "expected": expected_version,
            "name": name,
            "enabled": enabled,
            "latest_version": latest_version,
            "draft_version_id": draft_version_id,
        },
    ).scalar_one_or_none()
    if updated is None:
        return None
    return int(updated)


def replace_targets(
    conn: Connection,
    *,
    rule_id: UUID,
    scope_id: UUID,
    prom_ids: list[UUID],
) -> int:
    blocked = conn.execute(
        text(
            """
            SELECT count(*)
            FROM rule_targets
            WHERE rule_id = :rule_id
              AND prom_id NOT IN :prom_ids
              AND (desired_version_id IS NOT NULL OR applied_version_id IS NOT NULL)
            """
        ).bindparams(bindparam("prom_ids", expanding=True)),
        {"rule_id": rule_id, "prom_ids": prom_ids},
    ).scalar_one()
    if int(blocked) > 0:
        return int(blocked)
    conn.execute(
        text(
            """
            DELETE FROM rule_targets
            WHERE rule_id = :rule_id
              AND prom_id NOT IN :prom_ids
              AND desired_version_id IS NULL
              AND applied_version_id IS NULL
            """
        ).bindparams(bindparam("prom_ids", expanding=True)),
        {"rule_id": rule_id, "prom_ids": prom_ids},
    )
    for prom_id in prom_ids:
        conn.execute(
            text(
                """
                INSERT INTO rule_targets (
                    rule_id, prom_id, scope_id, desired_version_id, applied_version_id
                ) VALUES (
                    :rule_id, :prom_id, :scope_id, NULL, NULL
                )
                ON CONFLICT (rule_id, prom_id) DO NOTHING
                """
            ),
            {"rule_id": rule_id, "prom_id": prom_id, "scope_id": scope_id},
        )
    return 0


def lock_rule(conn: Connection, rule_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                f"""
            SELECT {_RULE_COLUMNS}
            FROM rules r
            JOIN rule_versions v ON v.id = r.draft_version_id AND v.rule_id = r.id
            WHERE r.id = :id
            FOR UPDATE OF r
            """
            ),
            {"id": rule_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def get_rule(conn: Connection, rule_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                f"""
            SELECT {_RULE_COLUMNS}
            FROM rules r
            JOIN rule_versions v ON v.id = r.draft_version_id AND v.rule_id = r.id
            WHERE r.id = :id
            """
            ),
            {"id": rule_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_rules(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    enabled: bool | None,
    like: str | None,
    limit: int,
    offset: int,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        text(
            f"""
            SELECT {_RULE_COLUMNS}
            FROM rules r
            JOIN rule_versions v ON v.id = r.draft_version_id AND v.rule_id = r.id
            WHERE r.scope_id IN :scope_ids
              AND (
                CAST(:enabled AS boolean) IS NULL
                OR r.enabled_desired = CAST(:enabled AS boolean)
              )
              AND (
                CAST(:like AS text) IS NULL
                OR r.name ILIKE CAST(:like AS text) ESCAPE :escape
              )
            ORDER BY r.name ASC, r.id ASC
            LIMIT :limit OFFSET :offset
            """
        ).bindparams(bindparam("scope_ids", expanding=True)),
        {
            "scope_ids": scope_ids,
            "enabled": enabled,
            "like": like,
            "escape": "\\",
            "limit": limit,
            "offset": offset,
        },
    ).mappings()
    return [dict(row) for row in rows]


def count_rules(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    enabled: bool | None,
    like: str | None,
) -> int:
    value = conn.execute(
        text(
            """
            SELECT count(*)
            FROM rules r
            WHERE r.scope_id IN :scope_ids
              AND (
                CAST(:enabled AS boolean) IS NULL
                OR r.enabled_desired = CAST(:enabled AS boolean)
              )
              AND (
                CAST(:like AS text) IS NULL
                OR r.name ILIKE CAST(:like AS text) ESCAPE :escape
              )
            """
        ).bindparams(bindparam("scope_ids", expanding=True)),
        {"scope_ids": scope_ids, "enabled": enabled, "like": like, "escape": "\\"},
    ).scalar_one()
    return int(value)


def list_targets(conn: Connection, rule_ids: list[UUID]) -> list[dict[str, Any]]:
    if not rule_ids:
        return []
    rows = conn.execute(
        text(
            """
            SELECT rule_id, prom_id, desired_version_id, applied_version_id
            FROM rule_targets
            WHERE rule_id IN :rule_ids
            ORDER BY prom_id ASC
            """
        ).bindparams(bindparam("rule_ids", expanding=True)),
        {"rule_ids": rule_ids},
    ).mappings()
    return [dict(row) for row in rows]


def list_versions(
    conn: Connection,
    *,
    rule_id: UUID,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    total = conn.execute(
        text("SELECT count(*) FROM rule_versions WHERE rule_id = :rule_id"),
        {"rule_id": rule_id},
    ).scalar_one()
    rows = conn.execute(
        text(
            """
            SELECT *
            FROM rule_versions
            WHERE rule_id = :rule_id
            ORDER BY number DESC, id ASC
            LIMIT :limit OFFSET :offset
            """
        ),
        {"rule_id": rule_id, "limit": limit, "offset": offset},
    ).mappings()
    return [dict(row) for row in rows], int(total)


def get_version(conn: Connection, rule_id: UUID, version_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT *
            FROM rule_versions
            WHERE rule_id = :rule_id AND id = :version_id
            """
            ),
            {"rule_id": rule_id, "version_id": version_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def existing_resources(conn: Connection, scope_id: UUID, resource_ids: list[UUID]) -> set[UUID]:
    if not resource_ids:
        return set()
    rows = conn.execute(
        text(
            """
            SELECT id
            FROM resources
            WHERE scope_id = :scope_id
              AND deleted_at IS NULL
              AND id IN :resource_ids
            """
        ).bindparams(bindparam("resource_ids", expanding=True)),
        {"scope_id": scope_id, "resource_ids": resource_ids},
    ).scalars()
    return set(rows)


def load_proms(conn: Connection, scope_id: UUID, prom_ids: list[UUID]) -> list[dict[str, Any]]:
    rows = conn.execute(
        text(
            """
            SELECT p.id, p.query_endpoint, p.config_epoch, p.status
            FROM prom_clusters p
            JOIN integration_scopes s
              ON s.prom_id = p.id AND s.scope_id = :scope_id AND s.kind = 'prometheus'
            WHERE p.id IN :prom_ids
            ORDER BY p.id ASC
            """
        ).bindparams(bindparam("prom_ids", expanding=True)),
        {"scope_id": scope_id, "prom_ids": prom_ids},
    ).mappings()
    return [dict(row) for row in rows]


def load_pairs(
    conn: Connection,
    scope_id: UUID,
    resource_ids: list[UUID],
    prom_ids: list[UUID],
) -> list[dict[str, Any]]:
    if not resource_ids:
        return []
    rows = conn.execute(
        text(
            """
            SELECT r.id AS resource_id, rt.prom_id, rt.job, rt.instance
            FROM resources r
            JOIN resource_targets rt
              ON rt.resource_id = r.id
             AND rt.scope_id = r.scope_id
             AND rt.deleted_at IS NULL
             AND rt.enabled
            WHERE r.scope_id = :scope_id
              AND r.deleted_at IS NULL
              AND r.id IN :resource_ids
              AND rt.prom_id IN :prom_ids
            ORDER BY rt.job ASC, rt.instance ASC, r.id ASC
            """
        ).bindparams(
            bindparam("resource_ids", expanding=True),
            bindparam("prom_ids", expanding=True),
        ),
        {"scope_id": scope_id, "resource_ids": resource_ids, "prom_ids": prom_ids},
    ).mappings()
    return [dict(row) for row in rows]
