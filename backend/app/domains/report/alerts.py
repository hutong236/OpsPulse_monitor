"""报表统计、告警下钻与原始投递明细（S6-02）。

口径（PRD §5.4.8 / 设计 01 §4.1，D03 仍 Proposed，只实现候选口径）：
- 今日新增按事件 created_at 计数，含人工与已关闭；关闭吞吐按 closed_at，可含历史。
- 同批完成率 = 窗口内创建且 closed_at≤as_of ÷ 窗口内创建数；与吞吐分离，禁止互除。
- 投递压缩率按 raw.received_at 归日 = 1 − bucket=NEW_EVENT ÷ firing 持久化条数；
  人工事件与 RESOLVED 投递不参与；分母 0 返回 null。
- 窗口内存在 PENDING/DEAD_LETTER 时 settled=false，比例标注暂定，不把未处理当已压缩。
- 隔离/未绑定 raw 的 receipt_scope_id 为隔离范围，业务范围结果天然排除。
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit

_MAX_WINDOW_DAYS = 31
_METRICS = frozenset({"created", "closed", "cohort_closed"})
_RAW_BUCKETS = (
    "PENDING",
    "NEW_EVENT",
    "MERGED",
    "STALE",
    "CLOSED_ACTIVE",
    "RESOLVED",
    "DEAD_LETTER",
    "TEST",
    "QUARANTINE",
)
_SECRET_PARTS = ("token", "password", "secret", "authorization", "cookie")

_CARDS_SQL = text(
    """
    WITH e AS (
        SELECT id, created_at, closed_at, created_severity, lifecycle_status,
               source_type, resource_id, title, current_severity, severity_rank
        FROM alert_events WHERE scope_id = CAST(:scope AS uuid)
    ), r AS (
        SELECT bucket FROM raw_alerts
        WHERE receipt_scope_id = CAST(:scope AS uuid)
          AND source_status = 'FIRING'
          AND bucket <> 'TEST'
          AND received_at >= CAST(:start AS timestamptz)
          AND received_at < CAST(:end AS timestamptz)
    )
    SELECT now() AS as_of,
        (SELECT count(*) FROM e
            WHERE created_at >= CAST(:start AS timestamptz)
              AND created_at < CAST(:end AS timestamptz)) AS created_count,
        (SELECT count(*) FROM e
            WHERE closed_at >= CAST(:start AS timestamptz)
              AND closed_at < CAST(:end AS timestamptz)) AS closed_throughput,
        (SELECT count(*) FROM e
            WHERE created_at >= CAST(:start AS timestamptz)
              AND created_at < CAST(:end AS timestamptz)
              AND closed_at IS NOT NULL
              AND closed_at <= now()) AS cohort_closed,
        (SELECT count(*) FROM r) AS raw_firing_count,
        (SELECT count(*) FROM r WHERE bucket = 'NEW_EVENT') AS new_event_raw_count,
        (SELECT count(*) FROM r WHERE bucket = 'PENDING') AS bucket_pending,
        (SELECT count(*) FROM r WHERE bucket = 'DEAD_LETTER') AS bucket_dead_letter,
        (SELECT count(*) FROM r WHERE bucket = 'MERGED') AS bucket_merged,
        (SELECT count(*) FROM r WHERE bucket = 'STALE') AS bucket_stale,
        (SELECT count(*) FROM r WHERE bucket = 'CLOSED_ACTIVE') AS bucket_closed_active,
        (SELECT count(*) FROM r WHERE bucket = 'RESOLVED') AS bucket_resolved
    """
)

_DRILL_SQL = {
    "created": """
        SELECT id, title, current_severity, created_severity, lifecycle_status,
               source_type, resource_id, created_at, closed_at
        FROM alert_events
        WHERE scope_id = CAST(:scope AS uuid)
          AND created_at >= CAST(:start AS timestamptz)
          AND created_at < CAST(:end AS timestamptz)
          {extra}
    """,
    "closed": """
        SELECT id, title, current_severity, created_severity, lifecycle_status,
               source_type, resource_id, created_at, closed_at
        FROM alert_events
        WHERE scope_id = CAST(:scope AS uuid)
          AND closed_at >= CAST(:start AS timestamptz)
          AND closed_at < CAST(:end AS timestamptz)
          {extra}
    """,
    "cohort_closed": """
        SELECT id, title, current_severity, created_severity, lifecycle_status,
               source_type, resource_id, created_at, closed_at
        FROM alert_events
        WHERE scope_id = CAST(:scope AS uuid)
          AND created_at >= CAST(:start AS timestamptz)
          AND created_at < CAST(:end AS timestamptz)
          AND closed_at IS NOT NULL
          AND closed_at <= now()
          {extra}
    """,
}

_RAW_LIST_SQL = text(
    """
    SELECT id, received_at, source_key, identity_key, source_status, severity,
           bucket, event_id, processed_at
    FROM raw_alerts
    WHERE receipt_scope_id = CAST(:scope AS uuid)
      AND received_at >= CAST(:start AS timestamptz)
      AND received_at < CAST(:end AS timestamptz)
      AND (CAST(:bucket AS text) IS NULL OR bucket = CAST(:bucket AS text))
      AND (CAST(:cursor_at AS timestamptz) IS NULL OR received_at < CAST(:cursor_at AS timestamptz)
           OR (received_at = CAST(:cursor_at AS timestamptz) AND id < CAST(:cursor_id AS uuid)))
    ORDER BY received_at DESC, id DESC
    LIMIT CAST(:limit AS int)
    """
)


def alerts_report(
    engine: Engine,
    settings: Any,
    caller: Principal,
    *,
    scope_id: UUID,
    start: datetime,
    end: datetime,
    severity: str | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, scope_id, request_id, "report.alerts", "report.read")
    _validate_window(start, end)
    severity = _severity(severity)
    self_tz = settings.business_tz
    with engine.connect() as conn:
        row = (
            conn.execute(_CARDS_SQL, {"scope": scope_id, "start": start, "end": end})
            .mappings()
            .one()
        )
        as_of = row["as_of"]
        # severity 过滤按对象各自列应用：事件按 created_severity，raw 按接收快照级别。
        if severity is not None:
            created, closed, cohort = _filtered_event_counts(conn, scope_id, start, end, severity)
            firing, new_event, buckets = _filtered_raw_counts(conn, scope_id, start, end, severity)
        else:
            created = int(row["created_count"])
            closed = int(row["closed_throughput"])
            cohort = int(row["cohort_closed"])
            firing = int(row["raw_firing_count"])
            new_event = int(row["new_event_raw_count"])
            buckets = {
                key: int(row[field])
                for key, field in (
                    ("pending", "bucket_pending"),
                    ("dead_letter", "bucket_dead_letter"),
                    ("merged", "bucket_merged"),
                    ("stale", "bucket_stale"),
                    ("closed_active", "bucket_closed_active"),
                    ("resolved", "bucket_resolved"),
                )
            }
    settled = buckets["pending"] == 0 and buckets["dead_letter"] == 0
    return {
        "as_of": as_of,
        "business_timezone": self_tz,
        "scope_id": scope_id,
        "start": start,
        "end": end,
        "created_count": created,
        "closed_throughput": closed,
        "cohort_closed": cohort,
        "completion_rate": _ratio(cohort, created),
        "raw_firing_count": firing,
        "new_event_raw_count": new_event,
        "compression_rate": _ratio(firing - new_event, firing),
        "settled": settled,
        "buckets": buckets,
    }


def alerts_drilldown(
    engine: Engine,
    settings: Any,
    caller: Principal,
    *,
    scope_id: UUID,
    start: datetime,
    end: datetime,
    metric: str,
    severity: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    # 下钻需 report.read 与 alert.read 成对同时成立（设计 02 §3）。
    _require(engine, caller, scope_id, request_id, "report.drilldown", "report.read")
    if not allows(caller, "alert.read", scope_id):
        _deny(engine, caller, request_id, "report.drilldown", "alert_event")
    if metric not in _METRICS:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "metric", "reason": "invalid"})
    _validate_window(start, end)
    severity = _severity(severity)
    extra = "AND created_severity = CAST(:severity AS text)" if severity else ""
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        params: dict[str, Any] = {
            "scope": scope_id,
            "start": start,
            "end": end,
            "severity": severity,
            "limit": page_size,
            "offset": offset,
        }
        rows = conn.execute(
            text(f"SELECT count(*) FROM ({_DRILL_SQL[metric].format(extra=extra)}) sub"),
            params,
        ).scalar_one()
        items = conn.execute(
            text(
                _DRILL_SQL[metric].format(extra=extra)
                + """
                ORDER BY severity_rank ASC, created_at DESC, id ASC
                LIMIT CAST(:limit AS int) OFFSET CAST(:offset AS int)"""
            ),
            params,
        ).mappings()
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    return {
        "items": [_alert_item(row, caller, scope_id) for row in items],
        "total": int(rows),
        "page": page,
        "page_size": page_size,
        "business_timezone": settings.business_tz,
        "as_of": as_of,
    }


def raw_deliveries(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    start: datetime,
    end: datetime,
    bucket: str | None,
    cursor: str | None,
    limit: int,
    request_id: UUID,
) -> dict[str, Any]:
    # 全局 raw.read 且叠加 report.read(scope)：管理员看原始条目，范围仍受鉴权。
    if "raw.read" not in caller.global_permissions:
        _deny(engine, caller, request_id, "report.raw_deliveries", "raw_alert")
    _require(engine, caller, scope_id, request_id, "report.raw_deliveries", "report.read")
    _validate_window(start, end)
    if bucket is not None and bucket not in _RAW_BUCKETS:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "bucket", "reason": "invalid"})
    cursor_at, cursor_id = _decode_cursor(cursor)
    with engine.connect() as conn:
        rows = conn.execute(
            _RAW_LIST_SQL,
            {
                "scope": scope_id,
                "start": start,
                "end": end,
                "bucket": bucket,
                "cursor_at": cursor_at,
                "cursor_id": cursor_id,
                "limit": limit + 1,
            },
        ).mappings()
        materialized = [dict(row) for row in rows]
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    next_cursor = None
    if len(materialized) > limit:
        materialized = materialized[:limit]
        last = materialized[-1]
        next_cursor = _encode_cursor(last["received_at"], last["id"])
    return {
        "items": [_raw_item(row) for row in materialized],
        "cursor": next_cursor,
        "as_of": as_of,
    }


def _filtered_event_counts(
    conn: Connection, scope_id: UUID, start: datetime, end: datetime, severity: str
) -> tuple[int, int, int]:
    row = (
        conn.execute(
            text(
                """
            SELECT
                count(*) FILTER (WHERE created_at >= :start AND created_at < :end)
                    AS created_count,
                count(*) FILTER (WHERE closed_at >= :start AND closed_at < :end)
                    AS closed_throughput,
                count(*) FILTER (WHERE created_at >= :start AND created_at < :end
                    AND closed_at IS NOT NULL AND closed_at <= now()) AS cohort_closed
            FROM alert_events
            WHERE scope_id = CAST(:scope AS uuid) AND created_severity = :severity
            """
            ),
            {"scope": scope_id, "start": start, "end": end, "severity": severity},
        )
        .mappings()
        .one()
    )
    return int(row["created_count"]), int(row["closed_throughput"]), int(row["cohort_closed"])


def _filtered_raw_counts(
    conn: Connection, scope_id: UUID, start: datetime, end: datetime, severity: str
) -> tuple[int, int, dict[str, int]]:
    buckets = {
        key.lower(): int(
            conn.execute(
                text(
                    """
                    SELECT count(*) FROM raw_alerts
                    WHERE receipt_scope_id = CAST(:scope AS uuid)
                      AND source_status = 'FIRING'
                      AND bucket <> 'TEST'
                      AND severity = :severity
                      AND received_at >= :start AND received_at < :end
                      AND bucket = :bucket
                    """
                ),
                {
                    "scope": scope_id,
                    "severity": severity,
                    "start": start,
                    "end": end,
                    "bucket": key,
                },
            ).scalar_one()
        )
        for key in (
            "PENDING",
            "NEW_EVENT",
            "MERGED",
            "STALE",
            "CLOSED_ACTIVE",
            "RESOLVED",
            "DEAD_LETTER",
        )
    }
    new_event = buckets.pop("new_event")
    firing = sum(buckets.values()) + new_event
    return firing, new_event, buckets


def _require(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    request_id: UUID,
    action: str,
    permission: str,
) -> None:
    if not allows(caller, permission, scope_id):
        _deny(engine, caller, request_id, action, "report")


def _deny(
    engine: Engine, caller: Principal, request_id: UUID, action: str, object_type: str
) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type=object_type,
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")


def _validate_window(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "start", "reason": "timezone"})
    if end <= start:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "end", "reason": "range"})
    if end - start > timedelta(days=_MAX_WINDOW_DAYS):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "end", "reason": "budget"})


def _severity(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value not in ("P1", "P2", "P3", "P4"):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "severity", "reason": "invalid"})
    return value


def _ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _alert_item(row: Any, caller: Principal, scope_id: UUID) -> dict[str, Any]:
    item = dict(row)
    # 与告警列表 _visible 同口径：人工事件在无 resource.read 时隐藏资源字段。
    if item["source_type"] == "MANUAL" and not allows(caller, "resource.read", scope_id):
        item["resource_id"] = None
    return {
        "id": item["id"],
        "title": item["title"],
        "severity": item["current_severity"],
        "created_severity": item["created_severity"],
        "lifecycle_status": item["lifecycle_status"],
        "resource_id": item["resource_id"],
        "created_at": item["created_at"],
        "closed_at": item["closed_at"],
    }


def _raw_item(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    # 不外泄 labels/annotations：原始明细仅暴露对账所需字段。
    return {
        "id": item["id"],
        "received_at": item["received_at"],
        "source_key": item["source_key"],
        "identity_key": item["identity_key"],
        "source_status": item["source_status"],
        "severity": item["severity"],
        "bucket": item["bucket"],
        "event_id": item["event_id"],
        "processed_at": item["processed_at"],
    }


def _encode_cursor(received_at: datetime, raw_id: UUID) -> str:
    payload = f"{received_at.isoformat()}|{raw_id}"
    return base64.urlsafe_b64encode(payload.encode()).decode()


def _decode_cursor(cursor: str | None) -> tuple[datetime | None, UUID | None]:
    if cursor is None or cursor == "":
        return None, None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        at_text, id_text = raw.rsplit("|", 1)
        return datetime.fromisoformat(at_text), UUID(id_text)
    except (ValueError, UnicodeDecodeError) as exc:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "cursor", "reason": "invalid"}
        ) from exc
