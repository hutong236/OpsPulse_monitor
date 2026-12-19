import json
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import idempotency_finish, load_principal
from app.domains.identity.service import canonical_hash, idempotency_enter
from app.domains.notification.adapters import adapter_for
from app.domains.notification.delivery import ROUTES
from app.domains.notification.service import write

ROLES = {"FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER"}


def mask_ref(ref: str | None) -> str | None:
    """渠道凭据/webhook 引用只保留末 4 位（设计 02：credential_ref_masked）。"""
    if not ref:
        return None
    return f"****{ref[-4:]}"


def check(engine: Engine, caller: Principal, scope: UUID) -> dict[str, Any]:
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        snapshot = _snapshot(conn, caller, scope)
        last = conn.execute(
            text("""SELECT version,snapshot FROM policy_versions
            WHERE scope_id=:s ORDER BY version DESC LIMIT 1"""),
            {"s": scope},
        ).first()
        return {
            "issues": snapshot["issues"],
            "routes": ROUTES,
            "delivery_enabled": False,
            "version": last.version if last else 0,
            "current": bool(last and last.snapshot == snapshot),
        }


def draft(
    engine: Engine, caller: Principal, request: UUID, scope: UUID, epoch: int
) -> dict[str, Any]:
    with write(engine, caller, request, "policy.manage", scope) as (db, changes):
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        snapshot = _snapshot(db, caller, scope)
        try:
            version = db.scalar(
                text("""INSERT INTO policy_versions(scope_id,version,snapshot)
                SELECT :s,:v,CAST(:data AS jsonb) WHERE :epoch=(
                    SELECT COALESCE(max(version),0) FROM policy_versions WHERE scope_id=:s)
                ON CONFLICT DO NOTHING RETURNING version"""),
                {"s": scope, "v": epoch + 1, "epoch": epoch, "data": json.dumps(snapshot)},
            )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "40001":
                raise AppError(409, "VERSION_CONFLICT") from exc
            raise
        if not version:
            raise AppError(409, "VERSION_CONFLICT")
        changes.update(scope_id=scope, version=version)
        return {"version": version, "delivery_enabled": False}


def _snapshot(conn: Connection, caller: Principal, scope: UUID) -> dict[str, Any]:
    if not allows(caller, "policy.manage", scope):
        raise AppError(403, "FORBIDDEN")
    issues = []
    channels = {c.kind: c for c in conn.execute(text("SELECT * FROM channels"))}
    for kind in ("SMS", "EMAIL", "WECOM"):
        c = channels.get(kind)
        if not c or not c.enabled:
            issues.append(kind + "_DISABLED")
        elif not c.endpoint_ref or not c.credential_ref or c.verified_epoch != c.config_epoch:
            issues.append(kind + "_UNVERIFIED")
    members = conn.execute(
        text("""SELECT g.role,c.user_id,c.endpoint_refs,
            bool_or(p.code='alert.read') AS can_read,bool_or(p.code='inbox.read') AS inbox
        FROM notification_groups g JOIN contacts c USING(scope_id,user_id)
        JOIN users u ON u.id=c.user_id
        LEFT JOIN user_roles ur ON ur.user_id=u.id
        LEFT JOIN role_scopes rs ON rs.role_id=ur.role_id AND rs.scope_id=c.scope_id
        LEFT JOIN role_permissions rp ON rp.role_id=rs.role_id
        LEFT JOIN permissions p ON p.id=rp.permission_id
        WHERE c.enabled AND u.enabled AND c.scope_id=:scope
        GROUP BY g.role,c.user_id,c.endpoint_refs"""),
        {"scope": scope},
    ).all()
    for role in sorted(ROLES):
        group = [m for m in members if m.role == role]
        if not group:
            issues.append(role + "_MISSING")
        elif any(not m.can_read or not m.inbox for m in group):
            issues.append(role + "_UNAUTHORIZED")
        elif any(
            not m.endpoint_refs.get(kind) for m in group for kind in ("WECOM", "SMS", "EMAIL")
        ):
            issues.append(role + "_INCOMPLETE")
    epochs = {
        str(r.user_id): r.config_epoch
        for r in conn.execute(
            text("SELECT user_id,config_epoch FROM contacts WHERE scope_id=:s"), {"s": scope}
        )
    }
    return {
        "issues": issues,
        "routes": {k: list(v) for k, v in ROUTES.items()},
        "channels": {k: c.config_epoch for k, c in channels.items()},
        "contacts": epochs,
        "effective_members": sorted(
            [[m.role, str(m.user_id), bool(m.can_read), bool(m.inbox)] for m in members]
        ),
        "delivery_enabled": False,
    }


def channels(engine: Engine, caller: Principal) -> list[dict[str, Any]]:
    if not allows(caller, "channel.manage"):
        raise AppError(403, "FORBIDDEN")
    with engine.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                text("""SELECT kind,enabled,credential_ref,
            endpoint_ref,config_epoch,verified_epoch FROM channels ORDER BY kind""")
            ).mappings()
        ]
    # 设计 02：credential_ref_masked——webhook/凭据引用只回掩码，明文不出领域层。
    for row in rows:
        row["credential_ref"] = mask_ref(row.get("credential_ref"))
        row["endpoint_ref"] = mask_ref(row.get("endpoint_ref"))
    return rows


_MASKED_SHAPE = "****"


def _resolve_refs(conn: Connection, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """掩码回写保护：请求引用为掩码形态时沿用已存原文（防止重新保存覆盖真实 webhook）。

    掩码值且无已存行 → 422（必须提供真实引用）。FEISHU 额外做 webhook 形态校验。
    """
    existing = (
        conn.execute(
            text("SELECT credential_ref,endpoint_ref FROM channels WHERE kind = :kind"),
            {"kind": kind},
        )
        .mappings()
        .first()
    )
    for field in ("credential_ref", "endpoint_ref"):
        value = data.get(field)
        if isinstance(value, str) and value.startswith(_MASKED_SHAPE):
            if existing is None or not existing.get(field):
                raise AppError(
                    422,
                    "VALIDATION_ERROR",
                    details={"field": field, "reason": "masked_without_source"},
                )
            data[field] = existing[field]
    if kind == "FEISHU":
        adapter = adapter_for("FEISHU")
        validation = adapter.validate(data.get("endpoint_ref") or "")
        if not validation.ok:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "endpoint_ref", "reason": validation.reason},
            )
    return data


def configure_channel(
    engine: Engine, caller: Principal, request: UUID, epoch: int, data: dict[str, Any]
) -> dict[str, Any]:
    with write(engine, caller, request, "channel.manage", None) as (db, changes):
        if not allows(caller, "channel.manage"):
            raise AppError(403, "FORBIDDEN")
        if epoch == 0:
            statement = """INSERT INTO channels (kind,enabled,credential_ref,endpoint_ref)
                VALUES (:kind,:enabled,:credential_ref,:endpoint_ref)
                ON CONFLICT DO NOTHING RETURNING *"""
        else:
            statement = """UPDATE channels SET enabled=:enabled,credential_ref=:credential_ref,
                endpoint_ref=:endpoint_ref,config_epoch=config_epoch+1,verified_epoch=NULL
                WHERE kind=:kind AND config_epoch=:epoch RETURNING *"""
        payload = _resolve_refs(db, data.get("kind", ""), dict(data))
        row = db.execute(text(statement), dict(payload, epoch=epoch)).mappings().first()
        if not row:
            raise AppError(409, "VERSION_CONFLICT")
        changes.update(kind=row["kind"], enabled=row["enabled"], epoch=row["config_epoch"])
        result = dict(row)
        result["credential_ref"] = mask_ref(result.get("credential_ref"))
        result["endpoint_ref"] = mask_ref(result.get("endpoint_ref"))
        return result


_CHANNEL_KINDS = frozenset({"WECOM", "SMS", "EMAIL", "FEISHU"})


def test_channel(
    engine: Engine,
    caller: Principal,
    request: UUID,
    *,
    kind: str,
    expected_epoch: int,
    test_contact_id: UUID,
    key: str,
    ttl: int,
) -> dict[str, Any]:
    """独立 TEST 测试发送（设计 02：POST /channels/{id}/test）：不产生真实告警事件。

    - channel.manage 全局权限；未知渠道/越权 → DENIED 审计 + 403/404。
    - epoch 前置（不符 409）；禁用渠道 INVALID_STATE（禁用无发送）。
    - 收件人必须是显式启用的联系人（不做任何默认收件人推断，DD-05 未决）。
    - Idempotency-Key：同键同请求回放原 202 结果；异摘要 409。
    """
    with write(engine, caller, request, "channel.test", None) as (db, changes):
        if not allows(caller, "channel.manage"):
            raise AppError(403, "FORBIDDEN")
        if kind not in _CHANNEL_KINDS:
            raise AppError(404, "NOT_FOUND")
        channel = (
            db.execute(
                text("SELECT enabled, config_epoch FROM channels WHERE kind = :kind"),
                {"kind": kind},
            )
            .mappings()
            .first()
        )
        if channel is None:
            raise AppError(404, "NOT_FOUND")
        # 幂等重放先于版本前置（同 DEVELOPMENT 既有重放原则：权限之后、重放直接返回
        # 原结果，不因渠道重配置 epoch 前进而 409）。
        actor = str(caller.user_id)
        digest = canonical_hash(
            {
                "kind": kind,
                "expected_epoch": expected_epoch,
                "test_contact_id": str(test_contact_id),
            }
        )
        replay = idempotency_enter(
            db,
            actor_key=actor,
            operation="channel.test",
            key=key,
            request_hash=digest,
            ttl_seconds=ttl,
        )
        if replay:
            return {"job_id": replay["response"]["job_id"]}
        if channel["config_epoch"] != expected_epoch:
            raise AppError(409, "VERSION_CONFLICT")
        if not channel["enabled"]:
            raise AppError(409, "INVALID_STATE")
        # contacts 复合主键 (scope_id,user_id)：test_contact_id 为联系人的 user_id，
        # 须恰有一条启用记录，避免跨范围歧义（不做默认收件人推断）。
        contact_rows = (
            db.execute(
                text(
                    "SELECT scope_id, user_id FROM contacts "
                    "WHERE user_id = CAST(:id AS uuid) AND enabled"
                ),
                {"id": str(test_contact_id)},
            )
            .mappings()
            .all()
        )
        if len(contact_rows) != 1:
            raise AppError(
                422, "VALIDATION_ERROR", details={"field": "test_contact_id", "reason": "invalid"}
            )
        contact = contact_rows[0]
        job = uuid4()
        db.execute(
            text(
                """INSERT INTO notification_jobs
                (id,scope_id,event_id,recipient_user_id,stage,channel_kind,simulated,
                 provider_key,interval_key)
                VALUES (CAST(:id AS uuid),CAST(:scope AS uuid),NULL,CAST(:user AS uuid),
                 'TEST',:kind,true,:key,'-')"""
            ),
            {
                "id": str(job),
                "scope": str(contact["scope_id"]),
                "user": str(contact["user_id"]),
                "kind": kind,
                "key": sha256(f"{job}{kind}".encode()).hexdigest(),
            },
        )
        response = {"job_id": str(job)}
        idempotency_finish(
            db,
            actor_key=actor,
            operation="channel.test",
            key=key,
            status_code=202,
            response=response,
        )
        changes.update(kind=kind, job_id=str(job), stage="TEST")
        return {"job_id": str(job)}


def contacts(
    engine: Engine, caller: Principal, scope: UUID, page: int, size: int
) -> dict[str, Any]:
    if not allows(caller, "contact.manage", scope):
        raise AppError(403, "FORBIDDEN")
    with engine.begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        params = {"s": scope, "size": size, "offset": (page - 1) * size}
        total = db.scalar(text("SELECT count(*) FROM contacts WHERE scope_id=:s"), params)
        rows = (
            db.execute(
                text("""SELECT c.*,ARRAY(SELECT role FROM notification_groups g
              WHERE g.scope_id=c.scope_id AND g.user_id=c.user_id ORDER BY role) AS roles
            FROM contacts c WHERE c.scope_id=:s ORDER BY c.user_id LIMIT :size OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
        return {"items": rows, "page": page, "page_size": size, "total": total}


def configure_contact(
    engine: Engine, caller: Principal, request: UUID, epoch: int, data: dict[str, Any]
) -> dict[str, Any]:
    scope = data["scope_id"]
    user = data["user_id"]
    with write(engine, caller, request, "contact.manage", user) as (db, changes):
        if not allows(caller, "contact.manage", scope):
            raise AppError(403, "FORBIDDEN")
        if len(data["roles"]) != len(set(data["roles"])):
            raise AppError(422, "VALIDATION_ERROR")
        if data["enabled"] or not epoch:
            target = load_principal(db, user)
            if not target or not target.enabled or not allows(target, "alert.read", scope):
                raise AppError(422, "VALIDATION_ERROR")
        params = {
            "scope": scope,
            "user": user,
            "epoch": epoch,
            "enabled": data["enabled"],
            "refs": json.dumps(data["endpoint_refs"]),
        }
        if epoch == 0:
            statement = """INSERT INTO contacts (scope_id,user_id,enabled,endpoint_refs)
                VALUES (:scope,:user,:enabled,CAST(:refs AS jsonb)) ON CONFLICT DO NOTHING
                RETURNING config_epoch"""
        else:
            statement = """UPDATE contacts SET enabled=:enabled,endpoint_refs=CAST(:refs AS jsonb),
                config_epoch=config_epoch+1 WHERE scope_id=:scope AND user_id=:user
                AND config_epoch=:epoch RETURNING config_epoch"""
        updated = db.scalar(text(statement), params)
        if not updated:
            raise AppError(409, "VERSION_CONFLICT")
        db.execute(
            text("""DELETE FROM notification_groups
            WHERE scope_id=:scope AND user_id=:user"""),
            params,
        )
        for role in data["roles"]:
            db.execute(
                text("""INSERT INTO notification_groups(scope_id,user_id,role)
                VALUES(:scope,:user,:role)"""),
                dict(params, role=role),
            )
        changes.update(scope_id=scope, epoch=updated, roles=data["roles"], enabled=data["enabled"])
        return dict(data, config_epoch=updated)
