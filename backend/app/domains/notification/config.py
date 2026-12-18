import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.repository import load_principal
from app.domains.notification.delivery import ROUTES
from app.domains.notification.service import write

ROLES = {"FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER"}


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
        return [
            dict(r)
            for r in conn.execute(
                text("""SELECT kind,enabled,credential_ref,
            endpoint_ref,config_epoch,verified_epoch FROM channels ORDER BY kind""")
            ).mappings()
        ]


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
        row = db.execute(text(statement), dict(data, epoch=epoch)).mappings().first()
        if not row:
            raise AppError(409, "VERSION_CONFLICT")
        changes.update(kind=row["kind"], enabled=row["enabled"], epoch=row["config_epoch"])
        return dict(row)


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
