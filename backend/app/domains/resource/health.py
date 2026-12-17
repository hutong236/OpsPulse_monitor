"""资源健康投影。优先级来自 PRD §5.4.1。D04 仍是 Proposed。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.domains.resource.templates import (
    CRITICAL_THRESHOLD,
    STALE_SCRAPE_MULTIPLIER,
    WARNING_THRESHOLD,
)

_SEVERITY_CRITICAL = frozenset({"P1", "P2"})
_SEVERITY_WARNING = frozenset({"P3", "P4"})
_MANUAL_ACTIVE = frozenset({"FIRING", "PROCESSING"})


@dataclass(frozen=True)
class MetricPoint:
    value: float
    raw: str
    observed_at: datetime
    fresh: bool


@dataclass(frozen=True)
class TargetObservation:
    job: str
    instance: str
    up: MetricPoint | None
    cpu: MetricPoint | None
    memory: MetricPoint | None


@dataclass(frozen=True)
class Decision:
    status: str
    freshness: str
    reason: dict[str, Any]
    metrics: dict[str, Any]
    last_good_metrics: dict[str, Any]
    metrics_observed_at: datetime | None
    refresh_error_code: str | None


def is_fresh(observed_at: datetime, now: datetime, scrape_interval_seconds: int) -> bool:
    age = (now - observed_at).total_seconds()
    limit = max(scrape_interval_seconds, 1) * STALE_SCRAPE_MULTIPLIER
    return -limit <= age <= limit


def parse_number(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def has_blocking_reference(evidence: Any) -> bool:
    if not isinstance(evidence, list):
        return False
    for item in evidence:
        if isinstance(item, dict) and item.get("source_state") == "ACTIVE":
            return True
    return False


def project(
    *,
    enabled: bool,
    targets: list[TargetObservation],
    evidence: Any,
    previous_last_good: dict[str, Any] | None,
    refresh_error_code: str | None,
    now: datetime,
) -> Decision:
    last_good = _clean_last_good(previous_last_good)
    if not enabled:
        return _decision(
            status="UNKNOWN",
            targets=targets,
            last_good=last_good,
            refresh_error_code=None,
            codes=["disabled"],
            now=now,
        )
    if not targets:
        return _decision(
            status="UNKNOWN",
            targets=[],
            last_good=last_good,
            refresh_error_code=refresh_error_code,
            codes=["no_target"],
            now=now,
        )
    evidence_level = _evidence_level(evidence)
    threshold_level = _threshold_level(targets)
    codes = _codes(evidence_level, threshold_level, targets, refresh_error_code)
    status = _status(evidence_level, threshold_level, targets, refresh_error_code)
    merged = _merge_last_good(last_good, targets)
    return _decision(
        status=status,
        targets=targets,
        last_good=merged,
        refresh_error_code=refresh_error_code,
        codes=codes,
        now=now,
    )


def _status(
    evidence_level: str | None,
    threshold_level: str | None,
    targets: list[TargetObservation],
    refresh_error_code: str | None,
) -> str:
    if evidence_level == "CRITICAL" or threshold_level == "CRITICAL":
        return "CRITICAL"
    if evidence_level == "WARNING" or threshold_level == "WARNING":
        return "WARNING"
    if refresh_error_code or not _samples_support_normal(targets):
        return "UNKNOWN"
    return "NORMAL"


def _samples_support_normal(targets: list[TargetObservation]) -> bool:
    if not targets:
        return False
    for target in targets:
        if _up_kind(target.up) != "up":
            return False
        if target.cpu is None or not target.cpu.fresh:
            return False
        if target.memory is None or not target.memory.fresh:
            return False
    return True


def _evidence_level(evidence: Any) -> str | None:
    critical = False
    warning = False
    if not isinstance(evidence, list):
        return None
    for item in evidence:
        if not isinstance(item, dict):
            continue
        if item.get("source_state") != "ACTIVE":
            continue
        source_type = item.get("source_type")
        if source_type == "MANUAL" and item.get("lifecycle_status") not in _MANUAL_ACTIVE:
            continue
        if source_type not in {"MANUAL", "AUTO"}:
            continue
        severity = item.get("severity")
        if severity in _SEVERITY_CRITICAL:
            critical = True
        elif severity in _SEVERITY_WARNING:
            warning = True
    if critical:
        return "CRITICAL"
    if warning:
        return "WARNING"
    return None


def _threshold_level(targets: list[TargetObservation]) -> str | None:
    critical = False
    warning = False
    for target in targets:
        for point in (target.cpu, target.memory):
            if point is None or not point.fresh:
                continue
            if point.value >= CRITICAL_THRESHOLD:
                critical = True
            elif point.value >= WARNING_THRESHOLD:
                warning = True
    if critical:
        return "CRITICAL"
    if warning:
        return "WARNING"
    return None


def _codes(
    evidence_level: str | None,
    threshold_level: str | None,
    targets: list[TargetObservation],
    refresh_error_code: str | None,
) -> list[str]:
    codes: list[str] = []
    if evidence_level == "CRITICAL":
        codes.append("evidence_critical")
    elif evidence_level == "WARNING":
        codes.append("evidence_warning")
    if threshold_level == "CRITICAL":
        codes.append("threshold_critical")
    elif threshold_level == "WARNING":
        codes.append("threshold_warning")
    saw_missing = False
    saw_stale = False
    saw_down = False
    for target in targets:
        kind = _up_kind(target.up)
        if kind == "down":
            saw_down = True
        elif kind == "missing":
            saw_missing = True
        elif kind == "stale":
            saw_stale = True
        for point in (target.cpu, target.memory):
            if point is None:
                saw_missing = True
            elif not point.fresh:
                saw_stale = True
    if saw_down:
        codes.append("up_down")
    if saw_stale:
        codes.append("stale")
    if saw_missing:
        codes.append("missing_sample")
    if refresh_error_code:
        codes.append("refresh_failed")
    return codes


def _up_kind(point: MetricPoint | None) -> str:
    if point is None:
        return "missing"
    if not point.fresh:
        return "stale"
    if math.isclose(point.value, 1.0, abs_tol=1e-6):
        return "up"
    if math.isclose(point.value, 0.0, abs_tol=1e-6):
        return "down"
    return "missing"


def _merge_last_good(
    previous: dict[str, Any],
    targets: list[TargetObservation],
) -> dict[str, Any]:
    merged = dict(previous)
    for target in targets:
        for name, point in (("cpu", target.cpu), ("memory", target.memory)):
            if point is None or not point.fresh:
                continue
            merged[name] = {
                "value": point.raw,
                "observed_at": point.observed_at.isoformat(),
                "unit": "percent",
            }
    return merged


def _clean_last_good(previous: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(previous, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for name in ("cpu", "memory"):
        item = previous.get(name)
        if isinstance(item, dict) and isinstance(item.get("value"), str):
            cleaned[name] = {
                "value": item["value"],
                "observed_at": item.get("observed_at"),
                "unit": item.get("unit") or "percent",
            }
    return cleaned


def _decision(
    *,
    status: str,
    targets: list[TargetObservation],
    last_good: dict[str, Any],
    refresh_error_code: str | None,
    codes: list[str],
    now: datetime,
) -> Decision:
    del now
    metrics = _metrics_payload(targets)
    observed = _newest(targets)
    freshness = _freshness(targets, last_good, refresh_error_code)
    if status == "UNKNOWN" and "disabled" in codes:
        freshness = "STALE" if last_good else "MISSING"
    return Decision(
        status=status,
        freshness=freshness,
        reason={
            "codes": codes,
            "targets": [
                {
                    "job": target.job,
                    "instance": target.instance,
                    "up": None if target.up is None else target.up.raw,
                    "fresh": bool(target.up and target.up.fresh),
                }
                for target in targets
            ],
        },
        metrics=metrics,
        last_good_metrics=last_good,
        metrics_observed_at=observed,
        refresh_error_code=refresh_error_code,
    )


def _freshness(
    targets: list[TargetObservation],
    last_good: dict[str, Any],
    refresh_error_code: str | None,
) -> str:
    if targets and all(_complete(target) for target in targets) and refresh_error_code is None:
        return "FRESH"
    if any(_stale_point(target) for target in targets):
        return "STALE"
    if refresh_error_code and last_good:
        return "STALE"
    if last_good and targets and not all(_complete(target) for target in targets):
        return "STALE"
    return "MISSING"


def _complete(target: TargetObservation) -> bool:
    return all(
        point is not None and point.fresh for point in (target.up, target.cpu, target.memory)
    )


def _stale_point(target: TargetObservation) -> bool:
    points = (target.up, target.cpu, target.memory)
    return any(point is not None and not point.fresh for point in points)


def _newest(targets: list[TargetObservation]) -> datetime | None:
    stamps = [
        point.observed_at
        for target in targets
        for point in (target.up, target.cpu, target.memory)
        if point is not None
    ]
    if not stamps:
        return None
    return max(stamps)


def _metrics_payload(targets: list[TargetObservation]) -> dict[str, Any]:
    chosen: dict[str, MetricPoint | None] = {"cpu": None, "memory": None, "up": None}
    for target in targets:
        for name, point in (("cpu", target.cpu), ("memory", target.memory), ("up", target.up)):
            current = chosen[name]
            if point is None:
                continue
            if current is None or point.observed_at >= current.observed_at:
                chosen[name] = point
    payload: dict[str, Any] = {}
    for name, point in chosen.items():
        if point is None:
            payload[name] = None
            continue
        payload[name] = {
            "value": point.raw,
            "observed_at": point.observed_at.isoformat(),
            "fresh": point.fresh,
            "unit": "up" if name == "up" else "percent",
        }
    return payload
