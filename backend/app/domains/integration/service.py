"""Prometheus 接入服务。外部拨号发生在数据库事务之外。DD-07 仍是 Proposed。"""

from __future__ import annotations

import json
import re
import time
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.integration.adapter_factory import make_adapter
from app.domains.integration.policy import (
    authorize_endpoint,
    authorize_instance,
    parse_allowlist,
    parse_cidrs,
)
from app.domains.integration.probe import Probe, ProbeResponse
from app.domains.integration.render import render_scrape_config
from app.domains.integration.repository import (
    artifact_revision,
    bump_epoch,
    cas_config_state,
    claim_cluster_version,
    db_now,
    get_cluster,
    get_target,
    insert_artifact,
    insert_cluster,
    insert_fence_event,
    insert_mapping,
    insert_scope_link,
    insert_state,
    insert_target,
    list_checks,
    list_clusters,
    list_targets,
    lock_cluster,
    mark_ready,
    next_revision,
    passing_steps,
    patch_cluster,
    scope_ids,
    set_status,
    update_state,
    upsert_check,
    upsert_health,
)

_SOURCE = re.compile(r"^[a-z][a-z0-9._-]{1,63}$")
_JOB = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,62}$")
_LABEL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_SECRET = re.compile(r"^secret://[a-z0-9][a-z0-9._/-]{0,80}$")
_STEPS = frozenset({"connectivity", "mapping", "publish", "scrape_up"})


def list_integrations(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    status: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    selected = _selected_scopes(engine, caller, scope_id, request_id, "integration.list")
    with engine.connect() as conn:
        rows, total = list_clusters(
            conn,
            scope_ids_filter=selected,
            status=status,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        items = []
        for row in rows:
            loaded = get_cluster(conn, row["id"])
            if loaded is not None:
                items.append(_payload(conn, loaded))
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_integration(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    scope_id: UUID,
    logical_source_id: str,
    name: str,
    query_endpoint: str,
    credential_ref: str | None,
    scrape_interval_seconds: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require_scope(engine, caller, "integration.manage", scope_id, request_id, "integration.create")
    source = _source(logical_source_id)
    display = _name(name)
    secret = _secret(credential_ref)
    endpoint = _endpoint(settings, query_endpoint)
    health = probe.request(
        endpoint,
        "GET",
        "/-/healthy",
        ca_file=_ca_file(settings),
        timeout=settings.prom_http_timeout_seconds,
    )
    _raise_probe(health, ambiguous_ok=False)
    prom_id = uuid4()
    locator = f"clusters/{prom_id}/live/prometheus.yml"
    with engine.begin() as conn:
        try:
            insert_cluster(
                conn,
                {
                    "id": prom_id,
                    "logical_source_id": source,
                    "name": display,
                    "query_endpoint": endpoint.url,
                    "credential_ref": secret,
                    "config_locator_ref": locator,
                    "scrape_interval_seconds": scrape_interval_seconds,
                },
            )
        except IntegrityError as exc:
            raise AppError(409, "SOURCE_CONFLICT") from exc
        insert_scope_link(conn, link_id=uuid4(), scope_id=scope_id, prom_id=prom_id)
        insert_state(conn, prom_id)
        upsert_check(
            conn,
            prom_id=prom_id,
            config_epoch=1,
            step="connectivity",
            result="PASS",
            error_code=None,
            detail={"pinned_ip": endpoint.pinned_ip},
        )
        row = get_cluster(conn, prom_id)
        if row is None:
            raise AppError(500, "INTERNAL_ERROR")
        body = _payload(conn, row)
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="integration.create",
            object_type="prom_cluster",
            object_id=prom_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after=_audit_after(body),
        )
        return body


def get_integration(
    engine: Engine,
    caller: Principal,
    prom_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = get_cluster(conn, prom_id)
        if row is None or not _can_see(caller, scope_ids(conn, prom_id)):
            raise AppError(404, "NOT_FOUND")
        return _payload(conn, row)


def patch_integration(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    prom_id: UUID,
    version: int,
    name: str | None,
    query_endpoint: str | None,
    credential_ref: str | None,
    credential_set: bool,
    scrape_interval_seconds: int | None,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        current = get_cluster(conn, prom_id)
        scopes = [] if current is None else scope_ids(conn, current["id"])
    if current is None or not _can_see(caller, scopes):
        raise AppError(404, "NOT_FOUND")
    _require_scope(engine, caller, "integration.manage", scopes[0], request_id, "integration.patch")
    if current["config_state"] == "APPLYING":
        raise AppError(409, "INVALID_STATE", "已有发布正在进行")
    if current["blocked"] or current["status"] == "UNKNOWN":
        raise AppError(409, "UNKNOWN_BLOCKED")
    fields: dict[str, Any] = {}
    bump = False
    probed: Any = None
    if name is not None:
        fields["name"] = _name(name)
    if scrape_interval_seconds is not None and scrape_interval_seconds != int(
        current["scrape_interval_seconds"]
    ):
        fields["scrape_interval_seconds"] = scrape_interval_seconds
        bump = True
    if credential_set and credential_ref != current["credential_ref"]:
        fields["credential_ref"] = _secret(credential_ref)
        bump = True
    if query_endpoint is not None and query_endpoint.strip() != current["query_endpoint"]:
        probed = _endpoint(settings, query_endpoint)
        health = probe.request(
            probed,
            "GET",
            "/-/healthy",
            ca_file=_ca_file(settings),
            timeout=settings.prom_http_timeout_seconds,
        )
        _raise_probe(health, ambiguous_ok=False)
        fields["query_endpoint"] = probed.url
        bump = True
    if not fields:
        return get_integration(engine, caller, prom_id, request_id)
    with engine.begin() as conn:
        locked = lock_cluster(conn, prom_id)
        if locked is None:
            raise AppError(404, "NOT_FOUND")
        _reject_blocked(locked)
        if int(locked["version"]) != version:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(locked["version"])},
            )
        updated = patch_cluster(conn, prom_id=prom_id, version=version, fields=fields, bump=bump)
        if updated is None:
            fresh = get_cluster(conn, prom_id)
            current_version = None if fresh is None else int(fresh["version"])
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": current_version})
        if bump and probed is not None:
            upsert_check(
                conn,
                prom_id=prom_id,
                config_epoch=int(updated["config_epoch"]),
                step="connectivity",
                result="PASS",
                error_code=None,
                detail={"pinned_ip": probed.pinned_ip},
            )
        row = get_cluster(conn, prom_id)
        if row is None:
            raise AppError(404, "NOT_FOUND")
        body = _payload(conn, row)
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="integration.patch",
            object_type="prom_cluster",
            object_id=prom_id,
            request_id=request_id,
            result="SUCCESS",
            before={"version": version, "config_epoch": int(current["config_epoch"])},
            after=_audit_after(body),
        )
        return body


def run_check(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    prom_id: UUID,
    expected_epoch: int,
    step: str,
    request_id: UUID,
) -> dict[str, Any]:
    if step not in _STEPS:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "step", "reason": "invalid"}]},
        )
    with engine.connect() as conn:
        current = get_cluster(conn, prom_id)
        scopes = [] if current is None else scope_ids(conn, current["id"])
    if current is None or not _can_see(caller, scopes):
        raise AppError(404, "NOT_FOUND")
    _require_scope(engine, caller, "integration.manage", scopes[0], request_id, "integration.check")
    if current["blocked"] or current["status"] == "UNKNOWN":
        raise AppError(409, "UNKNOWN_BLOCKED")
    if int(current["config_epoch"]) != expected_epoch:
        raise AppError(
            409,
            "STALE_EPOCH",
            details={
                "config_epoch": int(current["config_epoch"]),
                "expected_epoch": expected_epoch,
            },
        )
    if step == "connectivity":
        outcome = _connectivity(settings, probe, str(current["query_endpoint"]))
    elif step == "mapping":
        with engine.connect() as conn:
            mapped = [
                item for item in list_targets(conn, prom_id) if item["mapping_id"] is not None
            ]
        outcome = (
            ("PASS", None, {"mappings": len(mapped)})
            if mapped
            else ("FAIL", "MAPPING_REQUIRED", {})
        )
    elif step == "publish":
        outcome = (
            ("PASS", None, {})
            if current["config_state"] == "SUCCEEDED" and current["applied_artifact_id"] is not None
            else ("FAIL", "NOT_PUBLISHED", {})
        )
    else:
        outcome = _scrape(
            settings, probe, str(current["query_endpoint"]), _instances(engine, prom_id)
        )
    result, error_code, detail = outcome
    with engine.begin() as conn:
        locked = lock_cluster(conn, prom_id)
        if locked is None:
            raise AppError(404, "NOT_FOUND")
        if int(locked["config_epoch"]) != expected_epoch or locked["blocked"]:
            raise AppError(
                409,
                "STALE_EPOCH" if not locked["blocked"] else "UNKNOWN_BLOCKED",
                details={
                    "config_epoch": int(locked["config_epoch"]),
                    "expected_epoch": expected_epoch,
                },
            )
        upsert_check(
            conn,
            prom_id=prom_id,
            config_epoch=expected_epoch,
            step=step,
            result=result,
            error_code=error_code,
            detail=detail,
        )
        if result == "PASS":
            _maybe_ready(conn, prom_id, expected_epoch)
        elif locked["status"] == "READY":
            set_status(conn, prom_id, expected_epoch, "DEGRADED")
        checks = list_checks(conn, prom_id, expected_epoch)
    found = next(item for item in checks if item["step"] == step)
    return _check_payload(found)


def create_target(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    prom_id: UUID,
    scope_id: UUID,
    job: str,
    instance: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require_scope(engine, caller, "integration.manage", scope_id, request_id, "integration.target")
    cleaned_job = _job(job)
    cleaned_instance = authorize_instance(instance, cidrs=parse_cidrs(settings.prom_allow_cidrs))
    target_id = uuid4()
    with engine.begin() as conn:
        locked = _locked_visible(conn, caller, prom_id)
        if scope_id not in scope_ids(conn, prom_id):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "scope_id", "reason": "unknown"}]},
            )
        _reject_blocked(locked)
        try:
            insert_target(
                conn,
                {
                    "id": target_id,
                    "prom_id": prom_id,
                    "scope_id": scope_id,
                    "job": cleaned_job,
                    "instance": cleaned_instance,
                },
            )
        except IntegrityError as exc:
            raise _mapping_conflict(prom_id, cleaned_job, cleaned_instance) from exc
        bumped = bump_epoch(conn, prom_id, int(locked["version"]))
        if bumped is None:
            raise AppError(409, "VERSION_CONFLICT")
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="integration.target",
            object_type="prom_target",
            object_id=target_id,
            request_id=request_id,
            result="SUCCESS",
            before={"config_epoch": int(locked["config_epoch"])},
            after={
                "job": cleaned_job,
                "instance": cleaned_instance,
                "config_epoch": int(bumped["config_epoch"]),
            },
        )
    return get_target_payload(engine, caller, prom_id, target_id)


def create_mapping(
    engine: Engine,
    caller: Principal,
    *,
    prom_id: UUID,
    target_id: UUID,
    map_label: str,
    request_id: UUID,
) -> dict[str, Any]:
    label = map_label.strip()
    if _LABEL.fullmatch(label) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "map_label", "reason": "invalid"}]},
        )
    with engine.connect() as conn:
        current = get_cluster(conn, prom_id)
        visible = [] if current is None else scope_ids(conn, prom_id)
        target = None if current is None else get_target(conn, prom_id, target_id)
    if current is None or target is None or not _can_see(caller, visible):
        raise AppError(404, "NOT_FOUND")
    _require_scope(
        engine, caller, "integration.manage", target["scope_id"], request_id, "integration.mapping"
    )
    mapping_id = uuid4()
    with engine.begin() as conn:
        locked = _locked_visible(conn, caller, prom_id)
        target = get_target(conn, prom_id, target_id)
        if target is None:
            raise AppError(404, "NOT_FOUND")
        if not allows(caller, "integration.manage", target["scope_id"]):
            raise AppError(403, "FORBIDDEN")
        _reject_blocked(locked)
        source_key = f"{target['job']}/{target['instance']}"
        try:
            insert_mapping(
                conn,
                {
                    "id": mapping_id,
                    "prom_id": prom_id,
                    "target_id": target_id,
                    "scope_id": target["scope_id"],
                    "source_key": source_key,
                    "map_label": label,
                },
            )
        except IntegrityError as exc:
            raise _mapping_conflict(prom_id, str(target["job"]), str(target["instance"])) from exc
        bumped = bump_epoch(conn, prom_id, int(locked["version"]))
        if bumped is None:
            raise AppError(409, "VERSION_CONFLICT")
        upsert_check(
            conn,
            prom_id=prom_id,
            config_epoch=int(bumped["config_epoch"]),
            step="mapping",
            result="PASS",
            error_code=None,
            detail={"source_key": source_key},
        )
        insert_audit(
            conn,
            scope_id=target["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="integration.mapping",
            object_type="prom_target_mapping",
            object_id=mapping_id,
            request_id=request_id,
            result="SUCCESS",
            before={"config_epoch": int(locked["config_epoch"])},
            after={
                "source_key": source_key,
                "map_label": label,
                "config_epoch": int(bumped["config_epoch"]),
            },
        )
        return {
            "id": str(mapping_id),
            "prom_id": str(prom_id),
            "target_id": str(target_id),
            "source_key": source_key,
            "map_label": label,
            "config_epoch": int(bumped["config_epoch"]),
        }


def list_target_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    prom_id: UUID,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = get_cluster(conn, prom_id)
        scopes = [] if row is None else scope_ids(conn, prom_id)
        if row is None or not _can_see(caller, scopes):
            raise AppError(404, "NOT_FOUND")
        rows = list_targets(conn, prom_id)
        as_of = db_now(conn)
    start = (page - 1) * page_size
    items = [_target_payload(item) for item in rows[start : start + page_size]]
    return _page(items, len(rows), page, page_size, as_of, settings.business_tz)


def publish_integration(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    prom_id: UUID,
    version: int,
    expected_epoch: int,
    expected_revision: int,
    request_id: UUID,
) -> dict[str, Any]:
    if settings.prom_config_backend == "file" and not settings.prom_config_root:
        raise AppError(503, "SERVICE_UNAVAILABLE", "未配置受控配置目录")
    with engine.connect() as conn:
        current = get_cluster(conn, prom_id)
        scopes = [] if current is None else scope_ids(conn, prom_id)
    if current is None or not scopes or not _can_see(caller, scopes):
        raise AppError(404, "NOT_FOUND")
    _require_scope(
        engine, caller, "integration.manage", scopes[0], request_id, "integration.publish"
    )
    _require_scope(engine, caller, "release.manage", scopes[0], request_id, "integration.publish")
    adapter = make_adapter(settings)
    with engine.begin() as conn:
        locked = _locked_visible(conn, caller, prom_id)
        scopes = scope_ids(conn, prom_id)
        if not allows(caller, "integration.manage", scopes[0]) or not allows(
            caller, "release.manage", scopes[0]
        ):
            raise AppError(403, "FORBIDDEN")
        _reject_blocked(locked)
        if int(locked["config_epoch"]) != expected_epoch:
            raise AppError(
                409,
                "STALE_EPOCH",
                details={
                    "config_epoch": int(locked["config_epoch"]),
                    "expected_epoch": expected_epoch,
                },
            )
        if int(locked["version"]) != version:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(locked["version"])},
            )
        if locked["config_state"] == "APPLYING":
            raise AppError(409, "INVALID_STATE", "已有发布正在进行")
        if claim_cluster_version(conn, prom_id, version) is None:
            fresh = get_cluster(conn, prom_id)
            current_version = None if fresh is None else int(fresh["version"])
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": current_version})
        applied = artifact_revision(conn, locked["applied_artifact_id"])
        if applied != expected_revision:
            raise AppError(409, "VERSION_CONFLICT", details={"current_revision": applied})
        mapped = [item for item in list_targets(conn, prom_id) if item["mapping_id"] is not None]
        if not mapped:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "targets", "reason": "empty"}]},
            )
        rendered = [
            {
                "job": item["job"],
                "instance": item["instance"],
                "target_id": str(item["id"]),
                "mapping_id": str(item["mapping_id"]),
                "map_label": item["map_label"],
            }
            for item in mapped
        ]
        content, digest, marker = render_scrape_config(
            logical_source_id=str(locked["logical_source_id"]),
            scrape_interval_seconds=int(locked["scrape_interval_seconds"]),
            targets=rendered,
        )
        revision = next_revision(conn, prom_id)
        artifact_id = uuid4()
        storage_ref = f"clusters/{prom_id}/revisions/{revision}/prometheus.yml"
        insert_artifact(
            conn,
            {
                "id": artifact_id,
                "prom_id": prom_id,
                "revision": revision,
                "sha256": digest,
                "marker": marker,
                "manifest": {"targets": rendered, "marker": marker},
                "storage_ref": storage_ref,
                "previous_artifact_id": locked["applied_artifact_id"],
                "created_by": caller.user_id,
            },
        )
        update_state(
            conn,
            prom_id,
            {"desired_artifact_id": artifact_id, "state": "APPLYING", "observed_hash": None},
        )
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="integration.publish",
            object_type="config_artifact",
            object_id=artifact_id,
            request_id=request_id,
            result="SUCCESS",
            before={"applied_revision": applied, "fence": int(locked["fence"])},
            after={"revision": revision, "sha256": digest, "phase": "intent"},
        )
        expected_fence = int(locked["fence"])
        endpoint_url = str(locked["query_endpoint"])
        scope_id = scopes[0]
    outcome = "FAIL"
    detail: dict[str, Any] = {}
    new_fence = expected_fence
    previous = b""
    live_written = False
    instances: list[str] = []
    try:
        endpoint = _endpoint(settings, endpoint_url)
        instances = [item["instance"] for item in rendered]
        with adapter.writer(prom_id):
            new_fence = adapter.write_revision(prom_id, revision, content, expected_fence)
            previous = adapter.stage_live(prom_id, content)
            live_written = True
            reload = probe.request(
                endpoint,
                "POST",
                "/-/reload",
                ca_file=_ca_file(settings),
                timeout=settings.prom_http_timeout_seconds,
            )
            if reload.ambiguous:
                outcome = "UNKNOWN"
                detail = {"reason": "reload"}
            elif reload.error_code is not None or reload.status not in {200, 204}:
                outcome = "FAIL"
                detail = {"reason": reload.error_code or "reload", "status": reload.status}
            else:
                outcome, detail = _verify_release(settings, probe, endpoint, marker, instances)
            if outcome != "OK":
                adapter.restore_live(prom_id, previous)
                if not _rollback_confirmed(settings, probe, endpoint, marker):
                    outcome = "UNKNOWN"
                    detail = {**detail, "rollback": "unconfirmed"}
            else:
                adapter.write_active(
                    prom_id,
                    {"revision": revision, "sha256": digest, "fence": new_fence, "marker": marker},
                )
    except AppError as exc:
        _finish_publish(
            engine,
            caller,
            prom_id=prom_id,
            scope_id=scope_id,
            artifact_id=artifact_id,
            epoch=expected_epoch,
            baseline_fence=expected_fence,
            fence=expected_fence,
            digest=digest,
            outcome="REJECTED",
            blocked=False,
            detail={"code": exc.code},
            instances=instances,
            request_id=request_id,
            revision=revision,
        )
        raise
    except Exception as exc:
        if not live_written and new_fence == expected_fence:
            _finish_publish(
                engine,
                caller,
                prom_id=prom_id,
                scope_id=scope_id,
                artifact_id=artifact_id,
                epoch=expected_epoch,
                baseline_fence=expected_fence,
                fence=expected_fence,
                digest=digest,
                outcome="REJECTED",
                blocked=False,
                detail={"reason": type(exc).__name__},
                instances=[],
                request_id=request_id,
                revision=revision,
            )
            raise
        restored = True
        try:
            adapter.restore_live(prom_id, previous)
        except Exception:
            restored = False
        _finish_publish(
            engine,
            caller,
            prom_id=prom_id,
            scope_id=scope_id,
            artifact_id=artifact_id,
            epoch=expected_epoch,
            baseline_fence=expected_fence,
            fence=new_fence,
            digest=digest,
            outcome="UNKNOWN",
            blocked=True,
            detail={"reason": type(exc).__name__, "restored": restored},
            instances=instances,
            request_id=request_id,
            revision=revision,
        )
        raise
    _finish_publish(
        engine,
        caller,
        prom_id=prom_id,
        scope_id=scope_id,
        artifact_id=artifact_id,
        epoch=expected_epoch,
        baseline_fence=expected_fence,
        fence=new_fence,
        digest=digest,
        outcome=outcome,
        blocked=outcome == "UNKNOWN",
        detail=detail,
        instances=instances,
        request_id=request_id,
        revision=revision,
    )
    if outcome == "UNKNOWN":
        raise AppError(409, "UNKNOWN_BLOCKED", details={"fence": new_fence, "revision": revision})
    if outcome != "OK":
        raise AppError(502, "VERIFY_FAILED", details=detail)
    return get_integration(engine, caller, prom_id, request_id)


def get_target_payload(
    engine: Engine,
    caller: Principal,
    prom_id: UUID,
    target_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        if not _can_see(caller, scope_ids(conn, prom_id)):
            raise AppError(404, "NOT_FOUND")
        rows = list_targets(conn, prom_id)
    for item in rows:
        if item["id"] == target_id:
            return _target_payload(item)
    raise AppError(404, "NOT_FOUND")


def _finish_publish(
    engine: Engine,
    caller: Principal,
    *,
    prom_id: UUID,
    scope_id: UUID,
    artifact_id: UUID,
    epoch: int,
    baseline_fence: int,
    fence: int,
    digest: str,
    outcome: str,
    blocked: bool,
    detail: dict[str, Any],
    instances: list[str],
    request_id: UUID,
    revision: int,
) -> None:
    state_name = {"OK": "SUCCEEDED", "UNKNOWN": "UNKNOWN", "FAIL": "FAILED", "REJECTED": "FAILED"}[
        outcome
    ]
    event_outcome = {"OK": "OK", "UNKNOWN": "UNKNOWN", "FAIL": "FAIL", "REJECTED": "REJECTED"}[
        outcome
    ]
    with engine.begin() as conn:
        locked = lock_cluster(conn, prom_id)
        if locked is None:
            raise AppError(404, "NOT_FOUND")
        current_fence = int(locked["fence"])
        owns = current_fence == baseline_fence and locked["config_state"] == "APPLYING"
        decreases_fence = outcome != "REJECTED" and fence < baseline_fence
        if not owns or decreases_fence:
            stale_detail = {**detail, "stale": True, "current_fence": current_fence}
            _append_fence_audit(
                conn,
                caller,
                prom_id=prom_id,
                scope_id=scope_id,
                artifact_id=artifact_id,
                request_id=request_id,
                revision=revision,
                fence=current_fence,
                outcome="REJECTED",
                event_outcome="REJECTED",
                detail=stale_detail,
            )
            return
        same_epoch = int(locked["config_epoch"]) == epoch
        applied_id = (
            artifact_id if outcome == "OK" and same_epoch else locked["applied_artifact_id"]
        )
        values: dict[str, Any] = {
            "blocked": blocked,
            "state": state_name,
            "desired_artifact_id": artifact_id,
            "applied_artifact_id": applied_id,
            "observed_hash": digest if outcome == "OK" else locked["observed_hash"],
        }
        # REJECTED 不写 fence，避免把已成功的代次退回预期旧值。
        if outcome != "REJECTED" and fence > baseline_fence:
            values["fence"] = fence
        if outcome == "OK":
            values["last_verified_at"] = db_now(conn)
        if cas_config_state(conn, prom_id, baseline_fence=baseline_fence, values=values) != 1:
            _append_fence_audit(
                conn,
                caller,
                prom_id=prom_id,
                scope_id=scope_id,
                artifact_id=artifact_id,
                request_id=request_id,
                revision=revision,
                fence=current_fence,
                outcome="REJECTED",
                event_outcome="REJECTED",
                detail={**detail, "stale": True, "current_fence": current_fence},
            )
            return
        _append_fence_audit(
            conn,
            caller,
            prom_id=prom_id,
            scope_id=scope_id,
            artifact_id=artifact_id,
            request_id=request_id,
            revision=revision,
            fence=fence if outcome != "REJECTED" else current_fence,
            outcome=outcome,
            event_outcome=event_outcome,
            detail=detail,
        )
        if same_epoch and outcome == "OK":
            upsert_check(
                conn,
                prom_id=prom_id,
                config_epoch=epoch,
                step="publish",
                result="PASS",
                error_code=None,
                detail={"revision": revision, "sha256": digest},
            )
            scrape_ok = all(str(detail.get("up", {}).get(item)) == "1" for item in instances)
            upsert_check(
                conn,
                prom_id=prom_id,
                config_epoch=epoch,
                step="scrape_up",
                result="PASS" if scrape_ok else "FAIL",
                error_code=None if scrape_ok else "UP_FAILED",
                detail={"up": detail.get("up", {})},
            )
            for target in list_targets(conn, prom_id):
                if target["mapping_id"] is None:
                    continue
                value = str(detail.get("up", {}).get(target["instance"], ""))
                upsert_health(
                    conn,
                    prom_id=prom_id,
                    target_id=target["id"],
                    config_epoch=epoch,
                    status="UP" if value == "1" else "DOWN",
                    up_value=value or None,
                    detail={"instance": target["instance"]},
                )
            if scrape_ok:
                _maybe_ready(conn, prom_id, epoch)
            else:
                set_status(conn, prom_id, epoch, "DEGRADED")
        elif same_epoch and outcome == "UNKNOWN":
            set_status(conn, prom_id, epoch, "UNKNOWN")
        elif same_epoch and outcome == "FAIL":
            upsert_check(
                conn,
                prom_id=prom_id,
                config_epoch=epoch,
                step="publish",
                result="FAIL",
                error_code="VERIFY_FAILED",
                detail=detail,
            )
            set_status(conn, prom_id, epoch, "DEGRADED")


def _append_fence_audit(
    conn: Any,
    caller: Principal,
    *,
    prom_id: UUID,
    scope_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    revision: int,
    fence: int,
    outcome: str,
    event_outcome: str,
    detail: dict[str, Any],
) -> None:
    insert_fence_event(
        conn,
        {
            "prom_id": prom_id,
            "fence": fence,
            "artifact_id": artifact_id,
            "phase": "verify" if outcome not in {"REJECTED"} else "apply",
            "outcome": event_outcome,
            "detail": detail,
        },
    )
    insert_audit(
        conn,
        scope_id=scope_id,
        actor_id=caller.user_id,
        actor_type="USER",
        action="integration.publish.verify",
        object_type="config_artifact",
        object_id=artifact_id,
        request_id=request_id,
        result="SUCCESS" if outcome == "OK" else "FAILURE",
        before=None,
        after={
            "outcome": outcome,
            "fence": fence,
            "revision": revision,
            "stale": bool(detail.get("stale")),
        },
    )


def _rollback_confirmed(settings: Settings, probe: Probe, endpoint: Any, marker: str) -> bool:
    reload = probe.request(
        endpoint,
        "POST",
        "/-/reload",
        ca_file=_ca_file(settings),
        timeout=settings.prom_http_timeout_seconds,
    )
    if reload.ambiguous or reload.error_code is not None or reload.status not in {200, 204}:
        return False
    config = probe.request(
        endpoint,
        "GET",
        "/api/v1/status/config",
        ca_file=_ca_file(settings),
        timeout=settings.prom_http_timeout_seconds,
    )
    if config.ambiguous or config.error_code is not None or config.status != 200:
        return False
    if marker and marker in _config_text(config.body):
        return False
    return True


def _verify_release(
    settings: Settings,
    probe: Probe,
    endpoint: Any,
    marker: str,
    instances: list[str],
) -> tuple[str, dict[str, Any]]:
    last: dict[str, Any] = {}
    for attempt in range(settings.prom_verify_attempts):
        config = probe.request(
            endpoint,
            "GET",
            "/api/v1/status/config",
            ca_file=_ca_file(settings),
            timeout=settings.prom_http_timeout_seconds,
        )
        query = probe.request(
            endpoint,
            "GET",
            "/api/v1/query?query=up",
            ca_file=_ca_file(settings),
            timeout=settings.prom_http_timeout_seconds,
        )
        if config.ambiguous or query.ambiguous:
            return "UNKNOWN", {"reason": "verify"}
        if config.error_code in {"TLS_VERIFY_FAILED", "REDIRECT_REJECTED"} or query.error_code in {
            "TLS_VERIFY_FAILED",
            "REDIRECT_REJECTED",
        }:
            return "FAIL", {"reason": config.error_code or query.error_code}
        ups = _up_map(query.body)
        marker_ok = bool(marker) and marker in _config_text(config.body)
        last = {"marker": marker_ok, "up": ups}
        if instances and marker_ok and all(ups.get(item) == "1" for item in instances):
            return "OK", last
        if attempt + 1 < settings.prom_verify_attempts:
            time.sleep(settings.prom_verify_interval_seconds)
    return "FAIL", last


def _connectivity(
    settings: Settings, probe: Probe, url: str
) -> tuple[str, str | None, dict[str, Any]]:
    try:
        endpoint = _endpoint(settings, url)
    except AppError as exc:
        return "FAIL", exc.code, exc.details
    response = probe.request(
        endpoint,
        "GET",
        "/-/healthy",
        ca_file=_ca_file(settings),
        timeout=settings.prom_http_timeout_seconds,
    )
    if response.ambiguous:
        return "FAIL", "UPSTREAM_TIMEOUT", {}
    if response.error_code is not None or response.status != 200:
        return "FAIL", response.error_code or "UPSTREAM_ERROR", {"status": response.status}
    return "PASS", None, {"pinned_ip": endpoint.pinned_ip}


def _scrape(
    settings: Settings,
    probe: Probe,
    url: str,
    instances: list[str],
) -> tuple[str, str | None, dict[str, Any]]:
    if not instances:
        return "FAIL", "UP_FAILED", {"up": {}}
    endpoint = _endpoint(settings, url)
    last: dict[str, Any] = {}
    for attempt in range(settings.prom_verify_attempts):
        query = probe.request(
            endpoint,
            "GET",
            "/api/v1/query?query=up",
            ca_file=_ca_file(settings),
            timeout=settings.prom_http_timeout_seconds,
        )
        if query.ambiguous:
            return "FAIL", "UPSTREAM_TIMEOUT", {"reason": "ambiguous"}
        ups = _up_map(query.body)
        last = {"up": ups, "status": query.status, "error_code": query.error_code}
        if all(ups.get(item) == "1" for item in instances):
            return "PASS", None, {"up": ups}
        if attempt + 1 < settings.prom_verify_attempts:
            time.sleep(settings.prom_verify_interval_seconds)
    return "FAIL", "UP_FAILED", last


def _config_text(body: bytes) -> str:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return body.decode("utf-8", errors="replace")
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, dict) and isinstance(data.get("yaml"), str):
        return data["yaml"]
    return body.decode("utf-8", errors="replace")


def _up_map(body: bytes) -> dict[str, str]:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return {}
    data = payload.get("data") if isinstance(payload, dict) else None
    result = data.get("result") if isinstance(data, dict) else None
    found: dict[str, str] = {}
    if not isinstance(result, list):
        return found
    for item in result:
        if not isinstance(item, dict):
            continue
        metric = item.get("metric")
        value = item.get("value")
        if not isinstance(metric, dict) or not isinstance(value, list) or len(value) < 2:
            continue
        instance = metric.get("instance")
        if isinstance(instance, str):
            found[instance] = str(value[1])
    return found


def _instances(engine: Engine, prom_id: UUID) -> list[str]:
    with engine.connect() as conn:
        return [
            str(item["instance"])
            for item in list_targets(conn, prom_id)
            if item["mapping_id"] is not None and item["enabled"]
        ]


def _maybe_ready(conn: Any, prom_id: UUID, epoch: int) -> None:
    if _STEPS <= passing_steps(conn, prom_id, epoch):
        mark_ready(conn, prom_id, epoch)


def _endpoint(settings: Settings, url: str) -> Any:
    return authorize_endpoint(
        url,
        allowlist=parse_allowlist(settings.prom_allowlist),
        cidrs=parse_cidrs(settings.prom_allow_cidrs),
    )


def _ca_file(settings: Settings) -> str | None:
    return settings.prom_ca_file or None


def _raise_probe(response: ProbeResponse, *, ambiguous_ok: bool) -> None:
    if response.ambiguous and not ambiguous_ok:
        raise AppError(504, "UPSTREAM_TIMEOUT")
    if response.error_code == "TLS_VERIFY_FAILED":
        raise AppError(422, "TLS_VERIFY_FAILED")
    if response.error_code == "REDIRECT_REJECTED":
        raise AppError(
            422,
            "ENDPOINT_REJECTED",
            details={"errors": [{"field": "query_endpoint", "reason": "redirect"}]},
        )
    if response.error_code == "UPSTREAM_TIMEOUT":
        raise AppError(504, "UPSTREAM_TIMEOUT")
    if response.error_code is not None or response.status != 200:
        raise AppError(502, "UPSTREAM_ERROR")


def _payload(conn: Any, row: dict[str, Any]) -> dict[str, Any]:
    checks = [
        _check_payload(item) for item in list_checks(conn, row["id"], int(row["config_epoch"]))
    ]
    return {
        "id": str(row["id"]),
        "logical_source_id": row["logical_source_id"],
        "name": row["name"],
        "query_endpoint": row["query_endpoint"],
        "credential_ref": row["credential_ref"],
        "adapter_type": row["adapter_type"],
        "config_epoch": int(row["config_epoch"]),
        "ready_epoch": None if row["ready_epoch"] is None else int(row["ready_epoch"]),
        "status": row["status"],
        "scrape_interval_seconds": int(row["scrape_interval_seconds"]),
        "version": int(row["version"]),
        "scope_ids": [str(item) for item in scope_ids(conn, row["id"])],
        "checks": checks,
        "config_state": {
            "fence": int(row["fence"]),
            "blocked": bool(row["blocked"]),
            "state": row["config_state"],
            "applied_revision": artifact_revision(conn, row["applied_artifact_id"]),
            "desired_revision": artifact_revision(conn, row["desired_artifact_id"]),
        },
    }


def _check_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "epoch": int(item["config_epoch"]),
        "step": item["step"],
        "ok": item["result"] == "PASS",
        "error_code": item["error_code"],
        "detail": item["detail"] or {},
        "checked_at": item["checked_at"],
    }


def _target_payload(item: dict[str, Any]) -> dict[str, Any]:
    mapping = None
    if item["mapping_id"] is not None:
        mapping = {
            "id": str(item["mapping_id"]),
            "source_key": item["source_key"],
            "map_label": item["map_label"],
        }
    return {
        "id": str(item["id"]),
        "prom_id": str(item["prom_id"]),
        "scope_id": str(item["scope_id"]),
        "job": item["job"],
        "instance": item["instance"],
        "enabled": bool(item["enabled"]),
        "version": int(item["version"]),
        "mapping": mapping,
    }


def _audit_after(body: dict[str, Any]) -> dict[str, Any]:
    copied = dict(body)
    copied.pop("credential_ref", None)
    copied["credential_ref_set"] = body.get("credential_ref") is not None
    return copied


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


def _selected_scopes(
    engine: Engine,
    caller: Principal,
    scope_id: UUID | None,
    request_id: UUID,
    action: str,
) -> list[UUID]:
    granted = _granted(caller, "integration.manage")
    if scope_id is not None:
        if scope_id not in granted:
            _deny(engine, caller, request_id, action, "prom_cluster", None)
        return [scope_id]
    if not granted:
        _deny(engine, caller, request_id, action, "prom_cluster", None)
    return granted


def _granted(caller: Principal, permission: str) -> list[UUID]:
    return [scope for perm, scope in caller.grant_pairs if perm == permission]


def _can_see(caller: Principal, scopes: list[UUID]) -> bool:
    return any(allows(caller, "integration.manage", scope) for scope in scopes)


def _require_scope(
    engine: Engine,
    caller: Principal,
    permission: str,
    scope_id: UUID,
    request_id: UUID,
    action: str,
) -> None:
    if not allows(caller, permission, scope_id):
        _deny(engine, caller, request_id, action, "prom_cluster", None)


def _locked_visible(conn: Any, caller: Principal, prom_id: UUID) -> dict[str, Any]:
    locked = lock_cluster(conn, prom_id)
    if locked is None or not _can_see(caller, scope_ids(conn, prom_id)):
        raise AppError(404, "NOT_FOUND")
    return locked


def _reject_blocked(locked: dict[str, Any]) -> None:
    if locked["config_state"] == "APPLYING":
        raise AppError(409, "INVALID_STATE", "已有发布正在进行")
    if locked["blocked"] or locked["status"] == "UNKNOWN" or locked["config_state"] == "UNKNOWN":
        raise AppError(409, "UNKNOWN_BLOCKED")


def _deny(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    action: str,
    object_type: str,
    object_id: UUID | None,
) -> None:
    _write_denial(engine, caller, request_id, action, object_type, object_id)
    raise AppError(403, "FORBIDDEN")


def _write_denial(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    action: str,
    object_type: str,
    object_id: UUID | None,
) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type=object_type,
            object_id=object_id,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )


def _mapping_conflict(prom_id: UUID, job: str, instance: str) -> AppError:
    return AppError(
        409,
        "MAPPING_CONFLICT",
        details={"prom_id": str(prom_id), "job": job, "instance": instance},
    )


def _source(value: str) -> str:
    cleaned = value.strip().lower()
    if _SOURCE.fullmatch(cleaned) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "logical_source_id", "reason": "invalid"}]},
        )
    return cleaned


def _name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 128 or any(ord(char) < 32 for char in cleaned):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "name", "reason": "invalid"}]},
        )
    return cleaned


def _secret(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if _SECRET.fullmatch(value) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "credential_ref", "reason": "invalid"}]},
        )
    return value


def _job(value: str) -> str:
    cleaned = value.strip()
    if _JOB.fullmatch(cleaned) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "job", "reason": "invalid"}]},
        )
    return cleaned
