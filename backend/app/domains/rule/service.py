"""规则草稿服务。保存只追加不可变版本，不改 applied。"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import db_now, insert_audit
from app.domains.integration.probe import Probe
from app.domains.rule import preview as preview_engine
from app.domains.rule import repository as repo
from app.domains.rule.promql import resolve_promtool
from app.domains.rule.templates import (
    CompiledDraft,
    compile_draft,
    diff_documents,
    document_hash,
)

_PREVIEW_TTL = timedelta(minutes=15)


def list_rules(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    enabled: bool | None,
    search: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    scopes = _scopes(engine, caller, scope_id, request_id, "rule.list.denied")
    like = _like(search)
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        total = repo.count_rules(conn, scope_ids=scopes, enabled=enabled, like=like)
        rows = repo.list_rules(
            conn,
            scope_ids=scopes,
            enabled=enabled,
            like=like,
            limit=page_size,
            offset=offset,
        )
        targets = repo.list_targets(conn, [row["id"] for row in rows])
        as_of = db_now(conn)
    items = [_rule_payload(row, targets) for row in rows]
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_rule(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID,
    name: str,
    target_prom_ids: list[UUID],
    resource_ids: list[UUID],
    mode: str,
    metric: str | None,
    operator: str | None,
    threshold: str | None,
    expr: str | None,
    for_seconds: int,
    severity: str,
    labels: dict[str, str],
    annotations: dict[str, str],
    aggregation_label: str | None,
    enabled: bool,
    request_id: UUID,
    conditions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require(engine, caller, "rule.manage", scope_id, request_id, "rule.create.denied")
    _reject_promql(engine, caller, scope_id, mode, request_id, None)
    promtool = resolve_promtool(settings.promtool_path) if mode == "PROMQL" else None
    try:
        with engine.begin() as conn:
            compiled, _proms = _prepare(
                conn,
                scope_id=scope_id,
                name=name,
                mode=mode,
                metric=metric,
                operator=operator,
                threshold=threshold,
                expr=expr,
                for_seconds=for_seconds,
                severity=severity,
                labels=labels,
                annotations=annotations,
                aggregation_label=aggregation_label,
                enabled=enabled,
                resource_ids=resource_ids,
                target_prom_ids=target_prom_ids,
                promtool=promtool,
                conditions=conditions,
            )
            _reject_promql_in_tx(engine, caller, scope_id, compiled.mode, request_id, None)
            rule_id = uuid4()
            version_id = uuid4()
            repo.insert_rule(
                conn,
                rule_id=rule_id,
                scope_id=scope_id,
                stable_alertname=f"op_{rule_id.hex}",
                name=compiled.name,
                enabled=compiled.enabled,
                draft_version_id=version_id,
            )
            _insert_compiled(conn, compiled, rule_id, version_id, 1, caller.user_id)
            if repo.replace_targets(
                conn,
                rule_id=rule_id,
                scope_id=scope_id,
                prom_ids=_uuids(compiled.target_prom_ids),
            ):
                raise AppError(409, "INVALID_STATE")
            row = repo.get_rule(conn, rule_id)
            targets = repo.list_targets(conn, [rule_id])
            if row is None:
                raise AppError(500, "INTERNAL_ERROR")
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="rule.create",
                object_type="rule",
                object_id=rule_id,
                request_id=request_id,
                result="SUCCESS",
                before=None,
                after=_audit_after(row, compiled.conditions),
            )
    except IntegrityError as exc:
        _reraise_integrity(exc)
    return _rule_payload(row, targets)


def get_rule(
    engine: Engine,
    caller: Principal,
    rule_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row, targets = _visible(conn, caller, rule_id)
    return _rule_payload(row, targets)


def patch_rule(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    rule_id: UUID,
    expected_version: int,
    changes: dict[str, Any],
    request_id: UUID,
) -> dict[str, Any]:
    if not changes:
        raise _invalid("body", "empty")
    try:
        with engine.begin() as conn:
            row = repo.lock_rule(conn, rule_id)
            if row is None or not allows(caller, "rule.manage", row["scope_id"]):
                raise AppError(404, "NOT_FOUND")
            if int(row["version"]) != expected_version:
                raise AppError(
                    409,
                    "VERSION_CONFLICT",
                    details={"current_version": int(row["version"])},
                )
            merged = _merged(row, changes)
            _reject_promql_in_tx(
                engine, caller, row["scope_id"], str(merged["mode"]), request_id, rule_id
            )
            promtool = (
                resolve_promtool(settings.promtool_path) if merged["mode"] == "PROMQL" else None
            )
            compiled, _proms = _prepare(conn, promtool=promtool, scope_id=row["scope_id"], **merged)
            version_id = uuid4()
            number = int(row["latest_version"]) + 1
            _insert_compiled(conn, compiled, rule_id, version_id, number, caller.user_id)
            updated = repo.update_draft(
                conn,
                rule_id=rule_id,
                expected_version=expected_version,
                name=compiled.name,
                enabled=compiled.enabled,
                latest_version=number,
                draft_version_id=version_id,
            )
            if updated is None:
                raise AppError(
                    409,
                    "VERSION_CONFLICT",
                    details={"current_version": expected_version},
                )
            if repo.replace_targets(
                conn,
                rule_id=rule_id,
                scope_id=row["scope_id"],
                prom_ids=_uuids(compiled.target_prom_ids),
            ):
                raise AppError(409, "INVALID_STATE")
            current = repo.get_rule(conn, rule_id)
            targets = repo.list_targets(conn, [rule_id])
            if current is None:
                raise AppError(500, "INTERNAL_ERROR")
            insert_audit(
                conn,
                scope_id=row["scope_id"],
                actor_id=caller.user_id,
                actor_type="USER",
                action="rule.update",
                object_type="rule",
                object_id=rule_id,
                request_id=request_id,
                result="SUCCESS",
                before=_audit_after(row),
                after=_audit_after(current),
            )
    except IntegrityError as exc:
        _reraise_integrity(exc)
    return _rule_payload(current, targets)


def list_versions(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    rule_id: UUID,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        _visible(conn, caller, rule_id)
        rows, total = repo.list_versions(
            conn,
            rule_id=rule_id,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        as_of = db_now(conn)
    payloads = [_version_payload(row) for row in rows]
    return _page(payloads, total, page, page_size, as_of, settings.business_tz)


def get_version(
    engine: Engine,
    caller: Principal,
    rule_id: UUID,
    version_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        _visible(conn, caller, rule_id)
        row = repo.get_version(conn, rule_id, version_id)
    if row is None:
        raise AppError(404, "NOT_FOUND")
    return _version_payload(row)


def diff_versions(
    engine: Engine,
    caller: Principal,
    rule_id: UUID,
    left_id: UUID,
    right_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        _visible(conn, caller, rule_id)
        left = repo.get_version(conn, rule_id, left_id)
        right = repo.get_version(conn, rule_id, right_id)
    if left is None or right is None:
        raise AppError(404, "NOT_FOUND")
    return {
        "left_version_id": left_id,
        "right_version_id": right_id,
        "changes": diff_documents(_version_document(left), _version_document(right)),
    }


def preview_rule(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    scope_id: UUID,
    name: str,
    target_prom_ids: list[UUID],
    resource_ids: list[UUID],
    mode: str,
    metric: str | None,
    operator: str | None,
    threshold: str | None,
    expr: str | None,
    for_seconds: int,
    severity: str,
    labels: dict[str, str],
    annotations: dict[str, str],
    aggregation_label: str | None,
    enabled: bool,
    rule_id: UUID | None,
    request_id: UUID,
    conditions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require(engine, caller, "rule.manage", scope_id, request_id, "rule.preview.denied")
    _reject_promql(engine, caller, scope_id, mode, request_id, rule_id)
    promtool = resolve_promtool(settings.promtool_path) if mode == "PROMQL" else None
    with engine.connect() as conn:
        compiled, proms = _prepare(
            conn,
            scope_id=scope_id,
            name=name,
            mode=mode,
            metric=metric,
            operator=operator,
            threshold=threshold,
            expr=expr,
            for_seconds=for_seconds,
            severity=severity,
            labels=labels,
            annotations=annotations,
            aggregation_label=aggregation_label,
            enabled=enabled,
            resource_ids=resource_ids,
            target_prom_ids=target_prom_ids,
            promtool=promtool,
            conditions=conditions,
        )
        previous: dict[str, Any] | None = None
        stable: str | None = None
        if rule_id is not None:
            current = repo.get_rule(conn, rule_id)
            if current is None or current["scope_id"] != scope_id:
                raise AppError(404, "NOT_FOUND")
            if not allows(caller, "rule.manage", current["scope_id"]):
                raise AppError(404, "NOT_FOUND")
            previous = _version_document(current)
            stable = str(current["stable_alertname"])
        as_of = db_now(conn)
    _reject_promql(engine, caller, scope_id, compiled.mode, request_id, rule_id)
    evaluated = preview_engine.evaluate(probe, settings, proms, compiled.expr)
    document = compiled.document()
    changes = diff_documents(previous, document) if previous is not None else []
    return {
        "canonical_expr": compiled.expr,
        "matched_resource_count": len(compiled.resource_ids),
        "matched_target_count": len(proms),
        "samples": evaluated["samples"],
        "sample_state": evaluated["sample_state"],
        "normalized_diff": changes,
        "warnings": evaluated["warnings"],
        "preview_hash": document_hash(document),
        "expires_at": as_of + _PREVIEW_TTL,
        "config_revisions": [
            {"prom_id": prom["id"], "config_epoch": int(prom["config_epoch"])} for prom in proms
        ],
        "stable_alertname": stable,
    }


def _prepare(
    conn: Any,
    *,
    scope_id: UUID,
    name: object,
    mode: object,
    metric: object,
    operator: object,
    threshold: object,
    expr: object,
    for_seconds: object,
    severity: object,
    labels: object,
    annotations: object,
    aggregation_label: object,
    enabled: object,
    resource_ids: list[UUID],
    target_prom_ids: list[UUID],
    promtool: str | None,
    conditions: object = None,
) -> tuple[CompiledDraft, list[dict[str, Any]]]:
    prom_ids = _unique("target_prom_ids", target_prom_ids)
    resources = _unique("resource_ids", resource_ids)
    if not prom_ids or len(prom_ids) > 8:
        raise _invalid("target_prom_ids", "range")
    if len(resources) > 50:
        raise _invalid("resource_ids", "range")
    proms = repo.load_proms(conn, scope_id, prom_ids)
    if len(proms) != len(prom_ids):
        raise _invalid("target_prom_ids", "not_in_scope")
    if mode in ("THRESHOLD", "COMPOUND") and not resources:
        raise _invalid("resource_ids", "required")
    known = repo.existing_resources(conn, scope_id, resources)
    if set(resources) - known:
        raise _invalid("resource_ids", "not_in_scope")
    pair_rows = repo.load_pairs(conn, scope_id, resources, prom_ids)
    covered = {row["resource_id"] for row in pair_rows}
    if mode in ("THRESHOLD", "COMPOUND") and set(resources) - covered:
        raise _invalid("resource_ids", "unmapped")
    pairs = tuple((str(row["job"]), str(row["instance"])) for row in pair_rows)
    compiled = compile_draft(
        scope_id=scope_id,
        name=name,
        mode=mode,
        metric=metric,
        operator=operator,
        threshold=threshold,
        expr=expr,
        for_seconds=for_seconds,
        severity=severity,
        labels=labels if isinstance(labels, dict) else labels,
        annotations=annotations if isinstance(annotations, dict) else annotations,
        aggregation_label=aggregation_label,
        enabled=enabled,
        resource_ids=resources,
        target_prom_ids=prom_ids,
        pairs=pairs,
        promtool=promtool,
        conditions=conditions,
    )
    return compiled, proms


def _insert_compiled(
    conn: Any,
    compiled: CompiledDraft,
    rule_id: UUID,
    version_id: UUID,
    number: int,
    author_id: UUID,
) -> None:
    repo.insert_version(
        conn,
        {
            "id": version_id,
            "rule_id": rule_id,
            "scope_id": compiled.scope_id,
            "number": number,
            "name": compiled.name,
            "mode": compiled.mode,
            "metric": compiled.metric,
            "operator": compiled.operator,
            "threshold": compiled.threshold,
            "conditions": compiled.conditions,
            "expr": compiled.expr,
            "for_seconds": compiled.for_seconds,
            "severity": compiled.severity,
            "labels": compiled.labels,
            "annotations": compiled.annotations,
            "aggregation_label": compiled.aggregation_label,
            "enabled": compiled.enabled,
            "resource_ids": list(compiled.resource_ids),
            "target_prom_ids": list(compiled.target_prom_ids),
            "content_hash": compiled.content_hash(),
            "author_id": author_id,
        },
    )


def _merged(row: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    conditions = row.get("conditions")
    if isinstance(conditions, str):
        conditions = json.loads(conditions)
    base = {
        "name": row["name"],
        "mode": row["mode"],
        "metric": row["metric"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "expr": row["expr"] if row["mode"] == "PROMQL" else None,
        "for_seconds": int(row["for_seconds"]),
        "severity": row["severity"],
        "labels": dict(row["labels"]),
        "annotations": dict(row["annotations"]),
        "aggregation_label": row["aggregation_label"],
        "enabled": bool(row["enabled"]),
        "conditions": conditions,
        "resource_ids": [UUID(str(item)) for item in row["resource_ids"]],
        "target_prom_ids": [UUID(str(item)) for item in row["target_prom_ids"]],
    }
    base.update(changes)
    if base["mode"] == "THRESHOLD":
        base["expr"] = None
    elif base["mode"] == "COMPOUND":
        # 切换到 COMPOUND：清除直编 expr 与残留的 THRESHOLD 三元字段，
        # 否则 compile 抛 unexpected（复审终审指出的回归）。
        base["expr"] = None
        base["metric"] = None
        base["operator"] = None
        base["threshold"] = None
    else:
        base["metric"] = None
        base["operator"] = None
        base["threshold"] = None
    return base


def _visible(
    conn: Any,
    caller: Principal,
    rule_id: UUID,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row = repo.get_rule(conn, rule_id)
    if row is None or not allows(caller, "rule.manage", row["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    return row, repo.list_targets(conn, [rule_id])


def _scopes(
    engine: Engine,
    caller: Principal,
    scope_id: UUID | None,
    request_id: UUID,
    action: str,
) -> list[UUID]:
    granted = [scope for permission, scope in caller.grant_pairs if permission == "rule.manage"]
    if scope_id is not None:
        if scope_id not in granted:
            _deny(engine, caller, request_id, action, scope_id, None)
        return [scope_id]
    if not granted:
        _deny(engine, caller, request_id, action, None, None)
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
        _deny(engine, caller, request_id, action, scope_id, None)


def _reject_promql(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    mode: object,
    request_id: UUID,
    rule_id: UUID | None,
) -> None:
    if mode == "PROMQL" and not allows(caller, "rule.promql", scope_id):
        _deny(engine, caller, request_id, "rule.promql.denied", scope_id, rule_id)


def _reject_promql_in_tx(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    mode: str,
    request_id: UUID,
    rule_id: UUID | None,
) -> None:
    _reject_promql(engine, caller, scope_id, mode, request_id, rule_id)


def _deny(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    action: str,
    scope_id: UUID | None,
    object_id: UUID | None,
) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type="rule",
            object_id=object_id,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")


def _rule_payload(row: dict[str, Any], targets: list[dict[str, Any]]) -> dict[str, Any]:
    document = _version_document(row)
    own = [item for item in targets if item["rule_id"] == row["id"]]
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "name": row["name"],
        "stable_alertname": row["stable_alertname"],
        "enabled": bool(row["enabled_desired"]),
        "latest_version": int(row["latest_version"]),
        "draft_version_id": row["draft_version_id"],
        "desired_version_id": row["desired_version_id"],
        "applied_version_id": row["applied_version_id"],
        "version": int(row["version"]),
        "mode": row["mode"],
        "metric": row["metric"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "conditions": row.get("conditions"),
        "expr": row["expr"],
        "for_seconds": int(row["for_seconds"]),
        "severity": row["severity"],
        "labels": dict(row["labels"]),
        "annotations": dict(row["annotations"]),
        "rendered_labels": _rendered_labels(row),
        "rendered_annotations": _rendered_annotations(row),
        "aggregation_label": row["aggregation_label"],
        "resource_ids": list(row["resource_ids"]),
        "target_prom_ids": list(row["target_prom_ids"]),
        "preview_hash": document_hash(document),
        "applied_versions": [
            {
                "prom_id": item["prom_id"],
                "version_id": item["applied_version_id"],
                "desired_version_id": item["desired_version_id"],
            }
            for item in own
        ],
    }


def _version_payload(row: dict[str, Any]) -> dict[str, Any]:
    conditions = row.get("conditions")
    if isinstance(conditions, str):
        conditions = json.loads(conditions)
    return {
        "id": row["id"],
        "rule_id": row["rule_id"],
        "scope_id": row["scope_id"],
        "number": int(row["number"]),
        "name": row["name"],
        "mode": row["mode"],
        "metric": row["metric"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "conditions": conditions,
        "expr": row["expr"],
        "for_seconds": int(row["for_seconds"]),
        "severity": row["severity"],
        "labels": dict(row["labels"]),
        "annotations": dict(row["annotations"]),
        "rendered_labels": _rendered_labels(row),
        "rendered_annotations": _rendered_annotations(row),
        "aggregation_label": row["aggregation_label"],
        "enabled": bool(row["enabled"]),
        "resource_ids": list(row["resource_ids"]),
        "target_prom_ids": list(row["target_prom_ids"]),
        "content_hash": row["content_hash"],
        "author_id": row["author_id"],
        "created_at": row["created_at"],
    }


def _version_document(row: dict[str, Any]) -> dict[str, Any]:
    number = row.get("version_number", row.get("number"))
    del number
    conditions = row.get("conditions")
    if isinstance(conditions, str):
        conditions = json.loads(conditions)
    return {
        "aggregation_label": row["aggregation_label"],
        "annotations": dict(row["annotations"]),
        "enabled": bool(row["enabled"]),
        "expr": row["expr"],
        "for_seconds": int(row["for_seconds"]),
        "conditions": conditions,
        "labels": dict(row["labels"]),
        "metric": row["metric"],
        "mode": row["mode"],
        "name": row["name"],
        "operator": row["operator"],
        "resource_ids": [str(item) for item in row["resource_ids"]],
        "scope_id": str(row["scope_id"]),
        "severity": row["severity"],
        "target_prom_ids": [str(item) for item in row["target_prom_ids"]],
        "threshold": row["threshold"],
    }


def _rendered_labels(row: dict[str, Any]) -> dict[str, str]:
    rendered = dict(row["labels"])
    rendered["severity"] = str(row["severity"])
    rendered["platform_rule_id"] = str(row.get("rule_id") or row["id"])
    return rendered


def _rendered_annotations(row: dict[str, Any]) -> dict[str, str]:
    rendered = dict(row["annotations"])
    rendered.setdefault("summary", str(row["name"]))
    number = row.get("version_number", row.get("number"))
    rendered["platform_rule_version"] = str(number)
    return rendered


def _audit_after(row: dict[str, Any], conditions: Any = None) -> dict[str, Any]:
    # conditions 优先取调用方（CompiledDraft），否则回退行内值（rules 行含该列）。
    resolved = conditions if conditions is not None else row.get("conditions")
    return {
        "name": row["name"],
        "mode": row["mode"],
        "severity": row["severity"],
        "for_seconds": int(row["for_seconds"]),
        "enabled": bool(row["enabled"]),
        "expr": row["expr"],
        "conditions": resolved,
        "content_hash": row["content_hash"],
        "latest_version": int(row.get("latest_version") or row.get("version_number") or 0),
    }


def _unique(field: str, values: list[UUID]) -> list[UUID]:
    if any(not isinstance(item, UUID) for item in values):
        raise _invalid(field, "invalid")
    if len(values) != len(set(values)):
        raise _invalid(field, "duplicate")
    return sorted(values, key=lambda item: str(item))


def _uuids(values: tuple[str, ...]) -> list[UUID]:
    return [UUID(item) for item in values]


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


def _page(
    items: list[dict[str, Any]],
    total: int,
    page: int,
    page_size: int,
    as_of: Any,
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


def _reraise_integrity(exc: IntegrityError) -> None:
    if "uq_rules_scope_name" in str(exc):
        raise AppError(409, "NAME_CONFLICT") from exc
    raise exc


def _invalid(field: str, reason: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": reason}]},
    )
