"""业务级通知策略：启用/验证/路由解析（S7-05 / #30 / FR-NOTIFY-05）。

三条验收核心（PRD:321/系统设计:245/设计 05:11）：业务 scope 启用策略优先
匹配；无匹配走全局默认（scope_id IS NULL）启用策略；冲突拒绝启用（部分唯一
索引 + 应用层双重）。版本不可变（0017），jobs 记录 policy_version_id 可追溯。

stage_routes 结构与现有常量同构：
{"initial": {"P1": ["WECOM","SMS"], ...}, "escalation": {"P1_UNCLAIMED_5": {"ROLE": [...]}, ...}}
键缺失回退对应常量（delivery.ROUTES / escalation.ROLES），保持向后兼容。

默认策略（scope_id NULL）属全局配置：任一 policy.manage 持有者可管理，审计
scope_id=None（计划 §6 决策声明）。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import insert_audit
from app.domains.notification.delivery import ROUTES
from app.domains.notification.escalation import ROLES as STAGE_ROLES

# 全部合法升级角色（各阶段映射键的并集；允许一人多角色由 config 校验兜底）。
_ALL_ROLE_NAMES = frozenset(role for mapping in STAGE_ROLES.values() for role in mapping)

_SEVERITIES = frozenset({"P1", "P2", "P3", "P4"})
_CHANNELS = frozenset({"WECOM", "SMS", "EMAIL", "INBOX"})
_INITIAL_STAGES = frozenset({"INITIAL"})


def _require_manage(
    engine: Engine, caller: Principal, scope_id: UUID | None, request_id: UUID, action: str
) -> None:
    if scope_id is not None:
        allowed = allows(caller, "policy.manage", scope_id)
    else:
        allowed = any(p == "policy.manage" for p, _ in caller.grant_pairs)
    if not allowed:
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="notification_policy",
                object_id=None,
                request_id=request_id,
                result="DENIED",
                before=None,
                after={},
            )
        raise AppError(403, "FORBIDDEN")


def _validate_routes(stage_routes: dict[str, Any]) -> None:
    if not isinstance(stage_routes, dict):
        raise AppError(
            422, "VALIDATION_ERROR", details={"field": "stage_routes", "reason": "invalid"}
        )
    initial = stage_routes.get("initial")
    escalation = stage_routes.get("escalation")
    if initial is not None:
        if not isinstance(initial, dict):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "stage_routes.initial", "reason": "invalid"},
            )
        for severity, channels in initial.items():
            if severity not in _SEVERITIES:
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": "stage_routes.initial", "reason": "unknown_severity"},
                )
            if (
                not isinstance(channels, list)
                or not channels
                or any(c not in _CHANNELS for c in channels)
            ):
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": "stage_routes.initial", "reason": "unknown_channel"},
                )
    if escalation is not None:
        if not isinstance(escalation, dict):
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "stage_routes.escalation", "reason": "invalid"},
            )
        for stage, roles in escalation.items():
            if stage not in STAGE_ROLES:
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": "stage_routes.escalation", "reason": "unknown_stage"},
                )
            if not isinstance(roles, dict) or not roles:
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": "stage_routes.escalation", "reason": "invalid"},
                )
            for role, channels in roles.items():
                if role not in _ALL_ROLE_NAMES:
                    raise AppError(
                        422,
                        "VALIDATION_ERROR",
                        details={"field": "stage_routes.escalation", "reason": "unknown_role"},
                    )
                if (
                    not isinstance(channels, list)
                    or not channels
                    or any(c not in _CHANNELS for c in channels)
                ):
                    raise AppError(
                        422,
                        "VALIDATION_ERROR",
                        details={"field": "stage_routes.escalation", "reason": "unknown_channel"},
                    )


def _content_hash(stage_routes: dict[str, Any]) -> str:
    payload = json.dumps(stage_routes, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def _policy_row(conn: Connection, policy_id: UUID) -> dict[str, Any]:
    row = (
        conn.execute(
            text("SELECT * FROM notification_policies WHERE id = CAST(:id AS uuid) FOR UPDATE"),
            {"id": str(policy_id)},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise AppError(404, "NOT_FOUND")
    return dict(row)


def create_or_draft(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID | None,
    stage_routes: dict[str, Any],
    recovery_enabled: bool,
    request_id: UUID,
) -> dict[str, Any]:
    action = "notification_policy.draft"
    _require_manage(engine, caller, scope_id, request_id, action)
    _validate_routes(stage_routes)
    digest = _content_hash(stage_routes)
    try:
        with engine.begin() as conn:
            conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            if scope_id is not None and not allows(caller, "policy.manage", scope_id):
                raise AppError(403, "FORBIDDEN")
            row = (
                conn.execute(
                    text(
                        """SELECT id, version, enabled, active_version_id
                FROM notification_policies
                WHERE scope_id IS NOT DISTINCT FROM CAST(:scope AS uuid) FOR UPDATE"""
                    ),
                    {"scope": str(scope_id) if scope_id else None},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                policy_id = uuid4()
                conn.execute(
                    text(
                        """INSERT INTO notification_policies(id, scope_id, enabled)
                VALUES (:id, CAST(:scope AS uuid), false)"""
                    ),
                    {"id": policy_id, "scope": str(scope_id) if scope_id else None},
                )
                number = 1
            else:
                policy_id = row["id"]
                number = int(
                    conn.execute(
                        text(
                            """SELECT COALESCE(max(number), 0) + 1
                FROM policy_scope_versions WHERE policy_id = CAST(:id AS uuid)"""
                        ),
                        {"id": str(policy_id)},
                    ).scalar_one()
                )
            snapshot = {
                "stage_routes": stage_routes,
                "recovery_enabled": recovery_enabled,
                "fallback": {
                    "initial": {k: list(v) for k, v in ROUTES.items()},
                    "escalation": {
                        stage: {role: list(ch) for role, ch in mapping.items()}
                        for stage, mapping in STAGE_ROLES.items()
                    },
                },
            }
            conn.execute(
                text(
                    """INSERT INTO policy_scope_versions(
                id, policy_id, number, stage_routes, recovery_enabled, content_hash, snapshot)
            VALUES (:id, :pid, :number, CAST(:routes AS jsonb), :recovery,
                :hash, CAST(:snapshot AS jsonb))"""
                ),
                {
                    "id": uuid4(),
                    "pid": str(policy_id),
                    "number": number,
                    "routes": json.dumps(stage_routes),
                    "recovery": recovery_enabled,
                    "hash": digest,
                    "snapshot": json.dumps(snapshot),
                },
            )
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action=action,
                object_type="notification_policy",
                object_id=policy_id,
                request_id=request_id,
                result="SUCCESS",
                before=None,
                after={"number": number, "hash": digest},
            )
    except IntegrityError as exc:
        raise AppError(409, "VERSION_CONFLICT") from exc
    return {
        "policy_id": policy_id,
        "number": number,
        "enabled": bool(row["enabled"]) if row else False,
    }


def list_policies(
    engine: Engine, caller: Principal, *, scope_id: UUID | None, request_id: UUID
) -> dict[str, Any]:
    """加载（只读）：scope 策略要求成对权限，默认策略要求任一 policy.manage。"""
    if scope_id is not None:
        visible = allows(caller, "policy.manage", scope_id)
    else:
        visible = any(p == "policy.manage" for p, _ in caller.grant_pairs)
    if not visible:
        raise AppError(404, "NOT_FOUND")
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text(
                    """SELECT p.id, p.scope_id, p.enabled, p.version, p.created_at,
               v.id AS active_version_id, v.number AS active_number,
               v.stage_routes, v.recovery_enabled, v.content_hash,
               (SELECT max(number) FROM policy_scope_versions
                    WHERE policy_id = p.id) AS latest_number
        FROM notification_policies p
        LEFT JOIN policy_scope_versions v ON v.id = p.active_version_id
        WHERE (CAST(:scope AS uuid) IS NOT DISTINCT FROM p.scope_id)
        ORDER BY p.created_at DESC"""
                ),
                {"scope": str(scope_id) if scope_id else None},
            )
            .mappings()
            .all()
        )
    items = []
    for row in rows:
        routes = row["stage_routes"]
        if isinstance(routes, str):
            routes = json.loads(routes)
        items.append(
            {
                "id": row["id"],
                "scope_id": row["scope_id"],
                "enabled": bool(row["enabled"]),
                "version": int(row["version"]),
                "created_at": row["created_at"],
                "active_version_id": row["active_version_id"],
                "active_number": int(row["active_number"]) if row["active_number"] else None,
                "stage_routes": routes,
                "recovery_enabled": row["recovery_enabled"],
                "content_hash": row["content_hash"],
                "latest_number": int(row["latest_number"]) if row["latest_number"] else None,
            }
        )
    return {"items": items}


def get_policy(
    engine: Engine, caller: Principal, policy_id: UUID, request_id: UUID
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    """SELECT p.id, p.scope_id, p.enabled, p.version, p.created_at,
               v.id AS active_version_id, v.number AS active_number,
               v.stage_routes, v.recovery_enabled, v.content_hash
            FROM notification_policies p
            LEFT JOIN policy_scope_versions v ON v.id = p.active_version_id
            WHERE p.id = CAST(:id AS uuid)"""
                ),
                {"id": str(policy_id)},
            )
            .mappings()
            .one_or_none()
        )
        latest = None
        if row is not None:
            latest = (
                conn.execute(
                    text(
                        """SELECT id, number, stage_routes, recovery_enabled, content_hash,
                created_at FROM policy_scope_versions
                WHERE policy_id = CAST(:id AS uuid) ORDER BY number DESC LIMIT 1"""
                    ),
                    {"id": str(policy_id)},
                )
                .mappings()
                .one_or_none()
            )
    if row is None:
        raise AppError(404, "NOT_FOUND")
    # 读取授权与写侧同口径（设计 07:22）：scope 策略严格成对，默认策略要求
    # 任一 policy.manage 持有；不可见对象 404 掩码。
    scope_id = row["scope_id"]
    if scope_id is not None:
        visible = allows(caller, "policy.manage", scope_id)
    else:
        visible = any(p == "policy.manage" for p, _ in caller.grant_pairs)
    if not visible:
        raise AppError(404, "NOT_FOUND")
    routes = row["stage_routes"] if row["active_version_id"] else None
    if isinstance(routes, str):
        routes = json.loads(routes)
    latest_routes = latest["stage_routes"] if latest else None
    if isinstance(latest_routes, str):
        latest_routes = json.loads(latest_routes)
    return {
        "id": row["id"],
        "scope_id": row["scope_id"],
        "enabled": bool(row["enabled"]),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "active_version_id": row["active_version_id"],
        "active_number": int(row["active_number"]) if row["active_number"] is not None else None,
        "stage_routes": routes,
        "recovery_enabled": row["recovery_enabled"],
        "content_hash": row["content_hash"],
        "latest_number": int(latest["number"]) if latest else None,
        "latest_stage_routes": latest_routes,
        "latest_recovery_enabled": latest["recovery_enabled"] if latest else None,
        "latest_content_hash": latest["content_hash"] if latest else None,
    }


def _issues_for(conn: Connection, scope_id: UUID | None, stage_routes: dict[str, Any]) -> list[str]:
    """启用前校验：渠道已验证 + 角色组完整（复用 #21 口径，scope NULL 用全量）。"""
    issues: list[str] = []
    channels = {c.kind: c for c in conn.execute(text("SELECT * FROM channels"))}
    needed = set(_CHANNELS) - {"INBOX"}
    referenced: set[str] = set()
    initial = stage_routes.get("initial") or {}
    for _, channels_list in initial.items():
        referenced.update(channels_list)
    escalation = stage_routes.get("escalation") or {}
    for _, roles in escalation.items():
        for _, channels_list in roles.items():
            referenced.update(channels_list)
    referenced.discard("INBOX")
    for kind in sorted(referenced & needed):
        c = channels.get(kind)
        if not c or not c.enabled:
            issues.append(f"{kind}_DISABLED")
        elif not c.endpoint_ref or not c.credential_ref or c.verified_epoch != c.config_epoch:
            issues.append(f"{kind}_UNVERIFIED")
    # 只校验 stage_routes 实际引用的角色；escalation 缺省表示沿用常量回退，不检查组。
    # 默认策略（scope NULL）的全局组完整性属 DD-05 未决范畴，本 Issue 不检查。
    referenced_roles = set()
    if scope_id is not None and escalation:
        for roles in escalation.values():
            referenced_roles.update(roles)
    for role in sorted(referenced_roles & _ALL_ROLE_NAMES):
        count = conn.execute(
            text(
                """SELECT count(*) FROM notification_groups g
        JOIN contacts c USING(scope_id, user_id)
        JOIN users u ON u.id = c.user_id
        WHERE g.role = :role AND c.enabled AND u.enabled
          AND (CAST(:scope AS uuid) IS NULL OR g.scope_id = CAST(:scope AS uuid))"""
            ),
            {"role": role, "scope": str(scope_id) if scope_id else None},
        ).scalar_one()
        if not count:
            issues.append(f"{role}_MISSING")
    return issues


def validate_policy(
    engine: Engine, caller: Principal, policy_id: UUID, request_id: UUID
) -> dict[str, Any]:
    detail = get_policy(engine, caller, policy_id, request_id)
    routes = detail["latest_stage_routes"] or {}
    with engine.connect() as conn:
        issues = _issues_for(conn, detail["scope_id"], routes)
        conflicts: list[str] = []
        if detail["scope_id"] is not None:
            other = (
                conn.execute(
                    text(
                        """SELECT id FROM notification_policies
            WHERE scope_id = CAST(:scope AS uuid) AND enabled AND id <> CAST(:id AS uuid)"""
                    ),
                    {"scope": str(detail["scope_id"]), "id": str(policy_id)},
                )
                .scalars()
                .all()
            )
            conflicts = [str(o) for o in other]
        else:
            other = (
                conn.execute(
                    text(
                        """SELECT id FROM notification_policies
            WHERE scope_id IS NULL AND enabled AND id <> CAST(:id AS uuid)"""
                    ),
                    {"id": str(policy_id)},
                )
                .scalars()
                .all()
            )
            conflicts = [str(o) for o in other]
    # current=存在可启用版本；渠道/联系人漂移由 issues 实时拦截
    # （config_epoch 变更 → UNVERIFIED/DISABLED），不等同于 #21 快照比对语义。
    current = detail["latest_content_hash"] is not None
    return {
        "policy_id": policy_id,
        "issues": issues,
        "conflicts": conflicts,
        "current": current,
        "can_enable": not issues and not conflicts and current,
    }


def enable_policy(
    engine: Engine, caller: Principal, policy_id: UUID, request_id: UUID
) -> dict[str, Any]:
    result = validate_policy(engine, caller, policy_id, request_id)
    if result["issues"] or not result["current"]:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"issues": result["issues"], "current": result["current"]},
        )
    try:
        with engine.begin() as conn:
            row = _policy_row(conn, policy_id)
            scope_id = row["scope_id"]
            _require_manage(engine, caller, scope_id, request_id, "notification_policy.enable")
            latest = (
                conn.execute(
                    text(
                        """SELECT id, content_hash FROM policy_scope_versions
                WHERE policy_id = CAST(:id AS uuid) ORDER BY number DESC LIMIT 1"""
                    ),
                    {"id": str(policy_id)},
                )
                .mappings()
                .one_or_none()
            )
            if latest is None:
                raise AppError(
                    422, "VALIDATION_ERROR", details={"field": "policy", "reason": "no_version"}
                )
            conn.execute(
                text(
                    """UPDATE notification_policies
            SET enabled = true, active_version_id = CAST(:vid AS uuid), version = version + 1
            WHERE id = CAST(:id AS uuid)"""
                ),
                {"vid": str(latest["id"]), "id": str(policy_id)},
            )
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="notification_policy.enable",
                object_type="notification_policy",
                object_id=policy_id,
                request_id=request_id,
                result="SUCCESS",
                before={"enabled": bool(row["enabled"])},
                after={"active_version_id": str(latest["id"]), "hash": latest["content_hash"]},
            )
    except IntegrityError as exc:
        raise AppError(
            409,
            "POLICY_CONFLICT",
            details={"reason": "another_enabled_policy_same_scope"},
        ) from exc
    return get_policy(engine, caller, policy_id, request_id)


def disable_policy(
    engine: Engine, caller: Principal, policy_id: UUID, request_id: UUID
) -> dict[str, Any]:
    try:
        with engine.begin() as conn:
            row = _policy_row(conn, policy_id)
            scope_id = row["scope_id"]
            _require_manage(engine, caller, scope_id, request_id, "notification_policy.disable")
            conn.execute(
                text(
                    """UPDATE notification_policies
            SET enabled = false, version = version + 1 WHERE id = CAST(:id AS uuid)"""
                ),
                {"id": str(policy_id)},
            )
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="notification_policy.disable",
                object_type="notification_policy",
                object_id=policy_id,
                request_id=request_id,
                result="SUCCESS",
                before={"enabled": bool(row["enabled"])},
                after={"enabled": False},
            )
    except IntegrityError as exc:
        raise AppError(409, "VERSION_CONFLICT") from exc
    return get_policy(engine, caller, policy_id, request_id)


_ACTIVE_POLICY_SQL = text(
    """SELECT v.id AS version_id, v.stage_routes
    FROM notification_policies p
    JOIN policy_scope_versions v ON v.id = p.active_version_id
    WHERE p.enabled
      AND (p.scope_id = CAST(:scope AS uuid) OR p.scope_id IS NULL)
    ORDER BY p.scope_id NULLS LAST
    LIMIT 1"""
)


def _active_routes(conn: Connection, scope_id: UUID | None) -> tuple[Any, Any] | None:
    row = conn.execute(
        _ACTIVE_POLICY_SQL,
        {"scope": str(scope_id) if scope_id else None},
    ).first()
    if row is None:
        return None
    routes = row[1]
    if isinstance(routes, str):
        routes = json.loads(routes)
    return routes, row[0]


def resolve_initial(
    conn: Connection, scope_id: UUID | None, severity: str
) -> tuple[list[str], Any] | None:
    """业务优先 → 默认兜底 → None（调用方回退常量 ROUTES）。"""
    resolved = _active_routes(conn, scope_id)
    if resolved is None:
        return None
    routes, version_id = resolved
    initial = routes.get("initial")
    if not isinstance(initial, dict):
        return None
    channels = initial.get(severity)
    if not isinstance(channels, list) or not channels:
        return None
    return list(channels), version_id


def resolve_stage(
    conn: Connection, scope_id: UUID | None, stage: str
) -> tuple[dict[str, list[str]], Any] | None:
    """升级阶段路由：业务优先 → 默认兜底 → None（调用方回退常量 ROLES）。"""
    resolved = _active_routes(conn, scope_id)
    if resolved is None:
        return None
    routes, version_id = resolved
    escalation = routes.get("escalation")
    if not isinstance(escalation, dict):
        return None
    roles = escalation.get(stage)
    if not isinstance(roles, dict) or not roles:
        return None
    return {role: list(ch) for role, ch in roles.items()}, version_id
