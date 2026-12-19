"""资源服务。Prometheus 拨号发生在数据库事务之外。D04 仍是 Proposed。"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.integration.probe import Probe
from app.domains.resource.health import (
    Decision,
    MetricPoint,
    TargetObservation,
    age_health,
    has_blocking_reference,
    is_fresh,
    parse_number,
    project,
)
from app.domains.resource.query import QueryOutcome, QuerySlot, authorize_query, run_metric
from app.domains.resource.repository import (
    commit_projection,
    db_now,
    find_prom_target,
    find_user,
    get_resource,
    ids_for_refresh,
    insert_health,
    insert_link,
    insert_resource,
    list_resources,
    list_targets,
    lock_resource,
    retire_links,
    schedule,
    soft_delete_resource,
    supersede_projection,
    update_resource,
)
from app.domains.resource.templates import (
    MAX_REFRESH_IDS,
    unit_for,
    validate_window,
)

_TYPE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_ENV = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_STATUSES = frozenset({"NORMAL", "WARNING", "CRITICAL", "UNKNOWN"})
_SORTS = frozenset({"status", "name"})


@dataclass(frozen=True)
class _Snapshot:
    resource_id: UUID
    scope_id: UUID
    enabled: bool
    targets: list[dict[str, Any]]
    token: int
    last_good: dict[str, Any]
    evidence: Any


def list_resource_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    search: str | None,
    status: str | None,
    environment: str | None,
    sort: str,
    page: int,
    page_size: int,
    request_id: UUID,
    group_id: UUID | None = None,
) -> dict[str, Any]:
    scopes = _scopes(engine, caller, "resource.read", scope_id, request_id, "resource.list")
    cleaned_status = _status(status)
    cleaned_env = _environment(environment) if environment else None
    cleaned_sort = _sort(sort)
    pattern = _like(search)
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        if group_id is not None:
            # 分组必须落在已授权 scope 内，否则按不存在处理。
            group_scope = conn.execute(
                text(
                    "SELECT scope_id FROM resource_groups "
                    "WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL"
                ),
                {"id": str(group_id)},
            ).scalar_one_or_none()
            if group_scope is None or group_scope not in scopes:
                raise AppError(404, "NOT_FOUND")
        rows, total = list_resources(
            conn,
            scope_ids=scopes,
            search=pattern,
            status=cleaned_status,
            environment=cleaned_env,
            sort=cleaned_sort,
            limit=page_size,
            offset=offset,
            group_id=group_id,
        )
        targets = list_targets(conn, [row["id"] for row in rows])
        as_of = db_now(conn)
    grouped = _group_targets(targets)
    items = [_payload(caller, row, grouped.get(row["id"], []), as_of) for row in rows]
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_resource(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    name: str,
    resource_type: str,
    ip: str | None,
    owner_id: UUID | None,
    environment: str,
    enabled: bool,
    target_id: UUID | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "resource.manage", scope_id, request_id, "resource.create")
    cleaned = _fields(name, resource_type, ip, environment)
    resource_id = uuid4()
    with engine.begin() as conn:
        _owner(conn, owner_id)
        insert_resource(
            conn,
            resource_id=resource_id,
            scope_id=scope_id,
            name=cleaned[0],
            resource_type=cleaned[1],
            ip=cleaned[2],
            owner_id=owner_id,
            environment=cleaned[3],
            enabled=enabled,
        )
        insert_health(conn, resource_id=resource_id, scope_id=scope_id)
        if target_id is not None:
            _link(conn, scope_id=scope_id, resource_id=resource_id, target_id=target_id)
        row = get_resource(conn, resource_id)
        if row is None:
            raise AppError(500, "INTERNAL_ERROR")
        body = _payload(caller, row, list_targets(conn, [resource_id]), db_now(conn))
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="resource.create",
            object_type="resource",
            object_id=resource_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"name": cleaned[0], "type": cleaned[1], "environment": cleaned[3]},
        )
    return body


def get_resource_detail(
    engine: Engine,
    caller: Principal,
    resource_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row = get_resource(conn, resource_id)
        if row is None or row["deleted_at"] is not None or not _can_read(caller, row["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        targets = list_targets(conn, [resource_id])
        now = db_now(conn)
    return _payload(caller, row, targets, now)


def patch_resource(
    engine: Engine,
    caller: Principal,
    *,
    resource_id: UUID,
    version: int,
    name: str | None,
    resource_type: str | None,
    ip: str | None,
    ip_set: bool,
    owner_id: UUID | None,
    owner_set: bool,
    environment: str | None,
    enabled: bool | None,
    target_id: UUID | None,
    target_set: bool,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        row = _locked_visible(conn, caller, resource_id, manage=True)
        _require(engine, caller, "resource.manage", row["scope_id"], request_id, "resource.patch")
        if int(row["version"]) != version:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(row["version"])},
            )
        next_name = _text_field("name", name, 128) if name is not None else str(row["name"])
        next_type = _type(resource_type) if resource_type is not None else str(row["type"])
        next_ip = _ip(ip) if ip_set else row["ip"]
        next_owner = owner_id if owner_set else row["owner_id"]
        next_env = _environment(environment) if environment is not None else str(row["environment"])
        next_enabled = enabled if enabled is not None else bool(row["enabled"])
        _owner(conn, next_owner)
        updated = update_resource(
            conn,
            resource_id=resource_id,
            version=version,
            name=next_name,
            resource_type=next_type,
            ip=next_ip,
            owner_id=next_owner,
            environment=next_env,
            enabled=next_enabled,
        )
        if updated is None:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(row["version"])},
            )
        if target_set:
            retire_links(conn, resource_id)
            if target_id is not None:
                _link(conn, scope_id=row["scope_id"], resource_id=resource_id, target_id=target_id)
        if (enabled is not None and bool(enabled) != bool(row["enabled"])) or target_set:
            linked = list_targets(conn, [resource_id])
            critical = [item for item in linked if item["enabled"] and item["critical"]]
            if not next_enabled:
                code = "disabled"
            elif not critical:
                code = "no_target"
            else:
                code = "stale"
            if supersede_projection(conn, resource_id, code=code) is None:
                raise AppError(500, "INTERNAL_ERROR")
        fresh = get_resource(conn, resource_id)
        if fresh is None:
            raise AppError(500, "INTERNAL_ERROR")
        body = _payload(caller, fresh, list_targets(conn, [resource_id]), db_now(conn))
        insert_audit(
            conn,
            scope_id=row["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="resource.patch",
            object_type="resource",
            object_id=resource_id,
            request_id=request_id,
            result="SUCCESS",
            before={"version": version, "name": row["name"]},
            after={"version": updated, "name": next_name, "enabled": next_enabled},
        )
    return body


def delete_resource(
    engine: Engine,
    caller: Principal,
    *,
    resource_id: UUID,
    version: int,
    request_id: UUID,
) -> None:
    with engine.begin() as conn:
        row = _locked_visible(conn, caller, resource_id, manage=True)
        _require(engine, caller, "resource.manage", row["scope_id"], request_id, "resource.delete")
        if int(row["version"]) != version:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(row["version"])},
            )
        if has_blocking_reference(row["active_source_evidence"]):
            raise AppError(409, "ACTIVE_REFERENCE")
        removed = soft_delete_resource(conn, resource_id=resource_id, version=version)
        if removed is None:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(row["version"])},
            )
        retire_links(conn, resource_id)
        if supersede_projection(conn, resource_id, code="disabled") is None:
            raise AppError(500, "INTERNAL_ERROR")
        insert_audit(
            conn,
            scope_id=row["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="resource.delete",
            object_type="resource",
            object_id=resource_id,
            request_id=request_id,
            result="SUCCESS",
            before={"version": version, "name": row["name"]},
            after={"deleted": True},
        )


def read_metrics(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    resource_id: UUID,
    metric: str,
    mode: str,
    start: datetime | None,
    end: datetime | None,
    step: int | None,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    window = validate_window(mode, start, end, step)
    unit = unit_for(metric)
    with engine.connect() as conn:
        row = get_resource(conn, resource_id)
        if row is None or row["deleted_at"] is not None or not _can_read(caller, row["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        linked = list_targets(conn, [resource_id])
        targets = [item for item in linked if item["enabled"] and item["critical"]]
    last_good = _metric_last_good(row.get("last_good_metrics"), metric)
    if not targets:
        return _series_body(
            resource_id,
            metric,
            unit,
            window.mode,
            [],
            None,
            "MISSING",
            "NO_TARGET",
            last_good,
        )
    with QuerySlot(settings.prom_query_concurrency):
        bound = [
            (target, authorize_query(settings, str(target["query_endpoint"]))) for target in targets
        ]
        collected: list[dict[str, Any]] = []
        error: str | None = None
        for target, endpoint in bound:
            outcome = run_metric(
                probe,
                settings,
                endpoint,
                metric=metric,
                job=str(target["job"]),
                instance=str(target["instance"]),
                window=window,
            )
            if outcome.error_code:
                error = outcome.error_code
                continue
            collected.extend(_series_from(outcome))
    with engine.connect() as conn:
        now = db_now(conn)
    observed = _newest_stamp(collected)
    interval = int(targets[0]["cluster_interval"])
    if error and not collected:
        freshness = "STALE" if last_good else "MISSING"
    elif collected and observed is not None and is_fresh(observed, now, interval) and error is None:
        freshness = "FRESH"
    elif collected or last_good:
        freshness = "STALE"
    else:
        freshness = "MISSING"
    return _series_body(
        resource_id,
        metric,
        unit,
        window.mode,
        collected,
        observed,
        freshness,
        error,
        last_good,
    )


def refresh_resource(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    resource_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    with QuerySlot(settings.prom_query_concurrency):
        snapshot = _schedule(engine, caller, resource_id)
        decision = _decide_or_fail(engine, settings, caller, probe, snapshot, request_id)
        _persist(engine, caller, snapshot, decision, request_id)
    return get_resource_detail(engine, caller, resource_id, request_id)


def refresh_resources(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    scope_id: UUID | None,
    resource_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    if len(resource_ids) > MAX_REFRESH_IDS:
        raise AppError(
            422,
            "QUERY_BUDGET",
            details={"errors": [{"field": "resource_ids", "reason": "exceeded"}]},
        )
    scopes = _scopes(engine, caller, "resource.read", scope_id, request_id, "resource.refresh")
    chosen = list(resource_ids)
    if not chosen:
        with engine.connect() as conn:
            chosen = ids_for_refresh(conn, scope_ids=scopes, limit=MAX_REFRESH_IDS)
    items: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for resource_id in chosen:
        try:
            items.append(
                refresh_resource(
                    engine,
                    settings,
                    caller,
                    probe,
                    resource_id=resource_id,
                    request_id=request_id,
                )
            )
        except AppError as exc:
            failures.append({"resource_id": str(resource_id), "error_code": exc.code})
            if exc.status_code != 404:
                try:
                    items.append(get_resource_detail(engine, caller, resource_id, request_id))
                except AppError:
                    continue
    return {"items": items, "failures": failures}


def _schedule(engine: Engine, caller: Principal, resource_id: UUID) -> _Snapshot:
    with engine.begin() as conn:
        row = lock_resource(conn, resource_id)
        if row is None or row["deleted_at"] is not None or not _can_read(caller, row["scope_id"]):
            raise AppError(404, "NOT_FOUND")
        targets = list_targets(conn, [resource_id])
        scheduled = schedule(conn, resource_id)
        if scheduled is None:
            raise AppError(500, "INTERNAL_ERROR")
        return _Snapshot(
            resource_id=resource_id,
            scope_id=row["scope_id"],
            enabled=bool(row["enabled"]),
            targets=targets,
            token=int(scheduled["token"]),
            last_good=scheduled["last_good_metrics"] or {},
            evidence=scheduled["active_source_evidence"] or [],
        )


def _decide_or_fail(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    snapshot: _Snapshot,
    request_id: UUID,
) -> Decision:
    try:
        return _decide(engine, settings, probe, snapshot)
    except AppError as exc:
        if exc.code in {"ENDPOINT_REJECTED", "QUERY_BUDGET", "TEMPLATE_REJECTED"}:
            failed = _failed(engine, snapshot, exc.code)
            _persist(engine, caller, snapshot, failed, request_id)
        raise


def _decide(engine: Engine, settings: Settings, probe: Probe, snapshot: _Snapshot) -> Decision:
    critical = [item for item in snapshot.targets if item["enabled"] and item["critical"]]
    if not snapshot.enabled or not critical:
        with engine.connect() as conn:
            now = db_now(conn)
        return project(
            enabled=snapshot.enabled,
            targets=[],
            evidence=snapshot.evidence,
            previous_last_good=snapshot.last_good,
            refresh_error_code=None,
            now=now,
        )
    bound = [(item, authorize_query(settings, str(item["query_endpoint"]))) for item in critical]
    collected: list[tuple[dict[str, Any], dict[str, QueryOutcome]]] = []
    error: str | None = None
    window = validate_window("instant", None, None, None)
    for target, endpoint in bound:
        samples: dict[str, QueryOutcome] = {}
        for metric in ("up", "cpu", "memory"):
            outcome = run_metric(
                probe,
                settings,
                endpoint,
                metric=metric,
                job=str(target["job"]),
                instance=str(target["instance"]),
                window=window,
            )
            samples[metric] = outcome
            if outcome.error_code:
                error = outcome.error_code
        collected.append((target, samples))
    with engine.connect() as conn:
        now = db_now(conn)
    observations: list[TargetObservation] = []
    for target, samples in collected:
        interval = int(target["cluster_interval"])
        points = {
            metric: None if samples[metric].error_code else _point(samples[metric], now, interval)
            for metric in ("up", "cpu", "memory")
        }
        observations.append(
            TargetObservation(
                job=str(target["job"]),
                instance=str(target["instance"]),
                up=points["up"],
                cpu=points["cpu"],
                memory=points["memory"],
            )
        )
    return project(
        enabled=True,
        targets=observations,
        evidence=snapshot.evidence,
        previous_last_good=snapshot.last_good,
        refresh_error_code=error,
        now=now,
    )


def _failed(engine: Engine, snapshot: _Snapshot, code: str) -> Decision:
    with engine.connect() as conn:
        now = db_now(conn)
    critical = [item for item in snapshot.targets if item["enabled"] and item["critical"]]
    observations = [
        TargetObservation(str(item["job"]), str(item["instance"]), None, None, None)
        for item in critical
    ]
    return project(
        enabled=snapshot.enabled,
        targets=observations,
        evidence=snapshot.evidence,
        previous_last_good=snapshot.last_good,
        refresh_error_code=code,
        now=now,
    )


def _persist(
    engine: Engine,
    caller: Principal,
    snapshot: _Snapshot,
    decision: Decision,
    request_id: UUID,
) -> None:
    with engine.begin() as conn:
        won = commit_projection(
            conn,
            resource_id=snapshot.resource_id,
            token=snapshot.token,
            status=decision.status,
            freshness=decision.freshness,
            reason=decision.reason,
            metrics=decision.metrics,
            last_good_metrics=decision.last_good_metrics,
            metrics_observed_at=decision.metrics_observed_at,
            refresh_error_code=decision.refresh_error_code,
        )
        if not won:
            return
        insert_audit(
            conn,
            scope_id=snapshot.scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="resource.refresh",
            object_type="resource",
            object_id=snapshot.resource_id,
            request_id=request_id,
            result="FAILURE" if decision.refresh_error_code else "SUCCESS",
            before=None,
            after={
                "status": decision.status,
                "freshness": decision.freshness,
                "refresh_error_code": decision.refresh_error_code,
                "projection_version": snapshot.token,
            },
        )


def _point(outcome: QueryOutcome, now: datetime, interval: int) -> MetricPoint | None:
    latest: MetricPoint | None = None
    for series in outcome.series:
        for observed, raw in series.points:
            number = parse_number(raw)
            if number is None:
                continue
            point = MetricPoint(number, raw or "", observed, is_fresh(observed, now, interval))
            if latest is None or point.observed_at >= latest.observed_at:
                latest = point
    return latest


def _link(conn: Any, *, scope_id: UUID, resource_id: UUID, target_id: UUID) -> None:
    target = find_prom_target(conn, target_id)
    if target is None:
        raise _invalid("target_id", "not_found")
    if target["scope_id"] != scope_id:
        raise AppError(
            422,
            "CROSS_SCOPE_ASSOCIATION",
            details={"errors": [{"field": "target_id", "reason": "cross_scope"}]},
        )
    if target["mapping_id"] is None:
        raise _invalid("target_id", "unmapped")
    if not target["enabled"]:
        raise _invalid("target_id", "disabled")
    try:
        with conn.begin_nested():
            insert_link(
                conn,
                link_id=uuid4(),
                scope_id=scope_id,
                resource_id=resource_id,
                prom_id=target["prom_id"],
                target_id=target_id,
                job=str(target["job"]),
                instance=str(target["instance"]),
                scrape_interval_seconds=int(target["scrape_interval_seconds"]),
            )
    except IntegrityError as exc:
        raise AppError(
            409,
            "MAPPING_CONFLICT",
            details={
                "prom_id": str(target["prom_id"]),
                "job": target["job"],
                "instance": target["instance"],
            },
        ) from exc


def _locked_visible(
    conn: Any,
    caller: Principal,
    resource_id: UUID,
    *,
    manage: bool,
) -> dict[str, Any]:
    row = lock_resource(conn, resource_id)
    if row is None or row["deleted_at"] is not None:
        raise AppError(404, "NOT_FOUND")
    if manage:
        readable = allows(caller, "resource.manage", row["scope_id"]) or _can_read(
            caller, row["scope_id"]
        )
        if not readable:
            raise AppError(404, "NOT_FOUND")
    elif not _can_read(caller, row["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    return row


def _payload(
    caller: Principal, row: dict[str, Any], targets: list[dict[str, Any]], now: datetime
) -> dict[str, Any]:
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "name": row["name"],
        "type": row["type"],
        "ip": row["ip"],
        "owner_id": row["owner_id"],
        "owner_display_name": row["owner_display_name"],
        "environment": row["environment"],
        "enabled": bool(row["enabled"]),
        "version": int(row["version"]),
        "targets": [
            {
                "id": item["id"],
                "prom_id": item["prom_id"],
                "target_id": item["target_id"],
                "job": item["job"],
                "instance": item["instance"],
                "critical": bool(item["critical"]),
                "enabled": bool(item["enabled"]),
                "scrape_interval_seconds": int(item["scrape_interval_seconds"]),
            }
            for item in targets
        ],
        "health": _health(caller, row, targets, now),
    }


def _health(
    caller: Principal, row: dict[str, Any], targets: list[dict[str, Any]], now: datetime
) -> dict[str, Any]:
    metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
    raw_last_good = row.get("last_good_metrics")
    last_good = raw_last_good if isinstance(raw_last_good, dict) else {}
    evidence = row.get("active_source_evidence")
    if not isinstance(evidence, list):
        evidence = []
    reason = row.get("reason") if isinstance(row.get("reason"), dict) else {"codes": ["no_target"]}
    critical = [item for item in targets if item["enabled"] and item["critical"]]
    interval = min((int(item["scrape_interval_seconds"]) for item in critical), default=None)
    status, freshness, aged_metrics, aged_reason = age_health(
        enabled=bool(row.get("enabled")),
        has_critical_target=bool(critical),
        scrape_interval_seconds=interval,
        stored_status=str(row.get("health_status") or "UNKNOWN"),
        stored_freshness=str(row.get("freshness") or "MISSING"),
        metrics_observed_at=row.get("metrics_observed_at"),
        metrics=metrics,
        evidence=evidence,
        reason=reason,
        last_good_present=bool(last_good.get("cpu") or last_good.get("memory")),
        now=now,
    )
    return {
        "status": status,
        "observed_at": row.get("observed_at") or now,
        "metrics_observed_at": row.get("metrics_observed_at"),
        "freshness": freshness,
        "reason": aged_reason,
        "metrics": {
            "cpu": _metric_value(aged_metrics.get("cpu")),
            "memory": _metric_value(aged_metrics.get("memory")),
            "up": _metric_value(aged_metrics.get("up")),
        },
        "last_good_metrics": {
            "cpu": _last_good_value(last_good.get("cpu")),
            "memory": _last_good_value(last_good.get("memory")),
        },
        "refresh_error_code": row.get("refresh_error_code"),
        "active_source_evidence": evidence
        if allows(caller, "alert.read", row["scope_id"])
        else ([{"source_state": "ACTIVE"}] if has_blocking_reference(evidence) else []),
        "projection_version": int(row.get("projection_version") or 1),
    }


def _metric_value(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict) or not isinstance(value.get("value"), str):
        return None
    return {
        "value": value["value"],
        "observed_at": value.get("observed_at"),
        "fresh": bool(value.get("fresh")),
        "unit": value.get("unit") or "percent",
    }


def _last_good_value(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict) or not isinstance(value.get("value"), str):
        return None
    return {
        "value": value["value"],
        "observed_at": value.get("observed_at"),
        "unit": value.get("unit") or "percent",
    }


def _metric_last_good(document: Any, metric: str) -> dict[str, Any] | None:
    if metric not in {"cpu", "memory"} or not isinstance(document, dict):
        return None
    return _last_good_value(document.get(metric))


def _series_from(outcome: QueryOutcome) -> list[dict[str, Any]]:
    series = []
    for item in outcome.series:
        series.append(
            {
                "labels": item.labels,
                "points": [{"timestamp": observed, "value": raw} for observed, raw in item.points],
            }
        )
    return series


def _newest_stamp(series: list[dict[str, Any]]) -> datetime | None:
    stamps = [
        point["timestamp"]
        for item in series
        for point in item["points"]
        if isinstance(point["timestamp"], datetime)
    ]
    if not stamps:
        return None
    return max(stamps)


def _series_body(
    resource_id: UUID,
    metric: str,
    unit: str,
    mode: str,
    series: list[dict[str, Any]],
    observed_at: datetime | None,
    freshness: str,
    error_code: str | None,
    last_good: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "resource_id": resource_id,
        "metric": metric,
        "unit": unit,
        "mode": mode,
        "series": series,
        "observed_at": observed_at,
        "freshness": freshness,
        "error_code": error_code,
        "last_good": last_good,
    }


def _group_targets(targets: list[dict[str, Any]]) -> dict[UUID, list[dict[str, Any]]]:
    grouped: dict[UUID, list[dict[str, Any]]] = {}
    for item in targets:
        grouped.setdefault(item["resource_id"], []).append(item)
    return grouped


def _page(
    items: list[dict[str, Any]],
    total: int,
    page: int,
    page_size: int,
    as_of: datetime,
    timezone_name: str,
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": timezone_name,
    }


def _owner(conn: Any, owner_id: UUID | None) -> None:
    if owner_id is None:
        return
    user = find_user(conn, owner_id)
    if user is None or not user["enabled"]:
        raise _invalid("owner_id", "invalid")


def _fields(
    name: str,
    resource_type: str,
    ip: str | None,
    environment: str,
) -> tuple[str, str, str | None, str]:
    return (
        _text_field("name", name, 128),
        _type(resource_type),
        _ip(ip),
        _environment(environment),
    )


def _text_field(field: str, value: str, limit: int) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > limit or any(ord(char) < 32 for char in cleaned):
        raise _invalid(field, "invalid")
    return cleaned


def _type(value: str) -> str:
    cleaned = value.strip()
    if _TYPE.fullmatch(cleaned) is None:
        raise _invalid("type", "invalid")
    return cleaned


def _environment(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if _ENV.fullmatch(cleaned) is None:
        raise _invalid("environment", "invalid")
    return cleaned


def _ip(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned == "":
        return None
    if "/" in cleaned:
        raise _invalid("ip", "invalid")
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError as exc:
        raise _invalid("ip", "invalid") from exc


def _status(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value not in _STATUSES:
        raise _invalid("status", "invalid")
    return value


def _sort(value: str) -> str:
    if value not in _SORTS:
        raise _invalid("sort", "invalid")
    return value


def _like(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned == "":
        return None
    if len(cleaned) > 128:
        raise _invalid("search", "invalid")
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _scopes(
    engine: Engine,
    caller: Principal,
    permission: str,
    scope_id: UUID | None,
    request_id: UUID,
    action: str,
) -> list[UUID]:
    granted = [scope for perm, scope in caller.grant_pairs if perm == permission]
    if scope_id is not None:
        if scope_id not in granted:
            _deny(engine, caller, request_id, action)
        return [scope_id]
    if not granted:
        _deny(engine, caller, request_id, action)
    return granted


def _require(
    engine: Engine,
    caller: Principal,
    permission: str,
    scope_id: UUID,
    request_id: UUID,
    action: str,
) -> None:
    if not allows(caller, permission, scope_id):
        _deny(engine, caller, request_id, action)


def _can_read(caller: Principal, scope_id: UUID) -> bool:
    return allows(caller, "resource.read", scope_id) or allows(caller, "resource.manage", scope_id)


def _deny(engine: Engine, caller: Principal, request_id: UUID, action: str) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type="resource",
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")


def _invalid(field: str, reason: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": reason}]},
    )
