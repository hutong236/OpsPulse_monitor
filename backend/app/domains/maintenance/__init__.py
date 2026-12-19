"""AM 维护窗口、逐目标 Silence 与对账（S7-01 / #26 / FR-GLOBAL-08）。

与 NOTIFY 静默窗口（#21 notification/windows）互补：本模块在 AM 侧创建真实
Silence，从源头阻断投递；NOTIFY 静默只是平台内读时评估。规则（设计 05 §5）：

- preview 返回实际 AM 目标、资源数、matcher 与 preview_hash（15 分钟有效）。
- create 携带 preview_hash + Idempotency-Key；逐目标 POST /api/v2/silences。
- 逐目标 applied PENDING/ACTIVE/FAILED/EXPIRED；窗口 PENDING/ACTIVE/PARTIAL/
  FAILED/ENDING/ENDED。全部成功 ACTIVE，部分 PARTIAL，全部失败 FAILED。
- 超时/歧义先按唯一管理 comment 对账匹配，命中即采纳，不盲目重建。
- end 需各目标 DELETE 并确认 expired；自然到期由 Worker 按 AM 实际状态核验，
  不能只依据平台时钟宣布结束。
- 外部调用不持有 DB 事务：先落库意图，出站调用结束后再写结果。
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.maintenance.am_silence import (
    SilenceClient,
    SilenceOutcome,
    management_marker,
    silence_body,
)

# 从未成功创建 silence 的目标：ending 确认阶段直接落 EXPIRED 的哨兵值。
SilenceOutcome_MARK_EXPIRED = SilenceOutcome(None, "EXPIRED", None, False)

PREVIEW_TTL_SECONDS = 900
_WINDOW_STATES = ("PENDING", "ACTIVE", "PARTIAL", "FAILED", "ENDING", "ENDED")

_WINDOW_COLUMNS = """
w.id, w.scope_id, w.starts_at, w.ends_at, w.matcher, w.state,
w.preview_hash, w.version, w.created_at
"""

_TARGET_STATES_SQL = (
    "SELECT applied_state FROM maintenance_silences WHERE window_id = CAST(:id AS uuid)"
)

_TARGETS_SUBSQL = """
(SELECT COALESCE(jsonb_agg(jsonb_build_object(
    'id', s.id, 'am_id', s.am_id, 'silence_id', s.silence_id,
    'desired_state', s.desired_state, 'applied_state', s.applied_state,
    'error_code', s.error_code, 'version', s.version
) ORDER BY s.am_id), '[]'::jsonb)
FROM maintenance_silences s WHERE s.window_id = w.id)
"""


def _require(engine: Engine, caller: Principal, scope_id: UUID, request_id: UUID) -> None:
    """list/preview：调用方显式指定 scope，越权直接 403。"""
    if not allows(caller, "maintenance.manage", scope_id):
        _audit_denied(engine, caller, scope_id, request_id)
        raise AppError(403, "FORBIDDEN")


def _require_masked(engine: Engine, caller: Principal, scope_id: UUID, request_id: UUID) -> None:
    """get/retry/end：不向越权者泄露窗口存在性，404 掩码（DENIED 审计保留）。"""
    if not allows(caller, "maintenance.manage", scope_id):
        _audit_denied(engine, caller, scope_id, request_id)
        raise AppError(404, "NOT_FOUND")


def _audit_denied(engine: Engine, caller: Principal, scope_id: UUID, request_id: UUID) -> None:
    with engine.begin() as conn:
        # 不存在的 scope 无法引用（audit_logs.scope_id FK）：记 NULL 仍保留 DENIED 证据。
        scope_exists = bool(
            conn.execute(
                text("SELECT EXISTS(SELECT 1 FROM scopes WHERE id = CAST(:id AS uuid))"),
                {"id": str(scope_id)},
            ).scalar_one()
        )
        insert_audit(
            conn,
            scope_id=scope_id if scope_exists else None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="maintenance.manage",
            object_type="maintenance_window",
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )


def _as_uuid(value: UUID | str) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _parse_range(starts_at: str, ends_at: str) -> tuple[datetime, datetime]:
    try:
        start = datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(ends_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "starts_at/ends_at", "reason": "invalid"}
        ) from exc
    if start.tzinfo is None or end.tzinfo is None:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "starts_at/ends_at", "reason": "tz_required"}
        )
    if not start < end:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "ends_at", "reason": "must_be_after_start"}
        )
    return start, end


def _resolve_resources(
    conn: Connection, scope_id: UUID, resource_ids: list[UUID]
) -> list[dict[str, Any]]:
    if not resource_ids:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "resource_ids", "reason": "empty"}
        )
    rows = (
        conn.execute(
            text(
                """SELECT id, name FROM resources
        WHERE scope_id = CAST(:scope AS uuid) AND deleted_at IS NULL
          AND id = ANY(CAST(:ids AS uuid[])) ORDER BY name"""
            ),
            {"scope": str(scope_id), "ids": [str(r) for r in resource_ids]},
        )
        .mappings()
        .all()
    )
    found = {row["id"] for row in rows}
    missing = [str(r) for r in resource_ids if r not in found]
    if missing:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "resource_ids", "reason": "unknown", "missing": missing},
        )
    return [dict(row) for row in rows]


def _matchers_for(resources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """精确标签 matcher：platform_resource_id=<资源名>（设计 05 §5）。"""
    return [
        {
            "name": "platform_resource_id",
            "value": row["name"],
            "isRegex": False,
            "isEqual": True,
        }
        for row in resources
    ]


def _bound_am_ids(conn: Connection, scope_id: UUID) -> list[UUID]:
    rows = (
        conn.execute(
            text("SELECT am_id FROM am_scopes WHERE scope_id = CAST(:scope AS uuid)"),
            {"scope": str(scope_id)},
        )
        .scalars()
        .all()
    )
    return [UUID(str(row)) for row in rows]


def _preview_hash(
    starts_at: datetime, ends_at: datetime, matcher: list[dict[str, Any]], am_ids: list[UUID]
) -> str:
    payload = json.dumps(
        {
            "starts": starts_at.isoformat(),
            "ends": ends_at.isoformat(),
            "matcher": matcher,
            "ams": sorted(str(a) for a in am_ids),
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def list_windows(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    state: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
    business_tz: str = "Asia/Shanghai",
) -> dict[str, Any]:
    _require(engine, caller, scope_id, request_id)
    if state is not None and state not in _WINDOW_STATES:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "state", "reason": "invalid"})
    where = "scope_id = CAST(:scope AS uuid)"
    params: dict[str, Any] = {"scope": str(scope_id)}
    if state is not None:
        where += " AND state = :state"
        params["state"] = state
    with engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT count(*) FROM maintenance_windows WHERE {where}"), params
        ).scalar_one()
        rows = (
            conn.execute(
                text(
                    f"""SELECT {_WINDOW_COLUMNS},
                {_TARGETS_SUBSQL} AS targets
            FROM maintenance_windows w WHERE {where}
            ORDER BY w.created_at DESC, w.id ASC LIMIT :limit OFFSET :offset"""
                ),
                {**params, "limit": page_size, "offset": (page - 1) * page_size},
            )
            .mappings()
            .all()
        )
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    return {
        "items": [_window_item(dict(row)) for row in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": business_tz,
    }


def _window_item(row: dict[str, Any]) -> dict[str, Any]:
    matcher = row["matcher"]
    if isinstance(matcher, str):
        matcher = json.loads(matcher)
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "starts_at": row["starts_at"],
        "ends_at": row["ends_at"],
        "matcher": matcher,
        "state": row["state"],
        "preview_hash": row["preview_hash"],
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "targets": row.get("targets") or [],
    }


def preview(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    starts_at: str,
    ends_at: str,
    resource_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, scope_id, request_id)
    start, end = _parse_range(starts_at, ends_at)
    with engine.begin() as conn:
        resources = _resolve_resources(conn, scope_id, resource_ids)
        bound = _bound_am_ids(conn, scope_id)
        now = conn.execute(text("SELECT now()")).scalar_one()
    matcher = _matchers_for(resources)
    warnings: list[str] = []
    if not bound:
        warnings.append("NO_AM_BOUND")
    return {
        "matcher": matcher,
        "am_ids": [str(a) for a in bound],
        "resource_count": len(resources),
        "warnings": warnings,
        "preview_hash": _preview_hash(start, end, matcher, bound),
        "expires_at": now + timedelta(seconds=PREVIEW_TTL_SECONDS),
    }


def get_window(
    engine: Engine, caller: Principal, window_id: UUID, request_id: UUID
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    f"""SELECT {_WINDOW_COLUMNS},
                {_TARGETS_SUBSQL} AS targets
            FROM maintenance_windows w WHERE w.id = CAST(:id AS uuid)"""
                ),
                {"id": str(window_id)},
            )
            .mappings()
            .one_or_none()
        )
        if row is not None:
            _require_masked(engine, caller, row["scope_id"], request_id)
        as_of = conn.execute(text("SELECT now()")).scalar_one()
    if row is None:
        raise AppError(404, "NOT_FOUND")
    item = _window_item(dict(row))
    item["as_of"] = as_of
    return item


def _resources_from_matchers(
    conn: Connection, scope_id: UUID, matcher: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not matcher:
        raise AppError(422, "VALIDATION_ERROR", details={"field": "matcher", "reason": "empty"})
    for entry in matcher:
        if (
            not isinstance(entry, dict)
            or entry.get("name") != "platform_resource_id"
            or not isinstance(entry.get("value"), str)
            or not entry["value"].strip()
        ):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "matcher", "reason": "unsupported_matcher"},
            )
    names = [entry["value"] for entry in matcher]
    rows = (
        conn.execute(
            text(
                """SELECT id, name FROM resources
        WHERE scope_id = CAST(:scope AS uuid) AND deleted_at IS NULL
          AND name = ANY(CAST(:names AS text[])) ORDER BY name"""
            ),
            {"scope": str(scope_id), "names": names},
        )
        .mappings()
        .all()
    )
    by_name = {row["name"]: dict(row) for row in rows}
    missing = [name for name in names if name not in by_name]
    if missing:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"field": "matcher", "reason": "unknown_resource", "missing": missing},
        )
    if len(by_name) != len(names):
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "matcher", "reason": "duplicated"}
        )
    return [by_name[name] for name in names]


def create_window(
    engine: Engine,
    caller: Principal,
    settings: Any,
    probe: Any,
    *,
    scope_id: UUID,
    starts_at: str,
    ends_at: str,
    matcher: list[dict[str, Any]],
    am_ids: list[UUID],
    preview_hash: str,
    idempotency_key: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, scope_id, request_id)
    key = idempotency_key.strip()
    if not key or len(key) > 200:
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "Idempotency-Key", "reason": "invalid"}
        )
    start, end = _parse_range(starts_at, ends_at)
    idem_lookup = text(
        """SELECT id FROM maintenance_windows
        WHERE scope_id = CAST(:scope AS uuid) AND idempotency_key = :key"""
    )
    idem_params: dict[str, Any] = {"scope": str(scope_id), "key": key}
    try:
        with engine.begin() as conn:
            existing = conn.execute(idem_lookup, idem_params).scalar_one_or_none()
            if existing is not None:
                window_id = UUID(str(existing))
            else:
                matcher = _normalize_matcher(matcher)
                # matcher 必须能解析到域内真实资源，防止伪造标签名。
                _resources_from_matchers(conn, scope_id, matcher)
                bound = _bound_am_ids(conn, scope_id)
                submitted = {_as_uuid(a) for a in am_ids}
                if not submitted or not submitted.issubset(set(bound)):
                    raise AppError(
                        422,
                        "VALIDATION_ERROR",
                        details={"field": "am_ids", "reason": "not_bound_to_scope"},
                    )
                # 哈希口径绑定提交的目标集合：预览后收窄 am_ids 将失配 422。
                expected = _preview_hash(start, end, matcher, sorted(submitted))
                if preview_hash.strip() != expected:
                    raise AppError(
                        422,
                        "PREVIEW_HASH_MISMATCH",
                        details={"field": "preview_hash", "reason": "stale_or_tampered"},
                    )
                window_id = uuid4()
                conn.execute(
                    text(
                        """INSERT INTO maintenance_windows(
                        id,scope_id,starts_at,ends_at,matcher,state,preview_hash,
                        idempotency_key,version,created_by)
                    VALUES (:id,CAST(:scope AS uuid),CAST(:start AS timestamptz),
                        CAST(:end AS timestamptz),CAST(:matcher AS jsonb),'PENDING',
                        :hash,:key,1,:user_id)"""
                    ),
                    {
                        "id": window_id,
                        "scope": str(scope_id),
                        "start": start,
                        "end": end,
                        "matcher": json.dumps(matcher),
                        "hash": preview_hash.strip(),
                        "key": key,
                        "user_id": caller.user_id,
                    },
                )
                for am_id in sorted(submitted):
                    conn.execute(
                        text(
                            """INSERT INTO maintenance_silences(
                            id,window_id,am_id,silence_id,desired_state,applied_state,version)
                        VALUES (:id,CAST(:window AS uuid),CAST(:am AS uuid),NULL,
                            'SILENCED','PENDING',1)"""
                        ),
                        {"id": uuid4(), "window": str(window_id), "am": str(am_id)},
                    )
                insert_audit(
                    conn,
                    scope_id=scope_id,
                    actor_id=caller.user_id,
                    actor_type="USER",
                    action="maintenance.create",
                    object_type="maintenance_window",
                    object_id=window_id,
                    request_id=request_id,
                    result="SUCCESS",
                    before=None,
                    after={
                        "am_ids": sorted(str(a) for a in submitted),
                        "starts_at": start.isoformat(),
                    },
                )
    except IntegrityError:
        # 并发同键：后提交者命中 UNIQUE(scope_id,idempotency_key)，重放既有窗口。
        with engine.connect() as conn:
            existing = conn.execute(idem_lookup, idem_params).scalar_one_or_none()
        if existing is None:
            raise
        window_id = UUID(str(existing))
    _apply_pending(engine, settings, probe, window_id, request_id)
    return get_window(engine, caller, window_id, request_id)


def _normalize_matcher(matcher: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """哈希口径归一：只保留预览字段，布尔字段统一为预览输出形态。"""
    normalized: list[dict[str, Any]] = []
    for entry in matcher:
        normalized.append(
            {
                "name": entry.get("name"),
                "value": entry.get("value"),
                "isRegex": bool(entry.get("isRegex", False)),
                "isEqual": bool(entry.get("isEqual", True)),
            }
        )
    normalized.sort(key=lambda item: str(item["value"]))
    return normalized


class _Replayed(Exception):
    """幂等重放哨兵：同窗口同键已执行过，事务内只读退出。"""


logger = logging.getLogger("opspulse.maintenance")


def _load_window(conn: Connection, window_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """SELECT id, scope_id, starts_at, ends_at, matcher, state, version
            FROM maintenance_windows WHERE id = CAST(:id AS uuid) FOR UPDATE"""
            ),
            {"id": str(window_id)},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row is not None else None


def _rollup_state(applied_states: list[str]) -> str:
    if applied_states and all(s == "ACTIVE" for s in applied_states):
        return "ACTIVE"
    if applied_states and all(s == "FAILED" for s in applied_states):
        return "FAILED"
    if applied_states and all(s == "EXPIRED" for s in applied_states):
        return "ENDED"
    if any(s == "ACTIVE" for s in applied_states):
        return "PARTIAL"
    return "FAILED"


def _apply_pending(
    engine: Engine, settings: Any, probe: Any, window_id: UUID, request_id: UUID
) -> None:
    """逐目标创建 silence。外部调用在事务外，结果随后单独落库。"""
    with engine.connect() as conn:
        window = (
            conn.execute(
                text(
                    """SELECT scope_id, starts_at, ends_at, matcher, state
            FROM maintenance_windows WHERE id = CAST(:id AS uuid)"""
                ),
                {"id": str(window_id)},
            )
            .mappings()
            .one_or_none()
        )
        targets = (
            conn.execute(
                text(
                    """SELECT s.id, s.am_id, s.silence_id, s.applied_state, c.api_endpoint
            FROM maintenance_silences s JOIN am_clusters c ON c.id = s.am_id
            WHERE s.window_id = CAST(:id AS uuid) ORDER BY s.am_id"""
                ),
                {"id": str(window_id)},
            )
            .mappings()
            .all()
        )
    if window is None:
        raise AppError(404, "NOT_FOUND")
    matcher = window["matcher"]
    if isinstance(matcher, str):
        matcher = json.loads(matcher)
    client = SilenceClient(settings, probe)
    outcomes: dict[UUID, Any] = {}
    for target in targets:
        if target["applied_state"] in ("ACTIVE", "EXPIRED"):
            continue
        marker = management_marker(window_id, UUID(str(target["id"])))
        body = silence_body(matcher, window["starts_at"], window["ends_at"], marker)
        if target["silence_id"]:
            outcome = client.get(target["api_endpoint"], target["silence_id"])
            if outcome.applied == "ACTIVE":
                outcomes[UUID(str(target["id"]))] = outcome
                continue
        created = client.create(target["api_endpoint"], body)
        # 超时或响应异常（如 200 但 body 截断）都可能已建 silence：按管理标识对账。
        if created.ambiguous or (
            created.applied == "FAILED" and created.error_code == "BAD_RESPONSE"
        ):
            created = client.find_by_marker(target["api_endpoint"], marker)
        outcomes[UUID(str(target["id"]))] = created
    with engine.begin() as conn:
        window = _load_window(conn, window_id)
        if window is None:
            raise AppError(404, "NOT_FOUND")
        for target_id, outcome in outcomes.items():
            conn.execute(
                text(
                    """UPDATE maintenance_silences
                SET silence_id = CAST(:sid AS text), applied_state = :applied,
                    error_code = :error, version = version + 1
                WHERE id = CAST(:id AS uuid)"""
                ),
                {
                    "sid": outcome.silence_id,
                    "applied": outcome.applied,
                    "error": outcome.error_code,
                    "id": str(target_id),
                },
            )
        states = [
            str(row[0])
            for row in conn.execute(
                text(_TARGET_STATES_SQL),
                {"id": str(window_id)},
            ).all()
        ]
        rolled = _rollup_state(states)
        mutable = ("PENDING", "ACTIVE", "PARTIAL", "FAILED")
        if rolled != window["state"] and window["state"] in mutable:
            conn.execute(
                text(
                    """UPDATE maintenance_windows
                SET state = :state, version = version + 1 WHERE id = CAST(:id AS uuid)"""
                ),
                {"state": rolled, "id": str(window_id)},
            )


def retry_window(
    engine: Engine,
    caller: Principal,
    settings: Any,
    probe: Any,
    *,
    window_id: UUID,
    expected_version: int,
    am_ids: list[UUID],
    reason: str,
    idempotency_key: str,
    request_id: UUID,
) -> dict[str, Any]:
    if not reason.strip():
        raise AppError(422, "VALIDATION_ERROR", details={"field": "reason", "reason": "invalid"})
    try:
        with engine.begin() as conn:
            window = _load_window(conn, window_id)
            if window is None:
                raise AppError(404, "NOT_FOUND")
            _require_masked(engine, caller, window["scope_id"], request_id)
            # 幂等重放先行：同窗口同键已执行过则只读返回，不受状态离开白名单影响。
            replayed = bool(
                conn.execute(
                    text(
                        """SELECT EXISTS(
                    SELECT 1 FROM audit_logs
                    WHERE action = 'maintenance.retry'
                      AND object_id = CAST(:id AS uuid)
                      AND after ->> 'idempotency_key' = CAST(:key AS text))"""
                    ),
                    {"id": str(window_id), "key": idempotency_key.strip()},
                ).scalar_one()
            )
            if replayed:
                raise _Replayed()
            if int(window["version"]) != expected_version:
                raise AppError(409, "VERSION_CONFLICT")
            if window["state"] not in ("PARTIAL", "FAILED", "ENDING"):
                raise AppError(409, "INVALID_STATE")
            if am_ids:
                bound = {
                    UUID(str(row[0]))
                    for row in conn.execute(
                        text(
                            "SELECT am_id FROM maintenance_silences "
                            "WHERE window_id = CAST(:id AS uuid)"
                        ),
                        {"id": str(window_id)},
                    ).all()
                }
                unknown = [str(a) for a in am_ids if _as_uuid(a) not in bound]
                if unknown:
                    raise AppError(
                        422, "VALIDATION_ERROR", details={"field": "am_ids", "reason": "unknown"}
                    )
    except _Replayed:
        return get_window(engine, caller, window_id, request_id)
    if window["state"] == "ENDING":
        _confirm_ending(engine, settings, probe, window_id)
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=window["scope_id"],
                actor_id=caller.user_id,
                actor_type="USER",
                action="maintenance.retry",
                object_type="maintenance_window",
                object_id=window_id,
                request_id=request_id,
                result="SUCCESS",
                before={"state": window["state"]},
                after={
                    "reason": reason.strip(),
                    "am_ids": sorted(str(a) for a in am_ids),
                    "idempotency_key": idempotency_key.strip(),
                },
            )
    else:
        # 目标复位与审计同事务：审计不先于变更提交（设计 07）。
        _reset_failed(
            engine,
            window_id,
            am_ids,
            caller=caller,
            scope_id=window["scope_id"],
            request_id=request_id,
            reason=reason.strip(),
            idempotency_key=idempotency_key.strip(),
            before_state=str(window["state"]),
        )
        _apply_pending(engine, settings, probe, window_id, request_id)
    return get_window(engine, caller, window_id, request_id)


def _reset_failed(
    engine: Engine,
    window_id: UUID,
    am_ids: list[UUID],
    *,
    caller: Principal | None = None,
    scope_id: UUID | None = None,
    request_id: UUID | None = None,
    reason: str | None = None,
    idempotency_key: str | None = None,
    before_state: str | None = None,
) -> None:
    """重试前把 FAILED/PENDING 目标复位为 PENDING，silence_id 保留用于对账。

    caller 提供时与复位写入同事务落 retry 审计。
    """
    with engine.begin() as conn:
        if am_ids:
            conn.execute(
                text(
                    """UPDATE maintenance_silences SET applied_state = 'PENDING'
            WHERE window_id = CAST(:id AS uuid)
              AND applied_state IN ('FAILED','PENDING')
              AND am_id = ANY(CAST(:ams AS uuid[]))"""
                ),
                {"id": str(window_id), "ams": [str(a) for a in am_ids]},
            )
        else:
            conn.execute(
                text(
                    """UPDATE maintenance_silences SET applied_state = 'PENDING'
            WHERE window_id = CAST(:id AS uuid)
              AND applied_state IN ('FAILED','PENDING')"""
                ),
                {"id": str(window_id)},
            )
        if caller is not None:
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="maintenance.retry",
                object_type="maintenance_window",
                object_id=window_id,
                request_id=request_id,
                result="SUCCESS",
                before={"state": before_state},
                after={
                    "reason": reason,
                    "am_ids": sorted(str(a) for a in am_ids),
                    "idempotency_key": idempotency_key,
                },
            )


def end_window(
    engine: Engine,
    caller: Principal,
    settings: Any,
    probe: Any,
    *,
    window_id: UUID,
    expected_version: int,
    reason: str,
    idempotency_key: str,
    request_id: UUID,
) -> dict[str, Any]:
    if not reason.strip():
        raise AppError(422, "VALIDATION_ERROR", details={"field": "reason", "reason": "invalid"})
    try:
        with engine.begin() as conn:
            window = _load_window(conn, window_id)
            if window is None:
                raise AppError(404, "NOT_FOUND")
            _require_masked(engine, caller, window["scope_id"], request_id)
            # 幂等重放先行（只读无副作用，不受状态离开白名单影响）。
            replayed = bool(
                conn.execute(
                    text(
                        """SELECT EXISTS(
                    SELECT 1 FROM audit_logs
                    WHERE action = 'maintenance.end'
                      AND object_id = CAST(:id AS uuid)
                      AND after ->> 'idempotency_key' = CAST(:key AS text))"""
                    ),
                    {"id": str(window_id), "key": idempotency_key.strip()},
                ).scalar_one()
            )
            if replayed:
                raise _Replayed()
            if int(window["version"]) != expected_version:
                raise AppError(409, "VERSION_CONFLICT")
            # PENDING/FAILED 也允许终止：崩溃遗留与全失败窗口需要有出口。
            if window["state"] not in ("PENDING", "ACTIVE", "PARTIAL", "FAILED", "ENDING"):
                raise AppError(409, "INVALID_STATE")
            if window["state"] != "ENDING":
                conn.execute(
                    text(
                        """UPDATE maintenance_windows SET state = 'ENDING',
                    version = version + 1 WHERE id = CAST(:id AS uuid)"""
                    ),
                    {"id": str(window_id)},
                )
            insert_audit(
                conn,
                scope_id=window["scope_id"],
                actor_id=caller.user_id,
                actor_type="USER",
                action="maintenance.end",
                object_type="maintenance_window",
                object_id=window_id,
                request_id=request_id,
                result="SUCCESS",
                before={"state": window["state"]},
                after={"reason": reason.strip(), "idempotency_key": idempotency_key.strip()},
            )
    except _Replayed:
        return get_window(engine, caller, window_id, request_id)
    _confirm_ending(engine, settings, probe, window_id)
    return get_window(engine, caller, window_id, request_id)


def _confirm_ending(engine: Engine, settings: Any, probe: Any, window_id: UUID) -> None:
    """ENDING：逐目标 DELETE silence 并以 AM 实际状态确认 expired/删除。"""
    with engine.connect() as conn:
        targets = (
            conn.execute(
                text(
                    """SELECT s.id, s.silence_id, s.applied_state, c.api_endpoint
            FROM maintenance_silences s JOIN am_clusters c ON c.id = s.am_id
            WHERE s.window_id = CAST(:id AS uuid) ORDER BY s.am_id"""
                ),
                {"id": str(window_id)},
            )
            .mappings()
            .all()
        )
    client = SilenceClient(settings, probe)
    outcomes: dict[UUID, Any] = {}
    for target in targets:
        if target["applied_state"] == "EXPIRED":
            continue
        silence_id = target["silence_id"]
        if not silence_id:
            # 从未成功创建的 silence 目标：无外部状态，直接视为已解除。
            outcomes[UUID(str(target["id"]))] = SilenceOutcome_MARK_EXPIRED
            continue
        outcome = client.expire(target["api_endpoint"], str(silence_id))
        if outcome.ambiguous and outcome.applied != "EXPIRED":
            outcome = client.get(target["api_endpoint"], str(silence_id))
        outcomes[UUID(str(target["id"]))] = outcome
    with engine.begin() as conn:
        for target in targets:
            tid = UUID(str(target["id"]))
            outcome = outcomes.get(tid)
            if outcome is None:
                continue
            if outcome is SilenceOutcome_MARK_EXPIRED:
                conn.execute(
                    text(
                        """UPDATE maintenance_silences
                    SET applied_state = 'EXPIRED', desired_state = 'EXPIRED',
                        error_code = NULL, version = version + 1
                    WHERE id = CAST(:id AS uuid)"""
                    ),
                    {"id": str(tid)},
                )
                continue
            conn.execute(
                text(
                    """UPDATE maintenance_silences
                SET applied_state = :applied,
                    desired_state = CASE WHEN :applied = 'EXPIRED' THEN 'EXPIRED'
                                         ELSE desired_state END,
                    error_code = :error, version = version + 1
                WHERE id = CAST(:id AS uuid)"""
                ),
                {
                    "applied": outcome.applied,
                    "error": outcome.error_code,
                    "id": str(tid),
                },
            )
        states = [
            str(row[0])
            for row in conn.execute(
                text(_TARGET_STATES_SQL),
                {"id": str(window_id)},
            ).all()
        ]
        if states and all(s == "EXPIRED" for s in states):
            conn.execute(
                text(
                    """UPDATE maintenance_windows SET state = 'ENDED',
                version = version + 1 WHERE id = CAST(:id AS uuid)"""
                ),
                {"id": str(window_id)},
            )


def reconcile(engine: Engine, settings: Any, probe: Any) -> int:
    """Worker 对账：歧义目标按管理标识匹配；到期与 ENDING 按 AM 实际状态核验。

    返回本 tick 处理的窗口数。不以平台时钟宣布结束，只采纳 AM 侧确认。
    """
    client = SilenceClient(settings, probe)
    processed = 0
    with engine.connect() as conn:
        pending_rows = (
            conn.execute(
                text(
                    """SELECT w.id AS window_id, s.id AS target_id, s.silence_id,
                   c.api_endpoint
            FROM maintenance_windows w
            JOIN maintenance_silences s ON s.window_id = w.id
            JOIN am_clusters c ON c.id = s.am_id
            WHERE s.applied_state = 'PENDING'
              AND w.state IN ('PENDING','ACTIVE','PARTIAL','FAILED')"""
                )
            )
            .mappings()
            .all()
        )
        expiry_rows = (
            conn.execute(
                text(
                    """SELECT DISTINCT w.id AS window_id
            FROM maintenance_windows w
            JOIN maintenance_silences s ON s.window_id = w.id
            WHERE (w.ends_at < now() AND s.applied_state = 'ACTIVE'
                   AND w.state IN ('ACTIVE','PARTIAL'))
               OR w.state = 'ENDING'"""
                )
            )
            .scalars()
            .all()
        )
    for row in pending_rows:
        processed += 1
        # 静默独立：单个目标的坏端点不得中断其余目标与其余窗口的对账。
        try:
            outcome = None
            if row["silence_id"]:
                outcome = client.get(row["api_endpoint"], str(row["silence_id"]))
            else:
                marker = management_marker(UUID(str(row["window_id"])), UUID(str(row["target_id"])))
                found = client.find_by_marker(row["api_endpoint"], marker)
                if found.applied == "ACTIVE":
                    outcome = found
            if outcome is None or outcome.applied == "FAILED":
                continue
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """UPDATE maintenance_silences
                SET silence_id = CAST(:sid AS text), applied_state = :applied,
                    error_code = :error, version = version + 1
                WHERE id = CAST(:tid AS uuid)"""
                    ),
                    {
                        "sid": outcome.silence_id,
                        "applied": outcome.applied,
                        "error": outcome.error_code,
                        "tid": str(row["target_id"]),
                    },
                )
                _rollup(conn, UUID(str(row["window_id"])))
        except (AppError, OSError) as exc:
            logger.warning(
                "maintenance_reconcile_target_failed target=%s error_type=%s",
                row["target_id"],
                type(exc).__name__,
            )
            continue
    for window_id in expiry_rows:
        processed += 1
        try:
            _confirm_by_am_state(engine, settings, probe, UUID(str(window_id)))
        except (AppError, OSError) as exc:
            logger.warning(
                "maintenance_reconcile_window_failed window=%s error_type=%s",
                window_id,
                type(exc).__name__,
            )
            continue
    return processed


def _confirm_by_am_state(engine: Engine, settings: Any, probe: Any, window_id: UUID) -> None:
    """自然到期/ENDING 对账：只读 GET 按 AM 实际状态核验，不主动 DELETE。

    AM 报 expired/删除才落 EXPIRED；仍 active 则保持等待。ENDING 窗口由
    end/retry 的 _confirm_ending 主动 DELETE，这里只补确认。
    """
    client = SilenceClient(settings, probe)
    with engine.connect() as conn:
        window_state = conn.execute(
            text("SELECT state FROM maintenance_windows WHERE id = CAST(:id AS uuid)"),
            {"id": str(window_id)},
        ).scalar_one_or_none()
        targets = (
            conn.execute(
                text(
                    """SELECT s.id, s.silence_id, s.applied_state, c.api_endpoint
            FROM maintenance_silences s JOIN am_clusters c ON c.id = s.am_id
            WHERE s.window_id = CAST(:id AS uuid) ORDER BY s.am_id"""
                ),
                {"id": str(window_id)},
            )
            .mappings()
            .all()
        )
    if window_state is None:
        return
    updates: dict[UUID, Any] = {}
    for target in targets:
        if target["applied_state"] in ("EXPIRED",):
            continue
        silence_id = target["silence_id"]
        if not silence_id:
            updates[UUID(str(target["id"]))] = SilenceOutcome_MARK_EXPIRED
            continue
        outcome = client.get(target["api_endpoint"], str(silence_id))
        if outcome.applied == "EXPIRED":
            updates[UUID(str(target["id"]))] = outcome
    if not updates:
        return
    with engine.begin() as conn:
        for target_id in updates:
            conn.execute(
                text(
                    """UPDATE maintenance_silences
                SET applied_state = 'EXPIRED', desired_state = 'EXPIRED',
                    error_code = NULL, version = version + 1
                WHERE id = CAST(:id AS uuid)"""
                ),
                {"id": str(target_id)},
            )
        _rollup(conn, window_id)


def _rollup(conn: Connection, window_id: UUID) -> None:
    states = [
        str(row[0])
        for row in conn.execute(
            text(_TARGET_STATES_SQL),
            {"id": str(window_id)},
        ).all()
    ]
    window = conn.execute(
        text("SELECT state FROM maintenance_windows WHERE id = CAST(:id AS uuid) FOR UPDATE"),
        {"id": str(window_id)},
    ).scalar_one_or_none()
    if window is None:
        return
    if str(window) == "ENDING":
        if states and all(s == "EXPIRED" for s in states):
            conn.execute(
                text(
                    """UPDATE maintenance_windows SET state = 'ENDED',
                version = version + 1 WHERE id = CAST(:id AS uuid)"""
                ),
                {"id": str(window_id)},
            )
        return
    rolled = _rollup_state(states)
    if rolled != str(window) and str(window) in ("PENDING", "ACTIVE", "PARTIAL", "FAILED"):
        conn.execute(
            text(
                """UPDATE maintenance_windows SET state = :state,
            version = version + 1 WHERE id = CAST(:id AS uuid)"""
            ),
            {"state": rolled, "id": str(window_id)},
        )
