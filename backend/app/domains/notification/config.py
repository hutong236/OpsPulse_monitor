from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.notification.delivery import ROUTES

ROLES = {"FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER"}


def check(engine: Engine, caller: Principal, scope: UUID) -> dict[str, Any]:
    if not allows(caller, "policy.manage", scope):
        raise AppError(403, "FORBIDDEN")
    issues = []
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        channels = {c.kind: c for c in conn.execute(text("SELECT * FROM channels"))}
        for kind in ("SMS", "EMAIL", "WECOM"):
            c = channels.get(kind)
            if not c or not c.enabled:
                issues.append(kind + "_DISABLED")
            elif not c.endpoint_ref or not c.credential_ref or c.verified_epoch != c.config_epoch:
                issues.append(kind + "_UNVERIFIED")
        roles = set(
            conn.scalars(
                text("""SELECT DISTINCT g.role FROM notification_groups g
            JOIN contacts c USING(scope_id,user_id) JOIN users u ON u.id=c.user_id
            JOIN user_roles ur ON ur.user_id=u.id JOIN role_scopes rs ON rs.role_id=ur.role_id
            JOIN role_permissions rp ON rp.role_id=rs.role_id
            JOIN permissions p ON p.id=rp.permission_id
            WHERE c.enabled AND u.enabled AND c.scope_id=:scope AND rs.scope_id=c.scope_id
            AND p.code='alert.read'"""),
                {"scope": scope},
            )
        )
        issues.extend(role + "_MISSING" for role in sorted(ROLES - roles))
    return {"issues": issues, "routes": ROUTES, "delivery_enabled": False}
