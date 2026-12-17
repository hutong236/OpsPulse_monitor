"""受控指标模板与查询预算。调用方不能提交 PromQL。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.failures import AppError

METRICS = frozenset({"cpu", "memory", "up"})
MAX_RANGE_SECONDS = 3600
MIN_STEP_SECONDS = 15
# Prometheus query_range 含两端，3600s/15s 实际是 241 个点。
MAX_POINTS = 241
MAX_SERIES = 8
MAX_REFRESH_IDS = 20
WARNING_THRESHOLD = 80.0
CRITICAL_THRESHOLD = 90.0
STALE_SCRAPE_MULTIPLIER = 2

_UNITS = {"cpu": "percent", "memory": "percent", "up": "up"}


@dataclass(frozen=True)
class QueryWindow:
    mode: str
    start: datetime | None
    end: datetime | None
    step: int | None


def unit_for(metric: str) -> str:
    if metric not in METRICS:
        raise _template(metric)
    return _UNITS[metric]


def render_expr(metric: str, job: str, instance: str) -> str:
    if metric not in METRICS:
        raise _template(metric)
    selector = f'job="{escape_label(job)}",instance="{escape_label(instance)}"'
    if metric == "up":
        return f"up{{{selector}}}"
    if metric == "cpu":
        return (
            "100 * (1 - avg by(job, instance)(rate(node_cpu_seconds_total"
            f'{{mode="idle",{selector}}}[5m])))'
        )
    return (
        "100 * (1 - ("
        f"node_memory_MemAvailable_bytes{{{selector}}} / "
        f"node_memory_MemTotal_bytes{{{selector}}}))"
    )


def escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def closed_point_count(span_seconds: float, step_seconds: int) -> int:
    """query_range 是闭区间，点数为 floor(span/step)+1。"""
    return math.floor(span_seconds / step_seconds) + 1


def validate_window(
    mode: str,
    start: datetime | None,
    end: datetime | None,
    step: int | None,
) -> QueryWindow:
    if mode not in {"instant", "range"}:
        raise _budget("mode")
    if mode == "instant":
        if start is not None or end is not None or step is not None:
            raise _budget("mode")
        return QueryWindow("instant", None, None, None)
    if start is None or end is None:
        raise _budget("range")
    start = _require_aware(start, "start")
    end = _require_aware(end, "end")
    if end <= start:
        raise _budget("range")
    span = (end - start).total_seconds()
    if span > MAX_RANGE_SECONDS:
        raise _budget("range")
    resolved = step
    if resolved is None:
        resolved = max(MIN_STEP_SECONDS, math.ceil(span / (MAX_POINTS - 1)))
    if resolved < MIN_STEP_SECONDS:
        raise _budget("step")
    points = closed_point_count(span, resolved)
    if points > MAX_POINTS:
        raise _budget("points")
    return QueryWindow("range", start, end, resolved)


def _require_aware(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": field, "reason": "timezone"}]},
        )
    return value


def default_range(now: datetime) -> QueryWindow:
    """图表默认最近 15 分钟，步长 15 秒。仍落在预算内。"""
    start = now - timedelta(minutes=15)
    return validate_window("range", start, now, MIN_STEP_SECONDS)


def _template(metric: str) -> AppError:
    return AppError(
        422,
        "TEMPLATE_REJECTED",
        details={"errors": [{"field": "metric", "reason": "unsupported", "value": metric[:64]}]},
    )


def _budget(field: str) -> AppError:
    return AppError(
        422,
        "QUERY_BUDGET",
        details={"errors": [{"field": field, "reason": "exceeded"}]},
    )
