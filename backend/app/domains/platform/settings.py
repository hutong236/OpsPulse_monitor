"""系统配置（S8-01 / #32，FR-ADMIN-03）：单行聚合、行级版本 CAS、脱敏与影响预览。

- 设计 01 的 system_settings（key/value/updated_by/version）：只用 key='platform' 一个聚合，
  响应为 {settings, version}（设计 02 的 /admin/settings）。
- 保留策略只记录建议值、不生效（D10/DD-10 仍 Proposed）；指标过期周期是平台常量，只读说明。
- 禁止明文秘密：值只接受两个配置字段；渠道 credential_ref 只以掩码输出。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal
from app.domains.identity.repository import insert_audit
from app.domains.resource.repository import _EFFECTIVE_STATUS, _RESOURCE_FROM
from app.domains.resource.templates import STALE_SCRAPE_MULTIPLIER

PLATFORM_KEY = "platform"
LOW_HEALTH_THRESHOLD_DEFAULT = 0.8
RETENTION_DAYS_DEFAULT = 90
RETENTION_DAYS_MIN = 90
RETENTION_DAYS_MAX = 3650
MANAGE_PERMISSION = "settings.manage"

EVALUATION_NOTE = (
    f"指标超过 {STALE_SCRAPE_MULTIPLIER} 个采集周期未更新即视为过期，未知计入非健康；"
    "该周期当前为平台常量，未开放配置。"
)
RETENTION_NOTE = "保留策略仅记录建议值，未生效：保存不会删除任何数据，生效前需单独审批。"
RETENTION_STATUS = "PENDING_APPROVAL"
_SCOPES_BELOW_LIMIT = 20
_FIELDS = ("low_health_threshold", "retention_days")


@dataclass(frozen=True)
class PlatformSettings:
    low_health_threshold: float = LOW_HEALTH_THRESHOLD_DEFAULT
    retention_days: int = RETENTION_DAYS_DEFAULT

    def as_dict(self) -> dict[str, Any]:
        return {
            "low_health_threshold": self.low_health_threshold,
            "retention_days": self.retention_days,
        }


def validate_patch(patch: dict[str, Any]) -> dict[str, Any]:
    """接口层已做 schema 校验；这里兜底，防止非 HTTP 调用绕过（含任何密钥形态字段）。"""
    unknown = sorted(set(patch) - set(_FIELDS))
    if unknown:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": unknown[0], "reason": "unknown_field"}
        )
    threshold = patch.get("low_health_threshold")
    if threshold is not None and (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not 0 <= threshold <= 1
    ):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "low_health_threshold", "reason": "out_of_range"},
        )
    days = patch.get("retention_days")
    if days is not None and (
        isinstance(days, bool)
        or not isinstance(days, int)
        or not RETENTION_DAYS_MIN <= days <= RETENTION_DAYS_MAX
    ):
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "retention_days", "reason": "out_of_range"}
        )
    return {key: value for key, value in patch.items() if value is not None}


def load_settings(conn: Connection, *, lock: bool = False) -> tuple[PlatformSettings, int]:
    """行不存在时返回缺省值与 version 0（首次写入以 If-Match: 0 建立）。

    lock=True 时对已存在的行加排他锁，供写入路径串行化版本比较。
    """
    row = (
        conn.execute(
            text(
                "SELECT value, version FROM system_settings WHERE key = :key"
                + (" FOR UPDATE" if lock else "")
            ),
            {"key": PLATFORM_KEY},
        )
        .mappings()
        .first()
    )
    if row is None:
        return PlatformSettings(), 0
    value = row["value"]
    if isinstance(value, str):
        value = json.loads(value)
    return (
        PlatformSettings(
            low_health_threshold=float(value["low_health_threshold"]),
            retention_days=int(value["retention_days"]),
        ),
        int(row["version"]),
    )


def low_health_threshold(conn: Connection) -> float:
    return load_settings(conn)[0].low_health_threshold


def cas_settings(
    conn: Connection, *, expected_version: int, value: dict[str, Any], user_id: UUID
) -> int | None:
    """行级 CAS：命中返回新版本，版本不符返回 None。并发首次写入只有一方成功。"""
    row = conn.execute(
        text(
            """
            INSERT INTO system_settings (key, value, updated_by, version)
            VALUES (:key, CAST(:value AS jsonb), :user, 1)
            ON CONFLICT (key) DO UPDATE
                SET value = EXCLUDED.value,
                    updated_by = EXCLUDED.updated_by,
                    version = system_settings.version + 1
            WHERE system_settings.version = :expected
            RETURNING version
            """
        ),
        {
            "key": PLATFORM_KEY,
            "value": json.dumps(value),
            "user": user_id,
            "expected": expected_version,
        },
    ).first()
    return None if row is None else int(row[0])


def channel_secret_refs(conn: Connection) -> list[dict[str, Any]]:
    """渠道密钥引用只输出掩码（保留末 4 位），明文不出领域层。"""
    return [
        {
            "kind": row["kind"],
            "enabled": bool(row["enabled"]),
            "credential_ref_masked": mask_ref(row["credential_ref"]),
        }
        for row in conn.execute(
            text("SELECT kind, enabled, credential_ref FROM channels ORDER BY kind")
        ).mappings()
    ]


def mask_ref(ref: str | None) -> str | None:
    if not ref:
        return None
    return f"****{ref[-4:]}"


def settings_view(engine: Engine, caller: Principal, request_id: UUID) -> dict[str, Any]:
    require_manage(engine, caller, request_id, "settings.read")
    with engine.connect() as conn:
        current, version = load_settings(conn)
        secrets = channel_secret_refs(conn)
    return {
        "settings": current.as_dict(),
        "version": version,
        "evaluation": {"stale_after_cycles": STALE_SCRAPE_MULTIPLIER, "note": EVALUATION_NOTE},
        "retention": {
            "proposed_days": current.retention_days,
            "effective": False,
            "status": RETENTION_STATUS,
            "note": RETENTION_NOTE,
        },
        "channel_secrets": secrets,
    }


def update_settings(
    engine: Engine,
    caller: Principal,
    *,
    expected_version: int,
    patch: dict[str, Any],
    request_id: UUID,
) -> dict[str, Any]:
    """权限 → 版本 → 写入与审计同事务。保留建议值只记录，不派发任何清理任务。"""
    require_manage(engine, caller, request_id, "settings.update")
    changes = validate_patch(patch)
    with engine.begin() as conn:
        current, version = load_settings(conn, lock=True)
        if version != expected_version:
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": version})
        merged = replace(current, **changes).as_dict()
        saved = cas_settings(
            conn, expected_version=expected_version, value=merged, user_id=caller.user_id
        )
        if saved is None:
            # 并发首次写入竞态：本事务读到的 version 已过期（如双方都持 expected=0），
            # 按设计 02 409 须附真实最新版本，重读后再抛。
            _, actual = load_settings(conn)
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": actual})
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="settings.update",
            object_type="system_settings",
            object_id=None,
            request_id=request_id,
            result="SUCCESS",
            before=current.as_dict(),
            after=merged,
        )
    return settings_view(engine, caller, request_id)


def settings_impact(
    engine: Engine,
    caller: Principal,
    *,
    low_health_threshold: float | None,
    retention_days: int | None,
    request_id: UUID,
) -> dict[str, Any]:
    """只读影响预览：阈值会触发引导的范围、保留建议值触及的数据量。不写入、不删除。

    入参缺省时取当前配置值。
    """
    require_manage(engine, caller, request_id, "settings.impact")
    with engine.connect() as conn:
        current, _ = load_settings(conn)
        threshold = (
            current.low_health_threshold if low_health_threshold is None else low_health_threshold
        )
        days = current.retention_days if retention_days is None else retention_days
        now = conn.execute(text("SELECT now()")).scalar_one()
        cutoff = now - timedelta(days=days)
        rates = conn.execute(
            text(
                f"""
                WITH res AS (
                    SELECT r.scope_id, ({_EFFECTIVE_STATUS}) AS effective_status
                    {_RESOURCE_FROM}
                    WHERE r.deleted_at IS NULL
                )
                SELECT s.id AS scope_id, s.name AS scope_name,
                       count(*) FILTER (WHERE res.effective_status = 'NORMAL') AS healthy,
                       count(*) AS total
                FROM res
                JOIN scopes s ON s.id = res.scope_id AND s.kind <> 'QUARANTINE'
                GROUP BY s.id, s.name
                """
            )
        ).mappings()
        counted = [
            {
                "scope_id": row["scope_id"],
                "scope_name": row["scope_name"],
                "health_rate": (
                    None if row["total"] == 0 else round(int(row["healthy"]) / int(row["total"]), 4)
                ),
            }
            for row in rates
        ]
        retention = (
            conn.execute(
                text(
                    """
                SELECT
                    (SELECT count(*) FROM alert_events WHERE closed_at < :cutoff)
                        AS closed_events_older,
                    (SELECT count(*) FROM alert_events
                        WHERE closed_at IS NULL AND created_at < :cutoff)
                        AS active_events_in_range,
                    (SELECT count(*) FROM raw_alerts WHERE received_at < :cutoff)
                        AS raw_received_older
                """
                ),
                {"cutoff": cutoff},
            )
            .mappings()
            .one()
        )
    rated = [item for item in counted if item["health_rate"] is not None]
    below = sorted(
        (item for item in rated if item["health_rate"] < threshold),
        key=lambda item: (item["health_rate"], item["scope_name"]),
    )
    return {
        "low_health": {
            "threshold": threshold,
            "scope_total": len(counted),
            "scopes_below": below[:_SCOPES_BELOW_LIMIT],
        },
        "retention": {
            "proposed_days": days,
            "cutoff": cutoff,
            "closed_events_older": int(retention["closed_events_older"]),
            "raw_received_older": int(retention["raw_received_older"]),
            "active_events_in_range": int(retention["active_events_in_range"]),
            "effective": False,
        },
    }


def require_manage(engine: Engine, caller: Principal, request_id: UUID, action: str) -> None:
    if MANAGE_PERMISSION not in caller.global_permissions:
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=None,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="system_settings",
                object_id=None,
                request_id=request_id,
                result="DENIED",
                before=None,
                after={},
            )
        raise AppError(403, "FORBIDDEN")
