"""规则发布、回滚与 UNKNOWN 对账。外部写入以文件 fence/CAS 为准，不靠数据库租约。"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.integration.adapter import ConfigAdapter
from app.domains.integration.adapter_factory import make_adapter
from app.domains.integration.policy import authorize_endpoint, parse_allowlist, parse_cidrs
from app.domains.integration.probe import Probe, ProbeResponse
from app.domains.rule import release_repository as store
from app.domains.rule import repository as rule_repo
from app.domains.rule.artifact import (
    EMPTY_HASH,
    ManagedRule,
    RenderedArtifact,
    check_rules,
    parse_managed_yaml,
    release_document,
    render_rules,
    rules_match,
)
from app.domains.rule.service import _version_document
from app.domains.rule.templates import document_hash

logger = logging.getLogger("opspulse.rule_release")

# 测试在提交 PENDING 之后、外部写入之前插入对账或崩溃。生产路径保持为空。
before_apply: Callable[[UUID, UUID], None] | None = None

_OPEN = frozenset({"PENDING", "WRITING", "RELOADING", "VERIFYING", "UNKNOWN"})
_TERMINAL = frozenset({"APPLIED", "FAILED", "UNKNOWN"})


def _intake_is_unknown(code: str, written: bool) -> bool:
    """k8s 适配器（UNKNOWN）与文件适配器（UNKNOWN_BLOCKED）的接缝归一。"""
    return written or code in ("UNKNOWN_BLOCKED", "UNKNOWN")


@dataclass
class TargetPlan:
    prom_id: UUID
    endpoint: str
    artifact: RenderedArtifact
    supplied_fence: int | None
    supplied_hash: str | None
    prefailed: str | None = None


def publish_rule(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    rule_id: UUID,
    expected_version: int,
    version_id: UUID,
    preview_hash: str,
    expectations: dict[UUID, tuple[int, str]] | None,
    request_id: UUID,
) -> dict[str, Any]:
    return _release(
        engine,
        settings,
        caller,
        probe,
        rule_id=rule_id,
        expected_version=expected_version,
        version_id=version_id,
        preview_hash=preview_hash,
        expectations=expectations,
        request_id=request_id,
        release_type="publish",
        action="rule.publish",
    )


def rollback_rule(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    rule_id: UUID,
    expected_version: int,
    version_id: UUID,
    expectations: dict[UUID, tuple[int, str]] | None,
    request_id: UUID,
) -> dict[str, Any]:
    return _release(
        engine,
        settings,
        caller,
        probe,
        rule_id=rule_id,
        expected_version=expected_version,
        version_id=version_id,
        preview_hash=None,
        expectations=expectations,
        request_id=request_id,
        release_type="rollback",
        action="rule.rollback",
    )


def list_rule_releases(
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
        _visible_release(conn, caller, rule_id)
        rows, total = store.list_releases(
            conn, rule_id=rule_id, limit=page_size, offset=(page - 1) * page_size
        )
        payloads = [_payload(conn, row) for row in rows]
        as_of = store.db_now(conn)
    return {
        "items": payloads,
        "total": total,
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": settings.business_tz,
    }


def get_release(
    engine: Engine,
    caller: Principal,
    release_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row = _visible_release_row(conn, caller, release_id)
        return _payload(conn, row)


def reconcile_release(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    release_id: UUID,
    prom_ids: list[UUID] | None,
    request_id: UUID,
) -> dict[str, Any]:
    if settings.prom_config_backend == "file" and not settings.prom_config_root:
        raise AppError(503, "SERVICE_UNAVAILABLE", "未配置受控配置目录")
    adapter = make_adapter(settings)
    with engine.connect() as conn:
        _visible_release_row(conn, caller, release_id)
        targets = store.list_targets(conn, release_id)
    selected = targets
    if prom_ids is not None:
        wanted = set(prom_ids)
        known = {item["prom_id"] for item in targets}
        if not wanted or wanted - known:
            raise AppError(
                422, "VALIDATION_ERROR", details={"field": "prom_ids", "reason": "unknown"}
            )
        selected = [item for item in targets if item["prom_id"] in wanted]
    for target in selected:
        if str(target["status"]) not in _OPEN:
            continue
        _reconcile_target(
            engine,
            settings,
            probe,
            adapter,
            target,
            actor_id=caller.user_id,
            actor_type="USER",
            request_id=request_id,
        )
    with engine.begin() as conn:
        fresh = store.get_release(conn, release_id)
        if fresh is None:
            raise AppError(404, "NOT_FOUND")
        insert_audit(
            conn,
            scope_id=fresh["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="rule.reconcile",
            object_type="rule_release",
            object_id=release_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"prom_ids": [str(item["prom_id"]) for item in selected]},
        )
        return _payload(conn, fresh)


def reconcile_pending(engine: Engine, settings: Settings, probe: Probe) -> int:
    if settings.prom_config_backend == "file" and not settings.prom_config_root:
        return 0
    adapter = make_adapter(settings)
    with engine.connect() as conn:
        rows = store.open_targets(conn)
    handled = 0
    for target in rows:
        try:
            _reconcile_target(
                engine,
                settings,
                probe,
                adapter,
                target,
                actor_id=None,
                actor_type="SYSTEM",
                request_id=uuid4(),
            )
            handled += 1
        except Exception as exc:
            logger.warning("rule_reconcile_failed error_type=%s", type(exc).__name__)
    return handled


def _release(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    rule_id: UUID,
    expected_version: int,
    version_id: UUID,
    preview_hash: str | None,
    expectations: dict[UUID, tuple[int, str]] | None,
    request_id: UUID,
    release_type: str,
    action: str,
) -> dict[str, Any]:
    if settings.prom_config_backend == "file" and not settings.prom_config_root:
        raise AppError(503, "SERVICE_UNAVAILABLE", "未配置受控配置目录")
    adapter = make_adapter(settings)
    prom_ids = sorted(_version_prom_ids(engine, rule_id, version_id), key=str)
    # 咨询锁使用独立连接，避免占满 API 连接池后再开事务。
    lock_engine = _lock_engine(settings)
    leases: list[store.PromLease] = []
    try:
        for prom_id in prom_ids:
            leases.append(store.PromLease(lock_engine, prom_id))
        with engine.begin() as conn:
            release_id, plans = _persist(
                conn,
                caller,
                rule_id=rule_id,
                expected_version=expected_version,
                version_id=version_id,
                preview_hash=preview_hash,
                expectations=expectations,
                request_id=request_id,
                release_type=release_type,
                action=action,
            )
            if {plan.prom_id for plan in plans} != set(prom_ids):
                raise AppError(409, "VERSION_CONFLICT", details={"reason": "targets"})
        for plan in plans:
            _apply_target(
                engine,
                settings,
                probe,
                adapter,
                release_id=release_id,
                rule_id=rule_id,
                version_id=version_id,
                plan=plan,
            )
        return _conclude(
            engine,
            caller,
            release_id=release_id,
            request_id=request_id,
            action=action,
        )
    finally:
        for lease in reversed(leases):
            lease.release()
        lock_engine.dispose()


def _persist(
    conn: Any,
    caller: Principal,
    *,
    rule_id: UUID,
    expected_version: int,
    version_id: UUID,
    preview_hash: str | None,
    expectations: dict[UUID, tuple[int, str]] | None,
    request_id: UUID,
    release_type: str,
    action: str,
) -> tuple[UUID, list[TargetPlan]]:
    row = rule_repo.lock_rule(conn, rule_id)
    if row is None or not allows(caller, "rule.manage", row["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    if not allows(caller, "release.manage", row["scope_id"]):
        _deny(conn, caller, row["scope_id"], rule_id, request_id, f"{action}.denied")
    if int(row["version"]) != expected_version:
        raise AppError(409, "VERSION_CONFLICT", details={"current_version": int(row["version"])})
    version = store.load_version(conn, version_id)
    if version is None or version["rule_id"] != rule_id:
        raise AppError(404, "NOT_FOUND")
    if release_type == "publish":
        if preview_hash != document_hash(_version_document(version)):
            raise AppError(409, "VERSION_CONFLICT", details={"reason": "preview_hash"})
    elif not store.version_was_applied(conn, rule_id, version_id):
        raise AppError(409, "INVALID_STATE", "只能回滚到已经核验生效的版本")
    prom_ids = [UUID(str(item)) for item in version["target_prom_ids"]]
    if expectations is not None and set(expectations) != set(prom_ids):
        raise AppError(422, "VALIDATION_ERROR", details={"field": "targets", "reason": "mismatch"})
    store.lock_prom_targets(conn, prom_ids)
    blocked = store.blocking(conn, prom_ids)
    if blocked:
        insert_audit(
            conn,
            scope_id=row["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action=f"{action}.blocked",
            object_type="rule",
            object_id=rule_id,
            request_id=request_id,
            result="FAILURE",
            before=None,
            after={"prom_ids": [str(item["prom_id"]) for item in blocked]},
        )
        raise AppError(
            409,
            "UNKNOWN_BLOCKED",
            details={"prom_ids": [str(item["prom_id"]) for item in blocked]},
        )
    proms = {item["id"]: item for item in store.load_proms(conn, row["scope_id"], prom_ids)}
    if set(proms) != set(prom_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "target_prom_ids", "reason": "not_in_scope"},
        )
    plans = [
        _plan(conn, version, proms[prom_id], expectations) for prom_id in sorted(prom_ids, key=str)
    ]
    if store.lock_rule_version(conn, rule_id, expected_version) is None:
        raise AppError(409, "VERSION_CONFLICT", details={"current_version": int(row["version"])})
    clusters = [
        {
            "prom_id": str(plan.prom_id),
            "sha256": plan.artifact.sha256,
            "marker": plan.artifact.marker,
            "yaml": plan.artifact.yaml_text,
        }
        for plan in plans
    ]
    content, digest = release_document(clusters)
    release_id = uuid4()
    store.insert_release(
        conn,
        {
            "id": release_id,
            "scope_id": row["scope_id"],
            "rule_id": rule_id,
            "release_type": release_type,
            "target_version_id": version_id,
            "previous_release_id": store.latest_release_id(conn, rule_id),
            "artifact_content": content,
            "artifact_sha256": digest,
            "requested_by": caller.user_id,
        },
    )
    for plan in plans:
        expectation = expectations.get(plan.prom_id) if expectations else None
        store.insert_target(
            conn,
            {
                "release_id": release_id,
                "prom_id": plan.prom_id,
                "scope_id": row["scope_id"],
                "rule_id": rule_id,
                "status": "PENDING",
                "observed_hash": None,
                "fence_token": 0,
                "expected_fence": 0 if expectation is None else expectation[0],
                "expected_hash": EMPTY_HASH if expectation is None else expectation[1],
                "previous_sha256": store.last_applied_sha(conn, plan.prom_id) or EMPTY_HASH,
                "artifact_content": plan.artifact.yaml_text,
                "artifact_sha256": plan.artifact.sha256,
                "marker": plan.artifact.marker,
                "manifest": plan.artifact.manifest,
                "error_code": None,
                "error_message": None,
            },
        )
    insert_audit(
        conn,
        scope_id=row["scope_id"],
        actor_id=caller.user_id,
        actor_type="USER",
        action=action,
        object_type="rule_release",
        object_id=release_id,
        request_id=request_id,
        result="SUCCESS",
        before={"version": expected_version},
        after={"release_type": release_type, "version_id": str(version_id), "phase": "intent"},
    )
    return release_id, plans


def _plan(
    conn: Any,
    version: dict[str, Any],
    prom: dict[str, Any],
    expectations: dict[UUID, tuple[int, str]] | None,
) -> TargetPlan:
    publishing = _managed(version)
    chosen: list[ManagedRule] = []
    replaced = False
    for row in store.applied_rules(conn, prom["id"]):
        if row["rule_id"] == version["rule_id"]:
            replaced = True
            if version["enabled"]:
                chosen.append(publishing)
            continue
        if row["enabled"]:
            chosen.append(_managed(row))
    if not replaced and version["enabled"]:
        chosen.append(publishing)
    artifact = render_rules(chosen)
    supplied = None if expectations is None else expectations.get(prom["id"])
    prefailed = "TARGET_DISABLED" if prom["status"] == "DISABLED" else None
    return TargetPlan(
        prom["id"],
        str(prom["query_endpoint"]),
        artifact,
        None if supplied is None else supplied[0],
        None if supplied is None else supplied[1],
        prefailed,
    )


def _apply_target(
    engine: Engine,
    settings: Settings,
    probe: Probe,
    adapter: ConfigAdapter,
    *,
    release_id: UUID,
    rule_id: UUID,
    version_id: UUID,
    plan: TargetPlan,
) -> None:
    hook = before_apply
    if hook is not None:
        hook(release_id, plan.prom_id)
    if plan.prefailed:
        _save_mark(
            engine,
            release_id=release_id,
            prom_id=plan.prom_id,
            status="FAILED",
            observed_hash=None,
            fence_token=0,
            error_code=plan.prefailed,
            error_message=plan.prefailed,
            terminal=True,
        )
        return
    try:
        endpoint = authorize_endpoint(
            plan.endpoint,
            allowlist=parse_allowlist(settings.prom_allowlist),
            cidrs=parse_cidrs(settings.prom_allow_cidrs),
        )
    except AppError as exc:
        _save_mark(
            engine,
            release_id=release_id,
            prom_id=plan.prom_id,
            status="FAILED",
            observed_hash=None,
            fence_token=0,
            error_code=exc.code,
            error_message=_short(exc.code),
            terminal=True,
        )
        return
    try:
        check_rules(plan.artifact.yaml_text, settings.promtool_path)
    except AppError as exc:
        _save_mark(
            engine,
            release_id=release_id,
            prom_id=plan.prom_id,
            status="FAILED",
            observed_hash=None,
            fence_token=0,
            error_code=exc.code,
            error_message=_short(exc.code),
            terminal=True,
        )
        return
    written = False
    try:
        with adapter.rules_writer(plan.prom_id):
            if not _target_open(engine, release_id, plan.prom_id):
                return
            current_fence = adapter.read_rules_fence(plan.prom_id)
            previous = adapter.read_rules_bytes(plan.prom_id)
            current_hash = hashlib.sha256(previous).hexdigest()
            if plan.supplied_fence is not None and plan.supplied_fence != current_fence:
                _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="FAILED",
                    observed_hash=current_hash,
                    fence_token=current_fence,
                    error_code="FENCE_REJECTED",
                    error_message="外部 fence 已前进",
                    terminal=True,
                )
                return
            if plan.supplied_hash is not None and plan.supplied_hash != current_hash:
                _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="FAILED",
                    observed_hash=current_hash,
                    fence_token=current_fence,
                    error_code="CAS_REJECTED",
                    error_message="外部制品哈希与预期不一致",
                    terminal=True,
                )
                return
            with engine.begin() as conn:
                store.record_expectation(
                    conn,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    expected_fence=current_fence,
                    expected_hash=current_hash,
                    previous_sha256=current_hash,
                )
                store.mark_target(
                    conn,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="WRITING",
                    observed_hash=None,
                    fence_token=current_fence,
                    error_code=None,
                    error_message=None,
                    terminal=False,
                )
            new_fence = adapter.cas_rules(
                plan.prom_id,
                plan.artifact.content,
                current_fence,
                current_hash,
            )
            written = True
            _save_mark(
                engine,
                release_id=release_id,
                prom_id=plan.prom_id,
                status="RELOADING",
                observed_hash=plan.artifact.sha256,
                fence_token=new_fence,
                error_code=None,
                error_message=None,
                terminal=False,
            )
            decision = _decide(settings, probe, endpoint, plan.artifact)
            if decision == "applied":
                _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="APPLIED",
                    observed_hash=plan.artifact.sha256,
                    fence_token=new_fence,
                    error_code=None,
                    error_message=None,
                    terminal=True,
                    rule_id=rule_id,
                    version_id=version_id,
                )
                return
            if decision == "unknown":
                _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="UNKNOWN",
                    observed_hash=adapter.rules_hash(plan.prom_id),
                    fence_token=adapter.read_rules_fence(plan.prom_id),
                    error_code="UNCONFIRMED",
                    error_message="reload 或规则核验结果无法确认",
                    terminal=True,
                )
                return
            restored = adapter.cas_rules(
                plan.prom_id,
                previous,
                new_fence,
                plan.artifact.sha256,
            )
            previous_artifact = _artifact_from_bytes(previous)
            confirmed = _decide(settings, probe, endpoint, previous_artifact)
            if confirmed == "applied":
                _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=plan.prom_id,
                    status="FAILED",
                    observed_hash=hashlib.sha256(previous).hexdigest(),
                    fence_token=restored,
                    error_code="VERIFY_FAILED",
                    error_message="reload 后的规则与制品不一致，已恢复上一份",
                    terminal=True,
                )
                return
            _save_mark(
                engine,
                release_id=release_id,
                prom_id=plan.prom_id,
                status="UNKNOWN",
                observed_hash=adapter.rules_hash(plan.prom_id),
                fence_token=adapter.read_rules_fence(plan.prom_id),
                error_code="UNCONFIRMED",
                error_message="恢复上一份制品后仍无法确认",
                terminal=True,
            )
    except AppError as exc:
        observed = None
        fence = 0
        try:
            observed = adapter.rules_hash(plan.prom_id)
            fence = adapter.read_rules_fence(plan.prom_id)
        except AppError:
            observed = None
        status = "UNKNOWN" if _intake_is_unknown(exc.code, written) else "FAILED"
        _save_mark(
            engine,
            release_id=release_id,
            prom_id=plan.prom_id,
            status=status,
            observed_hash=observed,
            fence_token=fence,
            error_code=exc.code,
            error_message=_short(exc.message or exc.code),
            terminal=True,
        )
    except Exception as exc:
        logger.warning("rule_apply_failed error_type=%s", type(exc).__name__)
        _save_mark(
            engine,
            release_id=release_id,
            prom_id=plan.prom_id,
            status="UNKNOWN" if written else "FAILED",
            observed_hash=None,
            fence_token=0,
            error_code="UNCONFIRMED" if written else "APPLY_FAILED",
            error_message=_short(type(exc).__name__),
            terminal=True,
        )


def _decide(
    settings: Settings,
    probe: Probe,
    endpoint: Any,
    artifact: RenderedArtifact,
) -> str:
    reload = probe.request(
        endpoint,
        "POST",
        "/-/reload",
        ca_file=settings.prom_ca_file or None,
        timeout=settings.prom_http_timeout_seconds,
    )
    observed = _observe(settings, probe, endpoint, artifact)
    if observed == "match":
        return "applied"
    if _ambiguous(reload) or observed == "unknown":
        return "unknown"
    return "mismatch"


def _observe(
    settings: Settings,
    probe: Probe,
    endpoint: Any,
    artifact: RenderedArtifact,
) -> str:
    response = probe.request(
        endpoint,
        "GET",
        "/api/v1/rules",
        ca_file=settings.prom_ca_file or None,
        timeout=settings.prom_http_timeout_seconds,
    )
    if _ambiguous(response) or response.status != 200:
        return "unknown"
    matched = rules_match(response.body, artifact)
    if matched is None:
        return "unknown"
    return "match" if matched else "mismatch"


def _reconcile_target(
    engine: Engine,
    settings: Settings,
    probe: Probe,
    adapter: ConfigAdapter,
    target: dict[str, Any],
    *,
    actor_id: UUID | None,
    actor_type: str,
    request_id: UUID,
) -> None:
    release_id = target["release_id"]
    prom_id = target["prom_id"]
    artifact = RenderedArtifact(
        str(target["artifact_content"]),
        str(target["artifact_sha256"]),
        str(target["marker"]),
        target["manifest"] if isinstance(target["manifest"], dict) else {},
    )
    try:
        endpoint = authorize_endpoint(
            str(target.get("query_endpoint") or _endpoint_for(engine, prom_id)),
            allowlist=parse_allowlist(settings.prom_allowlist),
            cidrs=parse_cidrs(settings.prom_allow_cidrs),
        )
    except AppError:
        return
    lock_engine = _lock_engine(settings)
    lease = store.try_prom_lease(lock_engine, prom_id)
    if lease is None or not _target_open(engine, release_id, prom_id):
        if lease is not None:
            lease.release()
        lock_engine.dispose()
        return
    release = None
    outcome = "SKIPPED"
    try:
        with adapter.rules_writer(prom_id):
            if not _target_open(engine, release_id, prom_id):
                return
            live_hash = adapter.rules_hash(prom_id)
            fence = adapter.read_rules_fence(prom_id)
            observed = _observe(settings, probe, endpoint, artifact)
            fresh_previous = _previous_sha(engine, release_id, prom_id)
            if observed == "match" and live_hash == artifact.sha256:
                changed = _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=prom_id,
                    status="APPLIED",
                    observed_hash=live_hash,
                    fence_token=fence,
                    error_code=None,
                    error_message=None,
                    terminal=True,
                    rule_id=target["rule_id"],
                    version_id=_release_version(engine, release_id),
                )
                outcome = "APPLIED" if changed else "STALE"
            elif observed == "mismatch" and live_hash == fresh_previous:
                changed = _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=prom_id,
                    status="FAILED",
                    observed_hash=live_hash,
                    fence_token=fence,
                    error_code="VERIFY_FAILED",
                    error_message="外部文件仍是上一份制品",
                    terminal=True,
                )
                outcome = "FAILED" if changed else "STALE"
            else:
                changed = _save_mark(
                    engine,
                    release_id=release_id,
                    prom_id=prom_id,
                    status="UNKNOWN",
                    observed_hash=live_hash,
                    fence_token=fence,
                    error_code="UNCONFIRMED",
                    error_message="外部状态仍无法安全判定",
                    terminal=True,
                )
                outcome = "UNKNOWN" if changed else "STALE"
            release = release_id
    finally:
        lease.release()
        lock_engine.dispose()
    if release is not None:
        with engine.begin() as conn:
            row = store.get_release(conn, release)
            if row is None:
                return
            insert_audit(
                conn,
                scope_id=row["scope_id"],
                actor_id=actor_id,
                actor_type=actor_type,
                action="rule.reconcile",
                object_type="rule_release",
                object_id=release,
                request_id=request_id,
                result="SUCCESS" if outcome == "APPLIED" else "FAILURE",
                before={"prom_id": str(prom_id)},
                after={"outcome": outcome},
            )


def _conclude(
    engine: Engine,
    caller: Principal,
    *,
    release_id: UUID,
    request_id: UUID,
    action: str,
) -> dict[str, Any]:
    with engine.begin() as conn:
        row = store.get_release(conn, release_id)
        if row is None:
            raise AppError(500, "INTERNAL_ERROR")
        payload = _payload(conn, row)
        aggregate = str(payload["status"])
        insert_audit(
            conn,
            scope_id=row["scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action=f"{action}.result",
            object_type="rule_release",
            object_id=release_id,
            request_id=request_id,
            result="SUCCESS" if aggregate == "APPLIED" else "FAILURE",
            before=None,
            after={
                "status": aggregate,
                "targets": [
                    {"prom_id": str(item["prom_id"]), "status": item["status"]}
                    for item in payload["targets"]
                ],
            },
        )
    if aggregate == "UNKNOWN":
        raise AppError(409, "UNKNOWN_BLOCKED", details={"release_id": str(release_id)})
    if aggregate == "FAILED":
        code = "VERIFY_FAILED"
        status = 502
        if len(payload["targets"]) == 1:
            only = payload["targets"][0]["error_code"]
            if only in {"FENCE_REJECTED", "CAS_REJECTED"}:
                code = str(only)
                status = 409
        raise AppError(status, code, details={"release_id": str(release_id)})
    return payload


def _save_mark(
    engine: Engine,
    *,
    release_id: UUID,
    prom_id: UUID,
    status: str,
    observed_hash: str | None,
    fence_token: int,
    error_code: str | None,
    error_message: str | None,
    terminal: bool,
    rule_id: UUID | None = None,
    version_id: UUID | None = None,
) -> bool:
    with engine.begin() as conn:
        changed = store.mark_target(
            conn,
            release_id=release_id,
            prom_id=prom_id,
            status=status,
            observed_hash=observed_hash,
            fence_token=fence_token,
            error_code=error_code,
            error_message=_short(error_message) if error_message else None,
            terminal=terminal,
        )
        if changed and status == "APPLIED" and rule_id is not None and version_id is not None:
            store.mark_applied_pointer(
                conn, rule_id=rule_id, prom_id=prom_id, version_id=version_id
            )
    return changed == 1


def _payload(conn: Any, row: dict[str, Any]) -> dict[str, Any]:
    targets = store.list_targets(conn, row["id"])
    rule_version = store.rule_version_number(conn, row["rule_id"])
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "rule_id": row["rule_id"],
        "release_type": row["release_type"],
        "target_version_id": row["target_version_id"],
        "previous_release_id": row["previous_release_id"],
        "artifact_sha256": row["artifact_sha256"],
        "status": _aggregate([str(item["status"]) for item in targets]),
        "requested_by": row["requested_by"],
        "created_at": row["created_at"],
        "rule_version": rule_version or 1,
        "targets": [_target_payload(item) for item in targets],
    }


def _target_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "prom_id": item["prom_id"],
        "status": item["status"],
        "observed_hash": item["observed_hash"],
        "fence_token": int(item["fence_token"]),
        "error_code": item["error_code"],
        "error_message": item["error_message"],
        "started_at": item["started_at"],
        "finished_at": item["finished_at"],
        "artifact_sha256": item["artifact_sha256"],
        "marker": item["marker"],
    }


def _aggregate(states: list[str]) -> str:
    if not states or any(
        item in {"PENDING", "WRITING", "RELOADING", "VERIFYING"} for item in states
    ):
        return "PENDING"
    if any(item == "UNKNOWN" for item in states):
        return "UNKNOWN"
    if all(item == "APPLIED" for item in states):
        return "APPLIED"
    if all(item == "FAILED" for item in states):
        return "FAILED"
    if any(item == "APPLIED" for item in states):
        return "PARTIAL"
    return "FAILED"


def _managed(row: dict[str, Any]) -> ManagedRule:
    labels = row["labels"] if isinstance(row["labels"], dict) else {}
    notes = row["annotations"] if isinstance(row["annotations"], dict) else {}
    return ManagedRule(
        alertname=str(row["stable_alertname"]),
        expr=str(row["expr"]),
        for_seconds=int(row["for_seconds"]),
        labels={str(key): str(value) for key, value in labels.items()},
        annotations={str(key): str(value) for key, value in notes.items()},
        rule_id=str(row["rule_id"]),
        version_id=str(row["id"]),
        number=int(row["number"]),
        severity=str(row["severity"]),
        name=str(row["name"]),
    )


def _artifact_from_bytes(content: bytes) -> RenderedArtifact:
    if content == b"":
        return render_rules([])
    text = content.decode("utf-8")
    parsed = parse_managed_yaml(text)
    if parsed is None:
        return RenderedArtifact(
            text, hashlib.sha256(content).hexdigest(), EMPTY_HASH, {"rules": []}
        )
    marker, rows = parsed
    rules = [
        ManagedRule(
            alertname=item["alert"],
            expr=item["expr"],
            for_seconds=int(item["for"]),
            labels={},
            annotations={},
            rule_id=item.get("labels.platform_rule_id", ""),
            version_id=item.get("annotations.platform_rule_version_id", ""),
            number=int(item.get("annotations.platform_rule_version", "0") or 0),
            severity=item.get("labels.severity", "P4"),
            name=item.get("annotations.summary", item["alert"]),
        )
        for item in rows
    ]
    rebuilt = render_rules(rules)
    if rebuilt.sha256 == hashlib.sha256(content).hexdigest():
        return rebuilt
    return RenderedArtifact(
        text,
        hashlib.sha256(content).hexdigest(),
        marker or rebuilt.marker,
        rebuilt.manifest,
    )


def _lock_engine(settings: Settings) -> Engine:
    if not settings.database_url:
        raise AppError(503, "SERVICE_UNAVAILABLE", "未配置数据库")
    return create_engine(
        settings.database_url,
        poolclass=NullPool,
        connect_args={"options": "-c timezone=UTC"},
    )


def _version_prom_ids(engine: Engine, rule_id: UUID, version_id: UUID) -> list[UUID]:
    with engine.connect() as conn:
        version = store.load_version(conn, version_id)
    if version is None or version["rule_id"] != rule_id:
        return []
    return [UUID(str(item)) for item in version["target_prom_ids"]]


def _target_open(engine: Engine, release_id: UUID, prom_id: UUID) -> bool:
    with engine.connect() as conn:
        status = store.target_status(conn, release_id, prom_id)
    return status in _OPEN


def _previous_sha(engine: Engine, release_id: UUID, prom_id: UUID) -> str:
    with engine.connect() as conn:
        value = conn.execute(
            text(
                """
                SELECT previous_sha256
                FROM rule_release_targets
                WHERE release_id = :release_id AND prom_id = :prom_id
                """
            ),
            {"release_id": release_id, "prom_id": prom_id},
        ).scalar_one()
    return str(value)


def _ambiguous(response: ProbeResponse) -> bool:
    if response.ambiguous:
        return True
    return response.status is None and response.error_code in {"UPSTREAM_TIMEOUT", "UPSTREAM_ERROR"}


def _endpoint_for(engine: Engine, prom_id: UUID) -> str:
    with engine.connect() as conn:
        value = conn.execute(
            text("SELECT query_endpoint FROM prom_clusters WHERE id = :id"),
            {"id": prom_id},
        ).scalar_one()
    return str(value)


def _release_version(engine: Engine, release_id: UUID) -> UUID:
    with engine.connect() as conn:
        value = conn.execute(
            text("SELECT target_version_id FROM rule_releases WHERE id = :id"),
            {"id": release_id},
        ).scalar_one()
    if not isinstance(value, UUID):
        raise AppError(500, "INTERNAL_ERROR")
    return value


def _visible_release(conn: Any, caller: Principal, rule_id: UUID) -> dict[str, Any]:
    row = rule_repo.get_rule(conn, rule_id)
    if row is None or not allows(caller, "rule.manage", row["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    if not allows(caller, "release.manage", row["scope_id"]):
        raise AppError(403, "FORBIDDEN")
    return row


def _visible_release_row(conn: Any, caller: Principal, release_id: UUID) -> dict[str, Any]:
    row = store.get_release(conn, release_id)
    if row is None or not allows(caller, "rule.manage", row["scope_id"]):
        raise AppError(404, "NOT_FOUND")
    if not allows(caller, "release.manage", row["scope_id"]):
        raise AppError(403, "FORBIDDEN")
    return row


def _deny(
    conn: Any,
    caller: Principal,
    scope_id: UUID,
    rule_id: UUID,
    request_id: UUID,
    action: str,
) -> None:
    insert_audit(
        conn,
        scope_id=scope_id,
        actor_id=caller.user_id,
        actor_type="USER",
        action=action,
        object_type="rule",
        object_id=rule_id,
        request_id=request_id,
        result="DENIED",
        before=None,
        after={},
    )
    raise AppError(403, "FORBIDDEN")


def _short(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if cleaned == "":
        return None
    return cleaned[:500]
