"""对已授权 Prometheus 端点执行模板查询。事务外拨号。"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.integration.policy import (
    Endpoint,
    authorize_endpoint,
    parse_allowlist,
    parse_cidrs,
)
from app.domains.integration.probe import Probe
from app.domains.resource.templates import MAX_POINTS, MAX_SERIES, QueryWindow, render_expr

_GUARD = threading.Lock()
_SEMAPHORES: dict[int, threading.BoundedSemaphore] = {}


@dataclass(frozen=True)
class SeriesPoint:
    labels: dict[str, str]
    points: tuple[tuple[datetime, str | None], ...]


@dataclass(frozen=True)
class QueryOutcome:
    error_code: str | None
    series: tuple[SeriesPoint, ...]


class QuerySlot:
    def __init__(self, limit: int) -> None:
        self._semaphore = _semaphore(limit)
        self._held = False

    def __enter__(self) -> QuerySlot:
        if not self._semaphore.acquire(blocking=False):
            raise AppError(
                422,
                "QUERY_BUDGET",
                details={"errors": [{"field": "concurrency", "reason": "exceeded"}]},
            )
        self._held = True
        return self

    def __exit__(self, *exc: object) -> None:
        if self._held:
            self._semaphore.release()
            self._held = False


def authorize_query(settings: Settings, url: str) -> Endpoint:
    return authorize_endpoint(
        url,
        allowlist=parse_allowlist(settings.prom_allowlist),
        cidrs=parse_cidrs(settings.prom_allow_cidrs),
    )


def run_metric(
    probe: Probe,
    settings: Settings,
    endpoint: Endpoint,
    *,
    metric: str,
    job: str,
    instance: str,
    window: QueryWindow,
) -> QueryOutcome:
    expr = render_expr(metric, job, instance)
    path = _path(expr, window)
    response = probe.request(
        endpoint,
        "GET",
        path,
        ca_file=settings.prom_ca_file or None,
        timeout=settings.prom_query_timeout_seconds,
    )
    if response.error_code:
        return QueryOutcome(response.error_code, ())
    if response.status != 200:
        return QueryOutcome("UPSTREAM_ERROR", ())
    return _parse(response.body, job, instance, window.mode)


def _path(expr: str, window: QueryWindow) -> str:
    if window.mode == "instant":
        return "/api/v1/query?" + urlencode({"query": expr})
    assert window.start is not None and window.end is not None and window.step is not None
    return "/api/v1/query_range?" + urlencode(
        {
            "query": expr,
            "start": _stamp(window.start),
            "end": _stamp(window.end),
            "step": f"{window.step}s",
        }
    )


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(body: bytes, job: str, instance: str, mode: str) -> QueryOutcome:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return QueryOutcome("UPSTREAM_ERROR", ())
    if not isinstance(payload, dict) or payload.get("status") != "success":
        return QueryOutcome("UPSTREAM_ERROR", ())
    data = payload.get("data")
    if not isinstance(data, dict):
        return QueryOutcome("UPSTREAM_ERROR", ())
    expected = "vector" if mode == "instant" else "matrix"
    if data.get("resultType") != expected:
        return QueryOutcome("UPSTREAM_ERROR", ())
    rows = data.get("result")
    if not isinstance(rows, list):
        return QueryOutcome("UPSTREAM_ERROR", ())
    series: list[SeriesPoint] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        metric = item.get("metric")
        if not isinstance(metric, dict):
            continue
        if metric.get("job") != job or metric.get("instance") != instance:
            continue
        raw_points: Any = item.get("value") if mode == "instant" else item.get("values")
        points = _points(raw_points, mode)
        if len(points) > MAX_POINTS:
            return QueryOutcome("QUERY_BUDGET", ())
        labels = {
            str(key): str(value)
            for key, value in metric.items()
            if isinstance(key, str) and isinstance(value, str)
        }
        series.append(SeriesPoint(labels, tuple(points)))
    if len(series) > MAX_SERIES:
        return QueryOutcome("QUERY_BUDGET", ())
    return QueryOutcome(None, tuple(series))


def _points(raw: Any, mode: str) -> list[tuple[datetime, str | None]]:
    pairs: list[Any]
    if mode == "instant":
        pairs = [raw] if isinstance(raw, list) else []
    elif isinstance(raw, list):
        pairs = raw
    else:
        pairs = []
    found: list[tuple[datetime, str | None]] = []
    for pair in pairs:
        parsed = _one(pair)
        if parsed is not None:
            found.append(parsed)
    return found


def _one(pair: Any) -> tuple[datetime, str | None] | None:
    if not isinstance(pair, list) or len(pair) < 2:
        return None
    try:
        observed = datetime.fromtimestamp(float(pair[0]), UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    value = pair[1]
    if value is None:
        return observed, None
    return observed, str(value)


def _semaphore(limit: int) -> threading.BoundedSemaphore:
    with _GUARD:
        current = _SEMAPHORES.get(limit)
        if current is None:
            current = threading.BoundedSemaphore(limit)
            _SEMAPHORES[limit] = current
        return current
