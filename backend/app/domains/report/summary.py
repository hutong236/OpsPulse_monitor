"""工作台摘要。同一 scope 同一快照；卡片与列表共用谓词（设计 01 §4.1、02 §4）。

- 卡片计数为单语句聚合，now() 取语句起点作为 as_of，保证快照一致。
- 活动口径 FIRING/PROCESSING；待归档=RECOVERED；残留=CLOSED 且存在活动成员。
- 静默判定复用 notification.windows 的读取时评估（候选口径，见 windows.muted_match）。
- 资源健康复用 resource.repository 的有效状态 SQL：未知计入非健康，无资源返回 null。
- 低健康引导（FR-DASH-08）：阈值取自系统配置，健康率严格低于阈值时触发；无资源不引导。
- D03/D04/DD-08 仍 Proposed：此处只实现候选口径，不改变健康投影与事件状态。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.notification.windows import muted_match
from app.domains.platform import settings as platform_settings
from app.domains.resource.repository import _EFFECTIVE_STATUS, _RESOURCE_FROM, _STATUS_RANK

_RISK_LIMIT = 5
_LATEST_LIMIT = 10
_TREND_DAYS = 7

_CARDS_SQL = text(
    f"""
    WITH res AS (
        SELECT r.id, ({_EFFECTIVE_STATUS}) AS effective_status
        {_RESOURCE_FROM}
        WHERE r.deleted_at IS NULL AND r.scope_id = CAST(:scope AS uuid)
    )
    SELECT now() AS as_of,
        (SELECT count(*) FROM res) AS resource_total,
        (SELECT count(*) FROM res WHERE effective_status = 'NORMAL') AS healthy_total,
        (SELECT count(*) FROM alert_events e
            WHERE e.scope_id = CAST(:scope AS uuid)
              AND e.lifecycle_status IN ('FIRING','PROCESSING')) AS active_total,
        (SELECT count(*) FROM alert_events e
            WHERE e.scope_id = CAST(:scope AS uuid)
              AND e.lifecycle_status IN ('FIRING','PROCESSING')
              AND {muted_match()}) AS muted_active,
        (SELECT count(*) FROM alert_events e
            WHERE e.scope_id = CAST(:scope AS uuid)
              AND e.lifecycle_status = 'RECOVERED') AS pending_archive,
        (SELECT count(*) FROM alert_events e
            WHERE e.scope_id = CAST(:scope AS uuid)
              AND e.lifecycle_status = 'CLOSED'
              AND EXISTS (
                  SELECT 1 FROM alert_event_members m
                  WHERE m.event_id = e.id AND m.source_state = 'ACTIVE'
              )) AS closed_source_active,
        (SELECT avg(extract(epoch FROM (e.claimed_at - e.created_at)))
            FROM alert_events e
            WHERE e.scope_id = CAST(:scope AS uuid)
              AND e.claimed_at IS NOT NULL
              AND e.claimed_at >= (
                    (((now() AT TIME ZONE CAST(:tz AS text))::date
                      - (CAST(:resp_days AS int) - 1))::timestamp)
                    AT TIME ZONE CAST(:tz AS text)
              )
              AND e.claimed_at < (
                    (((now() AT TIME ZONE CAST(:tz AS text))::date + 1)::timestamp)
                    AT TIME ZONE CAST(:tz AS text)
              )) AS avg_response_seconds
    """
)

_TREND_SQL = text(
    """
    SELECT to_char((e.created_at AT TIME ZONE CAST(:tz AS text))::date, 'YYYY-MM-DD') AS day,
           count(*) AS created
    FROM alert_events e
    WHERE e.scope_id = CAST(:scope AS uuid)
      AND e.created_at >= (
            ((now() AT TIME ZONE CAST(:tz AS text))::date - CAST(:days AS int))::timestamp
            AT TIME ZONE CAST(:tz AS text)
      )
    GROUP BY 1
    """
)

_RISK_SQL = text(
    f"""
    SELECT r.id AS resource_id, r.name,
        ({_EFFECTIVE_STATUS}) AS effective_status,
        (SELECT count(*) FROM alert_events e
            WHERE e.resource_id = r.id AND e.scope_id = r.scope_id
              AND e.lifecycle_status IN ('FIRING','PROCESSING')) AS active_alerts
    {_RESOURCE_FROM}
    WHERE r.deleted_at IS NULL
      AND r.scope_id = CAST(:scope AS uuid)
      AND ({_EFFECTIVE_STATUS}) IN ('CRITICAL','WARNING')
    ORDER BY {_STATUS_RANK} ASC, active_alerts DESC, r.name ASC, r.id ASC
    LIMIT CAST(:limit AS int)
    """
)

_LATEST_SQL = text(
    """
    SELECT e.id, e.title, e.current_severity, e.created_severity, e.lifecycle_status,
           e.source_type, e.resource_id, r.name AS resource_name, e.created_at
    FROM alert_events e
    LEFT JOIN resources r ON r.id = e.resource_id
    WHERE e.scope_id = CAST(:scope AS uuid)
    ORDER BY e.severity_rank ASC, e.created_at DESC, e.id ASC
    LIMIT CAST(:limit AS int)
    """
).bindparams(bindparam("limit"))


def dashboard_summary(
    engine: Engine,
    settings: Any,
    caller: Principal,
    *,
    scope_id: UUID,
    request_id: UUID,
    response_days: int = 7,
) -> dict[str, Any]:
    granted = [scope for permission, scope in caller.grant_pairs if permission == "dashboard.read"]
    if scope_id not in granted:
        _deny(engine, caller, request_id)
    if not 1 <= response_days <= 31:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "days", "reason": "out_of_range"})
    with engine.connect() as conn:
        cards = (
            conn.execute(
                _CARDS_SQL,
                {"scope": scope_id, "tz": settings.business_tz, "resp_days": response_days},
            )
            .mappings()
            .one()
        )
        trend_rows = conn.execute(
            _TREND_SQL, {"scope": scope_id, "tz": settings.business_tz, "days": _TREND_DAYS - 1}
        ).all()
        risk_rows = conn.execute(_RISK_SQL, {"scope": scope_id, "limit": _RISK_LIMIT}).mappings()
        latest_rows = conn.execute(
            _LATEST_SQL, {"scope": scope_id, "limit": _LATEST_LIMIT}
        ).mappings()
        # FR-DASH-08：阈值取自系统配置（主键点查），与卡片同一连接快照。
        threshold = platform_settings.low_health_threshold(conn)
    total = int(cards["resource_total"])
    healthy = int(cards["healthy_total"])
    muted_active = int(cards["muted_active"])
    active_total = int(cards["active_total"])
    health_rate = None if total == 0 else round(healthy / total, 4)
    return {
        "as_of": cards["as_of"],
        "business_timezone": settings.business_tz,
        "resource_total": total,
        "health_rate": health_rate,
        "low_health": (
            None
            if health_rate is None
            else {"threshold": threshold, "triggered": health_rate < threshold}
        ),
        "active_total": active_total,
        "muted_active": muted_active,
        "actionable_active": active_total - muted_active,
        "pending_archive": int(cards["pending_archive"]),
        "closed_source_active": int(cards["closed_source_active"]),
        "avg_response_seconds": (
            None
            if cards["avg_response_seconds"] is None
            else round(float(cards["avg_response_seconds"]), 1)
        ),
        "avg_response_window_days": response_days,
        "trend_7d": _trend(trend_rows, settings.business_tz),
        "risk_objects": [
            {
                "resource_id": row["resource_id"],
                "name": row["name"],
                "effective_status": row["effective_status"],
                "active_alerts": int(row["active_alerts"]),
            }
            for row in risk_rows
        ],
        "latest_alerts": [
            {
                "id": row["id"],
                "title": row["title"],
                "severity": row["current_severity"],
                "created_severity": row["created_severity"],
                "lifecycle_status": row["lifecycle_status"],
                "resource_id": row["resource_id"],
                "resource_name": row["resource_name"],
                "created_at": row["created_at"],
            }
            for row in (_visible(row, caller, scope_id) for row in latest_rows)
        ],
    }


def _trend(rows: list[Any], timezone_name: str) -> list[dict[str, Any]]:
    counted = {row.day: int(row.created) for row in rows}
    latest_day = datetime.now(ZoneInfo(timezone_name)).date()
    days = [latest_day - timedelta(days=offset) for offset in range(_TREND_DAYS - 1, -1, -1)]
    return [{"date": day.isoformat(), "created": counted.get(day.isoformat(), 0)} for day in days]


def _visible(row: Any, caller: Principal, scope_id: UUID) -> dict[str, Any]:
    item = dict(row)
    if item["source_type"] == "MANUAL" and not allows(caller, "resource.read", scope_id):
        item["resource_id"] = None
        item["resource_name"] = None
    return item


def _deny(engine: Engine, caller: Principal, request_id: UUID) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="dashboard.summary",
            object_type="dashboard",
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")
