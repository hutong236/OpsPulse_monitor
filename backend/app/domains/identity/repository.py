"""身份表访问。只使用调用方给出的连接，不自行提交。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.domains.identity.authz import BusinessScopeRef, Principal, landing_route


@dataclass(frozen=True)
class UserRow:
    id: UUID
    username: str
    display_name: str
    password_hash: str
    enabled: bool
    auth_epoch: int
    version: int


@dataclass(frozen=True)
class SessionRow:
    id: UUID
    kind: str
    user_id: UUID | None
    auth_epoch: int
    csrf_hash: bytes
    expires_at: datetime
    idle_expires_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True)
class RoleRecord:
    id: UUID
    code: str
    name: str
    system: bool
    version: int
    permissions: tuple[str, ...]
    scopes: tuple[tuple[UUID, str, bool], ...]


@dataclass(frozen=True)
class ScopeRow:
    id: UUID
    code: str
    name: str
    kind: str
    enabled: bool
    version: int


def db_now(conn: Connection) -> datetime:
    value = conn.execute(text("SELECT now()")).scalar_one()
    if not isinstance(value, datetime):
        raise RuntimeError("数据库没有返回时间")
    return value


def insert_audit(
    conn: Connection,
    *,
    scope_id: UUID | None,
    actor_id: UUID | None,
    actor_type: str,
    action: str,
    object_type: str,
    object_id: UUID | None,
    request_id: UUID,
    result: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> UUID:
    audit_id = uuid4()
    conn.execute(
        text(
            """
            INSERT INTO audit_logs (
                id, scope_id, actor_id, actor_type, action, object_type, object_id,
                request_id, result, before, after
            ) VALUES (
                :id, :scope_id, :actor_id, :actor_type, :action, :object_type, :object_id,
                :request_id, :result, CAST(:before AS jsonb), CAST(:after AS jsonb)
            )
            """
        ),
        {
            "id": audit_id,
            "scope_id": scope_id,
            "actor_id": actor_id,
            "actor_type": actor_type,
            "action": action,
            "object_type": object_type,
            "object_id": object_id,
            "request_id": request_id,
            "result": result,
            "before": _json(before),
            "after": _json(after),
        },
    )
    return audit_id


def count_login_failures(
    conn: Connection, *, username: str, source: str, window_seconds: int
) -> int:
    value = conn.execute(
        text(
            """
            SELECT count(*)
            FROM audit_logs
            WHERE action = 'auth.login'
              AND result = 'FAILURE'
              AND occurred_at > now() - make_interval(secs => :window_seconds)
              AND after->>'username' = :username
              AND after->>'source' = :source
            """
        ),
        {"window_seconds": window_seconds, "username": username, "source": source},
    ).scalar_one()
    return int(value)


def count_users(conn: Connection) -> int:
    return int(conn.execute(text("SELECT count(*) FROM users")).scalar_one())


def find_user_by_username(conn: Connection, username: str) -> UserRow | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, username, display_name, password_hash, enabled, auth_epoch, version
            FROM users
            WHERE username = :username
            """
            ),
            {"username": username},
        )
        .mappings()
        .one_or_none()
    )
    return _user(row) if row else None


def lock_user(conn: Connection, user_id: UUID) -> UserRow | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, username, display_name, password_hash, enabled, auth_epoch, version
            FROM users
            WHERE id = :id
            FOR UPDATE
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .one_or_none()
    )
    return _user(row) if row else None


def insert_user(
    conn: Connection,
    *,
    user_id: UUID,
    username: str,
    display_name: str,
    password_hash: str,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO users (id, username, display_name, password_hash)
            VALUES (:id, :username, :display_name, :password_hash)
            """
        ),
        {
            "id": user_id,
            "username": username,
            "display_name": display_name,
            "password_hash": password_hash,
        },
    )


def insert_session(
    conn: Connection,
    *,
    session_id: UUID,
    token_hash: bytes,
    csrf_hash: bytes,
    kind: str,
    user_id: UUID | None,
    auth_epoch: int,
    absolute_seconds: int,
    idle_seconds: int,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO sessions (
                id, token_hash, csrf_hash, kind, user_id, auth_epoch, expires_at, idle_expires_at
            ) VALUES (
                :id, :token_hash, :csrf_hash, :kind, :user_id, :auth_epoch,
                now() + make_interval(secs => :absolute_seconds),
                now() + make_interval(secs => :idle_seconds)
            )
            """
        ),
        {
            "id": session_id,
            "token_hash": token_hash,
            "csrf_hash": csrf_hash,
            "kind": kind,
            "user_id": user_id,
            "auth_epoch": auth_epoch,
            "absolute_seconds": absolute_seconds,
            "idle_seconds": idle_seconds,
        },
    )


def lock_session_by_hash(conn: Connection, token_hash: bytes) -> SessionRow | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, kind, user_id, auth_epoch, csrf_hash, expires_at, idle_expires_at, revoked_at
            FROM sessions
            WHERE token_hash = :token_hash
            FOR UPDATE
            """
            ),
            {"token_hash": token_hash},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return SessionRow(
        id=row["id"],
        kind=row["kind"],
        user_id=row["user_id"],
        auth_epoch=int(row["auth_epoch"]),
        csrf_hash=bytes(row["csrf_hash"]),
        expires_at=row["expires_at"],
        idle_expires_at=row["idle_expires_at"],
        revoked_at=row["revoked_at"],
    )


def revoke_session(conn: Connection, session_id: UUID) -> None:
    conn.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
        {"id": session_id},
    )


def touch_idle(conn: Connection, session_id: UUID, idle_seconds: int) -> None:
    conn.execute(
        text(
            """
            UPDATE sessions
            SET idle_expires_at = now() + make_interval(secs => :idle_seconds)
            WHERE id = :id AND revoked_at IS NULL AND kind = 'USER'
            """
        ),
        {"id": session_id, "idle_seconds": idle_seconds},
    )


def rotate_csrf_hash(conn: Connection, session_id: UUID, csrf_hash: bytes) -> None:
    conn.execute(
        text("UPDATE sessions SET csrf_hash = :csrf_hash WHERE id = :id AND revoked_at IS NULL"),
        {"id": session_id, "csrf_hash": csrf_hash},
    )


def revoke_user_sessions(conn: Connection, user_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE sessions
            SET revoked_at = now()
            WHERE user_id = :user_id AND revoked_at IS NULL
            """
        ),
        {"user_id": user_id},
    )


def bump_epoch(conn: Connection, user_id: UUID) -> None:
    conn.execute(
        text(
            """
            UPDATE users
            SET auth_epoch = auth_epoch + 1, updated_at = now()
            WHERE id = :id
            """
        ),
        {"id": user_id},
    )


def replace_user_roles(conn: Connection, user_id: UUID, role_ids: list[UUID]) -> None:
    conn.execute(text("DELETE FROM user_roles WHERE user_id = :user_id"), {"user_id": user_id})
    for role_id in role_ids:
        conn.execute(
            text("INSERT INTO user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
            {"user_id": user_id, "role_id": role_id},
        )


def update_user_fields(
    conn: Connection,
    *,
    user_id: UUID,
    version: int,
    display_name: str | None,
    enabled: bool | None,
    password_hash: str | None,
    bump: bool,
) -> int:
    assignments = ["version = version + 1", "updated_at = now()"]
    params: dict[str, Any] = {"id": user_id, "version": version}
    if display_name is not None:
        assignments.append("display_name = :display_name")
        params["display_name"] = display_name
    if enabled is not None:
        assignments.append("enabled = :enabled")
        params["enabled"] = enabled
    if password_hash is not None:
        assignments.append("password_hash = :password_hash")
        params["password_hash"] = password_hash
    if bump:
        assignments.append("auth_epoch = auth_epoch + 1")
    result = conn.execute(
        text(
            f"""
            UPDATE users
            SET {", ".join(assignments)}
            WHERE id = :id AND version = :version
            """
        ),
        params,
    )
    return int(result.rowcount)


def get_user(conn: Connection, user_id: UUID) -> UserRow | None:
    return _user_plain(conn, user_id)


def load_principal(conn: Connection, user_id: UUID) -> Principal | None:
    user = _user_plain(conn, user_id)
    if user is None:
        return None
    role_rows = (
        conn.execute(
            text(
                """
            SELECT r.id, r.code
            FROM user_roles ur
            JOIN roles r ON r.id = ur.role_id
            WHERE ur.user_id = :id
            ORDER BY r.code
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .all()
    )
    perm_rows = (
        conn.execute(
            text(
                """
            SELECT ur.role_id, p.code, p.binding
            FROM user_roles ur
            JOIN role_permissions rp ON rp.role_id = ur.role_id
            JOIN permissions p ON p.id = rp.permission_id
            WHERE ur.user_id = :id
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .all()
    )
    scope_rows = (
        conn.execute(
            text(
                """
            SELECT rs.role_id, s.id AS scope_id, s.code, s.name, s.kind, s.enabled
            FROM user_roles ur
            JOIN role_scopes rs ON rs.role_id = ur.role_id
            JOIN scopes s ON s.id = rs.scope_id
            WHERE ur.user_id = :id
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .all()
    )
    perms_by_role: dict[UUID, list[tuple[str, str]]] = {}
    for row in perm_rows:
        perms_by_role.setdefault(row["role_id"], []).append((row["code"], row["binding"]))
    scopes_by_role: dict[UUID, list[tuple[UUID, str, str, str, bool]]] = {}
    for row in scope_rows:
        scopes_by_role.setdefault(row["role_id"], []).append(
            (row["scope_id"], row["code"], row["name"], row["kind"], bool(row["enabled"]))
        )
    pairs: set[tuple[str, UUID]] = set()
    globals_: set[str] = set()
    held: set[str] = set()
    business: dict[UUID, BusinessScopeRef] = {}
    for role in role_rows:
        role_perms = perms_by_role.get(role["id"], [])
        role_scopes = scopes_by_role.get(role["id"], [])
        for code, binding in role_perms:
            held.add(code)
            if binding == "GLOBAL":
                globals_.add(code)
                continue
            for scope_id, scope_code, scope_name, kind, enabled in role_scopes:
                if enabled and kind == "BUSINESS":
                    pairs.add((code, scope_id))
                    business.setdefault(
                        scope_id, BusinessScopeRef(id=scope_id, code=scope_code, name=scope_name)
                    )
    codes = {row["code"] for row in role_rows}
    return Principal(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        enabled=user.enabled,
        auth_epoch=user.auth_epoch,
        version=user.version,
        role_ids=tuple(row["id"] for row in role_rows),
        role_codes=tuple(row["code"] for row in role_rows),
        grant_pairs=frozenset(pairs),
        global_permissions=frozenset(globals_),
        held_permission_codes=frozenset(held),
        landing_route=landing_route(codes, pairs, globals_),
        business_scopes=tuple(business.values()),
    )


def list_role_ids(conn: Connection, user_id: UUID) -> list[UUID]:
    rows = conn.execute(
        text(
            """
            SELECT r.id
            FROM user_roles ur
            JOIN roles r ON r.id = ur.role_id
            WHERE ur.user_id = :id
            ORDER BY r.code
            """
        ),
        {"id": user_id},
    ).scalars()
    return list(rows)


def load_roles(conn: Connection, role_ids: list[UUID]) -> list[RoleRecord]:
    if not role_ids:
        return []
    records: list[RoleRecord] = []
    for role_id in role_ids:
        row = (
            conn.execute(
                text(
                    """
                SELECT id, code, name, system, version
                FROM roles
                WHERE id = :id
                """
                ),
                {"id": role_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            continue
        records.append(_role_record(conn, row))
    return records


def list_roles(
    conn: Connection, *, search: str | None, limit: int, offset: int
) -> tuple[list[RoleRecord], int]:
    where, params = _search_clause(search, "code", "name")
    total = int(
        conn.execute(text(f"SELECT count(*) FROM roles WHERE {where}"), params).scalar_one()
    )
    params = {**params, "limit": limit, "offset": offset}
    rows = (
        conn.execute(
            text(
                f"""
            SELECT id, code, name, system, version
            FROM roles
            WHERE {where}
            ORDER BY code
            LIMIT :limit OFFSET :offset
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_role_record(conn, row) for row in rows], total


def get_role(conn: Connection, role_id: UUID) -> RoleRecord | None:
    row = (
        conn.execute(
            text("SELECT id, code, name, system, version FROM roles WHERE id = :id FOR UPDATE"),
            {"id": role_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return _role_record(conn, row)


def insert_role(conn: Connection, *, role_id: UUID, code: str, name: str) -> None:
    conn.execute(
        text("INSERT INTO roles (id, code, name, system) VALUES (:id, :code, :name, false)"),
        {"id": role_id, "code": code, "name": name},
    )


def replace_role_permissions(conn: Connection, role_id: UUID, permission_ids: list[UUID]) -> int:
    conn.execute(text("DELETE FROM role_permissions WHERE role_id = :id"), {"id": role_id})
    for permission_id in permission_ids:
        conn.execute(
            text(
                """
                INSERT INTO role_permissions (role_id, permission_id)
                VALUES (:role_id, :permission_id)
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )
    result = conn.execute(
        text(
            """
            UPDATE roles
            SET version = version + 1, updated_at = now()
            WHERE id = :id
            RETURNING version
            """
        ),
        {"id": role_id},
    )
    return int(result.scalar_one())


def rename_role(conn: Connection, role_id: UUID, name: str, version: int) -> int:
    result = conn.execute(
        text(
            """
            UPDATE roles
            SET name = :name, version = version + 1, updated_at = now()
            WHERE id = :id AND version = :version
            """
        ),
        {"id": role_id, "name": name, "version": version},
    )
    return int(result.rowcount)


def replace_role_scopes(
    conn: Connection, role_id: UUID, scope_ids: list[UUID], version: int
) -> int:
    result = conn.execute(
        text(
            """
            UPDATE roles
            SET version = version + 1, updated_at = now()
            WHERE id = :id AND version = :version
            """
        ),
        {"id": role_id, "version": version},
    )
    if result.rowcount != 1:
        return 0
    conn.execute(text("DELETE FROM role_scopes WHERE role_id = :id"), {"id": role_id})
    for scope_id in scope_ids:
        conn.execute(
            text("INSERT INTO role_scopes (role_id, scope_id) VALUES (:role_id, :scope_id)"),
            {"role_id": role_id, "scope_id": scope_id},
        )
    return 1


def users_with_role(conn: Connection, role_id: UUID) -> list[UUID]:
    rows = conn.execute(
        text("SELECT user_id FROM user_roles WHERE role_id = :id"),
        {"id": role_id},
    ).scalars()
    return list(rows)


def other_permission_holders(conn: Connection, *, user_id: UUID, permission: str) -> int:
    value = conn.execute(
        text(
            """
            SELECT count(DISTINCT u.id)
            FROM users u
            JOIN user_roles ur ON ur.user_id = u.id
            JOIN role_permissions rp ON rp.role_id = ur.role_id
            JOIN permissions p ON p.id = rp.permission_id
            WHERE u.enabled = true AND u.id <> :user_id AND p.code = :permission
            """
        ),
        {"user_id": user_id, "permission": permission},
    ).scalar_one()
    return int(value)


def user_has_permission(conn: Connection, user_id: UUID, permission: str) -> bool:
    value = conn.execute(
        text(
            """
            SELECT 1
            FROM user_roles ur
            JOIN role_permissions rp ON rp.role_id = ur.role_id
            JOIN permissions p ON p.id = rp.permission_id
            WHERE ur.user_id = :user_id AND p.code = :permission
            LIMIT 1
            """
        ),
        {"user_id": user_id, "permission": permission},
    ).scalar_one_or_none()
    return value is not None


def list_users(
    conn: Connection,
    *,
    search: str | None,
    enabled: bool | None,
    limit: int,
    offset: int,
) -> tuple[list[UserRow], int]:
    clauses = ["TRUE"]
    params: dict[str, Any] = {}
    if search:
        clauses.append(
            "(username LIKE :pattern ESCAPE '!' OR display_name LIKE :pattern ESCAPE '!')"
        )
        params["pattern"] = _like(search)
    if enabled is not None:
        clauses.append("enabled = :enabled")
        params["enabled"] = enabled
    where = " AND ".join(clauses)
    total = int(
        conn.execute(text(f"SELECT count(*) FROM users WHERE {where}"), params).scalar_one()
    )
    rows = (
        conn.execute(
            text(
                f"""
            SELECT id, username, display_name, password_hash, enabled, auth_epoch, version
            FROM users
            WHERE {where}
            ORDER BY username
            LIMIT :limit OFFSET :offset
            """
            ),
            {**params, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    return [_user(row) for row in rows], total


def list_scopes(
    conn: Connection,
    *,
    search: str | None,
    include_quarantine: bool,
    limit: int,
    offset: int,
) -> tuple[list[ScopeRow], int]:
    clauses = ["TRUE"]
    params: dict[str, Any] = {}
    if not include_quarantine:
        clauses.append("kind <> 'QUARANTINE'")
    if search:
        clauses.append("(code LIKE :pattern ESCAPE '!' OR name LIKE :pattern ESCAPE '!')")
        params["pattern"] = _like(search)
    where = " AND ".join(clauses)
    total = int(
        conn.execute(text(f"SELECT count(*) FROM scopes WHERE {where}"), params).scalar_one()
    )
    rows = (
        conn.execute(
            text(
                f"""
            SELECT id, code, name, kind, enabled, version
            FROM scopes
            WHERE {where}
            ORDER BY code
            LIMIT :limit OFFSET :offset
            """
            ),
            {**params, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    return [_scope(row) for row in rows], total


def lock_scopes(conn: Connection, scope_ids: list[UUID]) -> list[ScopeRow]:
    found: list[ScopeRow] = []
    for scope_id in scope_ids:
        row = (
            conn.execute(
                text(
                    """
                SELECT id, code, name, kind, enabled, version
                FROM scopes
                WHERE id = :id
                FOR UPDATE
                """
                ),
                {"id": scope_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is not None:
            found.append(_scope(row))
    return found


def insert_scope(conn: Connection, *, scope_id: UUID, code: str, name: str) -> None:
    conn.execute(
        text(
            """
            INSERT INTO scopes (id, code, name, kind, enabled)
            VALUES (:id, :code, :name, 'BUSINESS', true)
            """
        ),
        {"id": scope_id, "code": code, "name": name},
    )


def update_scope(
    conn: Connection,
    *,
    scope_id: UUID,
    version: int,
    name: str | None,
    enabled: bool | None,
) -> int:
    assignments = ["version = version + 1", "updated_at = now()"]
    params: dict[str, Any] = {"id": scope_id, "version": version}
    if name is not None:
        assignments.append("name = :name")
        params["name"] = name
    if enabled is not None:
        assignments.append("enabled = :enabled")
        params["enabled"] = enabled
    result = conn.execute(
        text(
            f"""
            UPDATE scopes
            SET {", ".join(assignments)}
            WHERE id = :id AND version = :version
            """
        ),
        params,
    )
    return int(result.rowcount)


def scope_role_count(conn: Connection, scope_id: UUID) -> int:
    value = conn.execute(
        text("SELECT count(*) FROM role_scopes WHERE scope_id = :id"),
        {"id": scope_id},
    ).scalar_one()
    return int(value)


def get_scope(conn: Connection, scope_id: UUID) -> ScopeRow | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, code, name, kind, enabled, version
            FROM scopes WHERE id = :id
            """
            ),
            {"id": scope_id},
        )
        .mappings()
        .one_or_none()
    )
    return _scope(row) if row else None


def list_audits(
    conn: Connection,
    *,
    scope_ids: list[UUID],
    include_platform: bool,
    action: str | None,
    result: str | None,
    request_id: UUID | None,
    actor: str | None,
    object: str | None,
    object_id: UUID | None = None,
    action_prefix: str | None = None,
    start: datetime | None,
    end: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    visibility, params = _audit_visibility(scope_ids, include_platform)
    clauses = [visibility]
    if action:
        clauses.append("a.action = :action")
        params["action"] = action
    if result:
        clauses.append("a.result = :result")
        params["result"] = result
    if request_id:
        clauses.append("a.request_id = :request_id")
        params["request_id"] = request_id
    # 设计 02 契约：actor 按登录名等值；object 按 object_type 等值。
    if actor:
        clauses.append("u.username = :actor")
        params["actor"] = actor
    if object:
        clauses.append("a.object_type = :object_type")
        params["object_type"] = object
    # FR-RULE-06：按规则 ID 维度筛选 + 动作族前缀（如 rule.%）。
    if object_id:
        clauses.append("a.object_id = :object_id")
        params["object_id"] = object_id
    if action_prefix:
        escaped = action_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("a.action LIKE :action_prefix ESCAPE '\\'")
        params["action_prefix"] = escaped + "%"
    if start:
        clauses.append("a.occurred_at >= :start")
        params["start"] = start
    if end:
        clauses.append("a.occurred_at < :end")
        params["end"] = end
    where = " AND ".join(clauses)
    total = int(
        conn.execute(
            text(
                f"SELECT count(*) FROM audit_logs a "
                f"LEFT JOIN users u ON u.id = a.actor_id WHERE {where}"
            ),
            params,
        ).scalar_one()
    )
    rows = (
        conn.execute(
            text(
                f"""
            SELECT a.id, a.scope_id, a.actor_id, u.display_name AS actor_display, a.actor_type,
                   a.action, a.object_type, a.object_id, a.request_id, a.result,
                   a.before, a.after, a.occurred_at
            FROM audit_logs a
            LEFT JOIN users u ON u.id = a.actor_id
            WHERE {where}
            ORDER BY a.occurred_at DESC, a.id DESC
            LIMIT :limit OFFSET :offset
            """
            ),
            {**params, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows], total


def get_audit(conn: Connection, audit_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT a.id, a.scope_id, a.actor_id, u.display_name AS actor_display, a.actor_type,
                   a.action, a.object_type, a.object_id, a.request_id, a.result,
                   a.before, a.after, a.occurred_at
            FROM audit_logs a
            LEFT JOIN users u ON u.id = a.actor_id
            WHERE a.id = :id
            """
            ),
            {"id": audit_id},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row else None


def idempotency_lock(conn: Connection, lock_key: str) -> None:
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": lock_key},
    )


def idempotency_get(
    conn: Connection, *, actor_key: str, operation: str, key: str
) -> dict[str, Any] | None:
    row = (
        conn.execute(
            text(
                """
            SELECT request_hash, status_code, response, expires_at
            FROM idempotency_keys
            WHERE actor_key = :actor_key AND operation = :operation AND key = :key
            FOR UPDATE
            """
            ),
            {"actor_key": actor_key, "operation": operation, "key": key},
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row else None


def idempotency_insert(
    conn: Connection,
    *,
    actor_key: str,
    operation: str,
    key: str,
    request_hash: str,
    ttl_seconds: int,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO idempotency_keys (
                id, actor_key, operation, key, request_hash, expires_at
            ) VALUES (
                :id, :actor_key, :operation, :key, :request_hash,
                now() + make_interval(secs => :ttl_seconds)
            )
            """
        ),
        {
            "id": uuid4(),
            "actor_key": actor_key,
            "operation": operation,
            "key": key,
            "request_hash": request_hash,
            "ttl_seconds": ttl_seconds,
        },
    )


def idempotency_delete(conn: Connection, *, actor_key: str, operation: str, key: str) -> None:
    conn.execute(
        text(
            """
            DELETE FROM idempotency_keys
            WHERE actor_key = :actor_key AND operation = :operation AND key = :key
            """
        ),
        {"actor_key": actor_key, "operation": operation, "key": key},
    )


def idempotency_finish(
    conn: Connection,
    *,
    actor_key: str,
    operation: str,
    key: str,
    status_code: int,
    response: dict[str, Any],
) -> None:
    conn.execute(
        text(
            """
            UPDATE idempotency_keys
            SET status_code = :status_code, response = CAST(:response AS jsonb)
            WHERE actor_key = :actor_key AND operation = :operation AND key = :key
            """
        ),
        {
            "actor_key": actor_key,
            "operation": operation,
            "key": key,
            "status_code": status_code,
            "response": json.dumps(response, ensure_ascii=False),
        },
    )


def _audit_visibility(scope_ids: list[UUID], include_platform: bool) -> tuple[str, dict[str, Any]]:
    parts: list[str] = []
    params: dict[str, Any] = {}
    if scope_ids:
        holders = []
        for index, scope_id in enumerate(scope_ids):
            name = f"scope_{index}"
            holders.append(f":{name}")
            params[name] = scope_id
        parts.append(f"a.scope_id IN ({', '.join(holders)})")
    if include_platform:
        parts.append("a.scope_id IS NULL")
    if not parts:
        return "FALSE", params
    return f"({' OR '.join(parts)})", params


def _role_record(conn: Connection, row: Any) -> RoleRecord:
    permissions = conn.execute(
        text(
            """
            SELECT p.code
            FROM role_permissions rp
            JOIN permissions p ON p.id = rp.permission_id
            WHERE rp.role_id = :id
            ORDER BY p.code
            """
        ),
        {"id": row["id"]},
    ).scalars()
    scopes = (
        conn.execute(
            text(
                """
            SELECT s.id, s.kind, s.enabled
            FROM role_scopes rs
            JOIN scopes s ON s.id = rs.scope_id
            WHERE rs.role_id = :id
            ORDER BY s.code
            """
            ),
            {"id": row["id"]},
        )
        .mappings()
        .all()
    )
    return RoleRecord(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        system=bool(row["system"]),
        version=int(row["version"]),
        permissions=tuple(permissions),
        scopes=tuple((item["id"], item["kind"], bool(item["enabled"])) for item in scopes),
    )


def _user_plain(conn: Connection, user_id: UUID) -> UserRow | None:
    row = (
        conn.execute(
            text(
                """
            SELECT id, username, display_name, password_hash, enabled, auth_epoch, version
            FROM users WHERE id = :id
            """
            ),
            {"id": user_id},
        )
        .mappings()
        .one_or_none()
    )
    return _user(row) if row else None


def _user(row: Any) -> UserRow:
    return UserRow(
        id=row["id"],
        username=row["username"],
        display_name=row["display_name"],
        password_hash=row["password_hash"],
        enabled=bool(row["enabled"]),
        auth_epoch=int(row["auth_epoch"]),
        version=int(row["version"]),
    )


def _scope(row: Any) -> ScopeRow:
    return ScopeRow(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        kind=row["kind"],
        enabled=bool(row["enabled"]),
        version=int(row["version"]),
    )


def _search_clause(search: str | None, left: str, right: str) -> tuple[str, dict[str, Any]]:
    if not search:
        return "TRUE", {}
    return (
        f"({left} LIKE :pattern ESCAPE '!' OR {right} LIKE :pattern ESCAPE '!')",
        {"pattern": _like(search)},
    )


def _like(value: str) -> str:
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


def _json(value: dict[str, Any] | None) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, default=_json_default)


def _json_default(value: Any) -> str:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)
