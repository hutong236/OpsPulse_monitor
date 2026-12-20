"""身份用例。口令散列在事务外完成，成功审计与业务写入同一事务。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows, audit_separation_violated, redact_document
from app.domains.identity.catalog import PERMISSION_BY_CODE, SYSTEM_ROLE_CODES, stable_id
from app.domains.identity.passwords import dummy_verify, hash_password, verify_password
from app.domains.identity.repository import (
    RoleRecord,
    ScopeRow,
    UserRow,
    bump_epoch,
    count_login_failures,
    count_users,
    db_now,
    find_user_by_username,
    get_audit,
    get_role,
    get_scope,
    get_user,
    idempotency_delete,
    idempotency_finish,
    idempotency_get,
    idempotency_insert,
    idempotency_lock,
    insert_audit,
    insert_role,
    insert_scope,
    insert_session,
    insert_user,
    list_audits,
    list_role_ids,
    list_roles,
    list_scopes,
    list_users,
    load_principal,
    load_roles,
    lock_scopes,
    lock_session_by_hash,
    lock_user,
    other_permission_holders,
    rename_role,
    replace_role_permissions,
    replace_role_scopes,
    replace_user_roles,
    revoke_session,
    revoke_user_sessions,
    rotate_csrf_hash,
    scope_role_count,
    touch_idle,
    update_scope,
    update_user_fields,
    user_has_permission,
    users_with_role,
)
from app.domains.identity.tokens import digest, matches, new_secret
from app.domains.identity.validation import (
    assert_password,
    clean_display_name,
    normalize_code,
    normalize_username,
)


@dataclass(frozen=True)
class IssuedSecret:
    token: str | None
    csrf: str
    max_age: int


@dataclass(frozen=True)
class LiveSession:
    session_id: UUID
    kind: str
    csrf_hash: bytes
    principal: Principal | None


@dataclass(frozen=True)
class CommandResult:
    status_code: int
    body: dict[str, Any]
    issued: IssuedSecret | None = None


def issue_csrf(engine: Engine, settings: Settings, cookie_token: str | None) -> IssuedSecret:
    live = authenticate(engine, settings, cookie_token)
    if live is not None and live.kind == "USER" and live.principal is not None:
        csrf = new_secret()
        with engine.begin() as conn:
            rotate_csrf_hash(conn, live.session_id, digest(csrf))
        return IssuedSecret(token=None, csrf=csrf, max_age=settings.session_absolute_seconds)
    token = new_secret()
    csrf = new_secret()
    with engine.begin() as conn:
        insert_session(
            conn,
            session_id=uuid4(),
            token_hash=digest(token),
            csrf_hash=digest(csrf),
            kind="BOOTSTRAP",
            user_id=None,
            auth_epoch=0,
            absolute_seconds=settings.bootstrap_ttl_seconds,
            idle_seconds=settings.bootstrap_ttl_seconds,
        )
    return IssuedSecret(token=token, csrf=csrf, max_age=settings.bootstrap_ttl_seconds)


def authenticate(engine: Engine, settings: Settings, token: str | None) -> LiveSession | None:
    if token is None or token == "" or len(token) > 512:
        return None
    with engine.begin() as conn:
        now = db_now(conn)
        row = lock_session_by_hash(conn, digest(token))
        if _row_unusable(row, now):
            return None
        if row.kind == "BOOTSTRAP":
            return LiveSession(row.id, row.kind, bytes(row.csrf_hash), None)
        if row.user_id is None:
            revoke_session(conn, row.id)
            return None
        user = lock_user(conn, row.user_id)
        if user is None or not user.enabled or user.auth_epoch != row.auth_epoch:
            revoke_session(conn, row.id)
            return None
        touch_idle(conn, row.id, settings.session_idle_seconds)
        principal = load_principal(conn, user.id)
        if principal is None:
            return None
        return LiveSession(row.id, "USER", bytes(row.csrf_hash), principal)


def login(
    engine: Engine,
    settings: Settings,
    *,
    cookie_token: str | None,
    csrf_presented: str | None,
    username: str,
    password: str,
    source: str,
    request_id: UUID,
) -> CommandResult:
    try:
        normalized = normalize_username(username)
    except AppError:
        dummy_verify(password)
        _login_failure(engine, username="invalid", source=source, request_id=request_id)
        raise AppError(401, "INVALID_CREDENTIAL") from None
    with engine.connect() as conn:
        failures = count_login_failures(
            conn,
            username=normalized,
            source=source,
            window_seconds=settings.login_failure_window_seconds,
        )
    if failures >= settings.login_failure_limit:
        raise AppError(
            429,
            "RATE_LIMITED",
            headers={"Retry-After": str(settings.login_failure_window_seconds)},
        )
    preview = _preview_session(engine, cookie_token)
    if preview is None or preview.kind != "BOOTSTRAP":
        raise AppError(401, "AUTH_REQUIRED")
    if not matches(preview.csrf_hash, csrf_presented):
        record_csrf_denied(engine, principal=None, request_id=request_id, source=source)
        raise AppError(403, "CSRF_INVALID")
    with engine.connect() as conn:
        existing = find_user_by_username(conn, normalized)
    verified_hash = existing.password_hash if existing is not None else None
    password_ok = (
        existing is not None
        and existing.enabled
        and verify_password(existing.password_hash, password)
    )
    if not password_ok:
        if existing is None:
            dummy_verify(password)
        _login_failure(engine, username=normalized, source=source, request_id=request_id)
        raise AppError(401, "INVALID_CREDENTIAL")
    token = new_secret()
    csrf = new_secret()
    with engine.begin() as conn:
        now = db_now(conn)
        current = lock_session_by_hash(conn, digest(cookie_token or ""))
        if (
            current is None
            or current.kind != "BOOTSTRAP"
            or not _session_live(
                current.revoked_at, current.expires_at, current.idle_expires_at, now
            )
            or not matches(current.csrf_hash, csrf_presented)
        ):
            raise AppError(401, "AUTH_REQUIRED")
        user = lock_user(conn, existing.id) if existing is not None else None
        if user is None or not user.enabled or user.password_hash != verified_hash:
            raise AppError(401, "INVALID_CREDENTIAL")
        revoke_session(conn, current.id)
        insert_session(
            conn,
            session_id=uuid4(),
            token_hash=digest(token),
            csrf_hash=digest(csrf),
            kind="USER",
            user_id=user.id,
            auth_epoch=user.auth_epoch,
            absolute_seconds=settings.session_absolute_seconds,
            idle_seconds=settings.session_idle_seconds,
        )
        principal = load_principal(conn, user.id)
        if principal is None:
            raise AppError(401, "AUTH_REQUIRED")
        insert_audit(
            conn,
            scope_id=None,
            actor_id=user.id,
            actor_type="USER",
            action="auth.login",
            object_type="session",
            object_id=user.id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"username": normalized},
        )
        body = principal_payload(principal, csrf)
    return CommandResult(
        200,
        body,
        IssuedSecret(token=token, csrf=csrf, max_age=settings.session_absolute_seconds),
    )


def logout(engine: Engine, live: LiveSession, request_id: UUID) -> None:
    if live.principal is None:
        raise AppError(401, "AUTH_REQUIRED")
    with engine.begin() as conn:
        revoke_session(conn, live.session_id)
        insert_audit(
            conn,
            scope_id=None,
            actor_id=live.principal.user_id,
            actor_type="USER",
            action="auth.logout",
            object_type="session",
            object_id=live.session_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"username": live.principal.username},
        )


def read_me(engine: Engine, settings: Settings, cookie_token: str | None) -> dict[str, Any]:
    live = authenticate(engine, settings, cookie_token)
    if live is None or live.principal is None:
        raise AppError(401, "AUTH_REQUIRED")
    csrf = new_secret()
    with engine.begin() as conn:
        rotate_csrf_hash(conn, live.session_id, digest(csrf))
    return principal_payload(live.principal, csrf)


def bootstrap_admin(
    engine: Engine,
    *,
    username: str,
    display_name: str,
    password: str,
    request_id: UUID,
) -> UUID:
    normalized = normalize_username(username)
    visible_name = clean_display_name(display_name)
    assert_password(password, normalized)
    password_hash = hash_password(password)
    user_id = uuid4()
    with engine.begin() as conn:
        idempotency_lock(conn, "opspulse-bootstrap")
        if count_users(conn) > 0:
            raise AppError(409, "INVALID_STATE", "已经存在用户，拒绝再次引导")
        insert_user(
            conn,
            user_id=user_id,
            username=normalized,
            display_name=visible_name,
            password_hash=password_hash,
        )
        replace_user_roles(conn, user_id, [stable_id("role", "admin")])
        insert_audit(
            conn,
            scope_id=None,
            actor_id=user_id,
            actor_type="SYSTEM",
            action="user.bootstrap",
            object_type="user",
            object_id=user_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"username": normalized, "display_name": visible_name},
        )
    return user_id


def list_user_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    search: str | None,
    enabled: bool | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "user.manage", request_id, "user.list", "user")
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        rows, total = list_users(
            conn, search=search, enabled=enabled, limit=page_size, offset=offset
        )
        items = [user_payload(conn, row) for row in rows]
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_user(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    username: str,
    display_name: str,
    password: str,
    role_ids: list[UUID],
    request_id: UUID,
    idempotency_key: str | None,
    raw_body: dict[str, Any],
) -> CommandResult:
    _require(engine, caller, "user.manage", request_id, "user.create", "user")
    if role_ids and "role.manage" not in caller.global_permissions:
        _deny(engine, caller, request_id, "user.create", "user", None)
    normalized = normalize_username(username)
    visible_name = clean_display_name(display_name)
    assert_password(password, normalized)
    password_hash = hash_password(password)
    unique_roles = list(dict.fromkeys(role_ids))
    if len(unique_roles) != len(role_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "role_ids", "reason": "duplicate"}]},
        )
    _precheck_roles(engine, caller, unique_roles, request_id)
    try:
        with engine.begin() as conn:
            replay = idempotency_enter(
                conn,
                actor_key=str(caller.user_id),
                operation="user.create",
                key=idempotency_key,
                request_hash=canonical_hash(raw_body),
                ttl_seconds=settings.idempotency_ttl_seconds,
            )
            if replay is not None:
                return CommandResult(int(replay["status_code"]), replay["response"])
            roles = _locked_roles(conn, unique_roles)
            _ensure_grantable(caller, roles)
            _ensure_separation(roles)
            if find_user_by_username(conn, normalized) is not None:
                raise AppError(409, "INVALID_STATE", "用户名已存在")
            user_id = uuid4()
            insert_user(
                conn,
                user_id=user_id,
                username=normalized,
                display_name=visible_name,
                password_hash=password_hash,
            )
            replace_user_roles(conn, user_id, [role.id for role in roles])
            created = get_user(conn, user_id)
            if created is None:
                raise AppError(500, "INTERNAL_ERROR")
            body = user_payload(conn, created)
            insert_audit(
                conn,
                scope_id=None,
                actor_id=caller.user_id,
                actor_type="USER",
                action="user.create",
                object_type="user",
                object_id=user_id,
                request_id=request_id,
                result="SUCCESS",
                before=None,
                after={
                    "username": normalized,
                    "display_name": visible_name,
                    "role_ids": body["role_ids"],
                },
            )
            if idempotency_key:
                idempotency_finish(
                    conn,
                    actor_key=str(caller.user_id),
                    operation="user.create",
                    key=idempotency_key,
                    status_code=201,
                    response=body,
                )
            return CommandResult(201, body)
    except IntegrityError:
        raise AppError(409, "INVALID_STATE", "用户名已存在") from None


def get_user_detail(
    engine: Engine,
    caller: Principal,
    user_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "user.manage", request_id, "user.read", "user")
    with engine.connect() as conn:
        user = get_user(conn, user_id)
        if user is None:
            raise AppError(404, "NOT_FOUND")
        return user_payload(conn, user)


def patch_user(
    engine: Engine,
    caller: Principal,
    *,
    user_id: UUID,
    version: int,
    display_name: str | None,
    enabled: bool | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "user.manage", request_id, "user.update", "user")
    if display_name is None and enabled is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "body", "reason": "empty"}]},
        )
    visible_name = clean_display_name(display_name) if display_name is not None else None
    with engine.begin() as conn:
        current = lock_user(conn, user_id)
        if current is None:
            raise AppError(404, "NOT_FOUND")
        if enabled is False:
            _keep_last_manager(conn, user_id, will_hold=False)
        changed = update_user_fields(
            conn,
            user_id=user_id,
            version=version,
            display_name=visible_name,
            enabled=enabled,
            password_hash=None,
            bump=enabled is not None and enabled != current.enabled,
        )
        if changed != 1:
            _version_conflict(conn, user_id)
        if enabled is not None and enabled != current.enabled:
            revoke_user_sessions(conn, user_id)
        updated = get_user(conn, user_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = user_payload(conn, updated)
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="user.update",
            object_type="user",
            object_id=user_id,
            request_id=request_id,
            result="SUCCESS",
            before={"display_name": current.display_name, "enabled": current.enabled},
            after={"display_name": updated.display_name, "enabled": updated.enabled},
        )
        return body


def disable_user(
    engine: Engine,
    caller: Principal,
    *,
    user_id: UUID,
    version: int,
    reason: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "user.manage", request_id, "user.disable", "user")
    cleaned_reason = reason.strip()
    if not cleaned_reason or len(cleaned_reason) > 500:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "reason", "reason": "invalid"}]},
        )
    with engine.begin() as conn:
        current = lock_user(conn, user_id)
        if current is None:
            raise AppError(404, "NOT_FOUND")
        if not current.enabled:
            raise AppError(409, "INVALID_STATE", "用户已经禁用")
        _keep_last_manager(conn, user_id, will_hold=False)
        changed = update_user_fields(
            conn,
            user_id=user_id,
            version=version,
            display_name=None,
            enabled=False,
            password_hash=None,
            bump=True,
        )
        if changed != 1:
            _version_conflict(conn, user_id)
        revoke_user_sessions(conn, user_id)
        updated = get_user(conn, user_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = user_payload(conn, updated)
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="user.disable",
            object_type="user",
            object_id=user_id,
            request_id=request_id,
            result="SUCCESS",
            before={"enabled": True},
            after={"enabled": False, "reason": cleaned_reason},
        )
        return body


def change_password(
    engine: Engine,
    caller: Principal,
    *,
    user_id: UUID,
    version: int,
    password: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "user.manage", request_id, "user.password", "user")
    with engine.connect() as conn:
        existing = get_user(conn, user_id)
    if existing is None:
        raise AppError(404, "NOT_FOUND")
    assert_password(password, existing.username)
    password_hash = hash_password(password)
    with engine.begin() as conn:
        current = lock_user(conn, user_id)
        if current is None:
            raise AppError(404, "NOT_FOUND")
        changed = update_user_fields(
            conn,
            user_id=user_id,
            version=version,
            display_name=None,
            enabled=None,
            password_hash=password_hash,
            bump=True,
        )
        if changed != 1:
            _version_conflict(conn, user_id)
        revoke_user_sessions(conn, user_id)
        updated = get_user(conn, user_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="user.password",
            object_type="user",
            object_id=user_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"password_changed": True},
        )
        return user_payload(conn, updated)


def set_user_roles(
    engine: Engine,
    caller: Principal,
    *,
    user_id: UUID,
    version: int,
    role_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "user.roles", "user")
    unique_roles = list(dict.fromkeys(role_ids))
    if len(unique_roles) != len(role_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "role_ids", "reason": "duplicate"}]},
        )
    _precheck_roles(engine, caller, unique_roles, request_id)
    with engine.begin() as conn:
        current = lock_user(conn, user_id)
        if current is None:
            raise AppError(404, "NOT_FOUND")
        if current.version != version:
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": current.version})
        roles = _locked_roles(conn, unique_roles)
        _ensure_grantable(caller, roles)
        _ensure_separation(roles)
        will_hold = any("role.manage" in role.permissions for role in roles)
        _keep_last_manager(conn, user_id, will_hold=will_hold)
        before_ids = [str(item) for item in list_role_ids(conn, user_id)]
        replace_user_roles(conn, user_id, [role.id for role in roles])
        changed = update_user_fields(
            conn,
            user_id=user_id,
            version=version,
            display_name=None,
            enabled=None,
            password_hash=None,
            bump=True,
        )
        if changed != 1:
            _version_conflict(conn, user_id)
        revoke_user_sessions(conn, user_id)
        updated = get_user(conn, user_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = user_payload(conn, updated)
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="user.roles",
            object_type="user",
            object_id=user_id,
            request_id=request_id,
            result="SUCCESS",
            before={"role_ids": before_ids},
            after={"role_ids": body["role_ids"]},
        )
        return body


def list_role_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    search: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "role.list", "role")
    with engine.connect() as conn:
        rows, total = list_roles(
            conn, search=search, limit=page_size, offset=(page - 1) * page_size
        )
        items = [role_payload(row, include_quarantine=_sees_quarantine(caller)) for row in rows]
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_role(
    engine: Engine,
    caller: Principal,
    *,
    code: str,
    name: str,
    permission_codes: list[str],
    scope_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "role.create", "role")
    normalized = normalize_code(code, "code")
    if normalized in SYSTEM_ROLE_CODES:
        raise AppError(409, "INVALID_STATE", "不能使用系统角色代码")
    visible_name = clean_display_name(name)
    permission_ids = _permission_ids(caller, permission_codes)
    with engine.begin() as conn:
        scopes = _delegate_scopes(conn, caller, scope_ids)
        role_id = uuid4()
        insert_role(conn, role_id=role_id, code=normalized, name=visible_name)
        current_version = replace_role_permissions(conn, role_id, permission_ids)
        if scopes:
            replace_role_scopes(conn, role_id, [row.id for row in scopes], current_version)
        created = get_role(conn, role_id)
        if created is None:
            raise AppError(500, "INTERNAL_ERROR")
        body = role_payload(created, include_quarantine=_sees_quarantine(caller))
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="role.create",
            object_type="role",
            object_id=role_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"code": normalized, "permission_codes": body["permission_codes"]},
        )
        return body


def get_role_detail(
    engine: Engine, caller: Principal, role_id: UUID, request_id: UUID
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "role.read", "role")
    with engine.connect() as conn:
        role = get_role(conn, role_id)
        if role is None:
            raise AppError(404, "NOT_FOUND")
        return role_payload(role, include_quarantine=_sees_quarantine(caller))


def patch_role(
    engine: Engine,
    caller: Principal,
    *,
    role_id: UUID,
    version: int,
    name: str | None,
    permission_codes: list[str] | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "role.update", "role")
    if name is None and permission_codes is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "body", "reason": "empty"}]},
        )
    visible_name = clean_display_name(name) if name is not None else None
    with engine.begin() as conn:
        role = get_role(conn, role_id)
        if role is None:
            raise AppError(404, "NOT_FOUND")
        if role.version != version:
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": role.version})
        expected_version = role.version
        if permission_codes is not None and set(permission_codes) != set(role.permissions):
            if role.system:
                raise AppError(409, "INVALID_STATE", "系统角色的权限不可修改")
            permission_ids = _permission_ids(caller, permission_codes)
            expected_version = replace_role_permissions(conn, role_id, permission_ids)
            for affected in users_with_role(conn, role_id):
                bump_epoch(conn, affected)
                revoke_user_sessions(conn, affected)
        if visible_name is not None:
            renamed = rename_role(conn, role_id, visible_name, expected_version)
            if renamed != 1:
                fresh = get_role(conn, role_id)
                current_version = fresh.version if fresh else expected_version
                raise AppError(
                    409, "VERSION_CONFLICT", details={"current_version": current_version}
                )
        updated = get_role(conn, role_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = role_payload(updated, include_quarantine=_sees_quarantine(caller))
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="role.update",
            object_type="role",
            object_id=role_id,
            request_id=request_id,
            result="SUCCESS",
            before={"name": role.name, "permission_codes": list(role.permissions)},
            after={"name": updated.name, "permission_codes": list(updated.permissions)},
        )
        return body


def set_role_scopes(
    engine: Engine,
    caller: Principal,
    *,
    role_id: UUID,
    version: int,
    scope_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "role.scopes", "role")
    unique_scopes = list(dict.fromkeys(scope_ids))
    if len(unique_scopes) != len(scope_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "scope_ids", "reason": "duplicate"}]},
        )
    with engine.begin() as conn:
        role = get_role(conn, role_id)
        if role is None:
            raise AppError(404, "NOT_FOUND")
        scopes = _delegate_scopes(conn, caller, unique_scopes)
        before = [str(item[0]) for item in role.scopes]
        changed = replace_role_scopes(conn, role_id, [row.id for row in scopes], version)
        if changed != 1:
            fresh = get_role(conn, role_id)
            if fresh is None:
                raise AppError(404, "NOT_FOUND")
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": fresh.version})
        for affected in users_with_role(conn, role_id):
            bump_epoch(conn, affected)
            revoke_user_sessions(conn, affected)
        updated = get_role(conn, role_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = role_payload(updated, include_quarantine=_sees_quarantine(caller))
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action="role.scopes",
            object_type="role",
            object_id=role_id,
            request_id=request_id,
            result="SUCCESS",
            before={"scope_ids": before},
            after={"scope_ids": body["scope_ids"]},
        )
        return body


def list_scope_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    search: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "scope.list", "scope")
    with engine.connect() as conn:
        rows, total = list_scopes(
            conn,
            search=search,
            include_quarantine=_sees_quarantine(caller),
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        items = [scope_payload(row) for row in rows]
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_scope(
    engine: Engine,
    caller: Principal,
    *,
    code: str,
    name: str,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "scope.create", "scope")
    normalized = normalize_code(code, "code")
    if normalized == "quarantine":
        raise AppError(409, "INVALID_STATE", "不能创建隔离域")
    visible_name = clean_display_name(name)
    scope_id = uuid4()
    try:
        with engine.begin() as conn:
            insert_scope(conn, scope_id=scope_id, code=normalized, name=visible_name)
            created = get_scope(conn, scope_id)
            if created is None:
                raise AppError(500, "INTERNAL_ERROR")
            body = scope_payload(created)
            insert_audit(
                conn,
                scope_id=scope_id,
                actor_id=caller.user_id,
                actor_type="USER",
                action="scope.create",
                object_type="scope",
                object_id=scope_id,
                request_id=request_id,
                result="SUCCESS",
                before=None,
                after={"code": normalized, "name": visible_name},
            )
            return body
    except IntegrityError:
        raise AppError(409, "INVALID_STATE", "范围代码已存在") from None


def patch_scope(
    engine: Engine,
    caller: Principal,
    *,
    scope_id: UUID,
    version: int,
    name: str | None,
    enabled: bool | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require(engine, caller, "role.manage", request_id, "scope.update", "scope")
    if name is None and enabled is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "body", "reason": "empty"}]},
        )
    visible_name = clean_display_name(name) if name is not None else None
    with engine.begin() as conn:
        current = get_scope(conn, scope_id)
        if current is None or (current.kind == "QUARANTINE" and not _sees_quarantine(caller)):
            raise AppError(404, "NOT_FOUND")
        if current.kind == "QUARANTINE":
            raise AppError(409, "INVALID_STATE", "隔离域不可修改")
        if enabled is False and scope_role_count(conn, scope_id) > 0:
            raise AppError(409, "INVALID_STATE", "范围仍被角色引用")
        changed = update_scope(
            conn,
            scope_id=scope_id,
            version=version,
            name=visible_name,
            enabled=enabled,
        )
        if changed != 1:
            fresh = get_scope(conn, scope_id)
            if fresh is None:
                raise AppError(404, "NOT_FOUND")
            raise AppError(409, "VERSION_CONFLICT", details={"current_version": fresh.version})
        updated = get_scope(conn, scope_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        body = scope_payload(updated)
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="scope.update",
            object_type="scope",
            object_id=scope_id,
            request_id=request_id,
            result="SUCCESS",
            before={"name": current.name, "enabled": current.enabled},
            after={"name": updated.name, "enabled": updated.enabled},
        )
        return body


def list_audit_page(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    action: str | None,
    result: str | None,
    request_filter: UUID | None,
    actor: str | None,
    object: str | None,
    start: datetime | None,
    end: datetime | None,
    page: int,
    page_size: int,
    request_id: UUID,
    object_id: UUID | None = None,
    action_prefix: str | None = None,
) -> dict[str, Any]:
    granted = [item for permission, item in caller.grant_pairs if permission == "audit.read"]
    if not granted:
        _deny(engine, caller, request_id, "audit.list", "audit_log", None)
    if scope_id is not None and not allows(caller, "audit.read", scope_id):
        _deny(engine, caller, request_id, "audit.list", "audit_log", scope_id)
    selected = [scope_id] if scope_id is not None else granted
    with engine.connect() as conn:
        rows, total = list_audits(
            conn,
            scope_ids=selected,
            include_platform=scope_id is None,
            action=action,
            result=result,
            request_id=request_filter,
            actor=actor,
            object=object,
            object_id=object_id,
            action_prefix=action_prefix,
            start=start,
            end=end,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        items = [audit_payload(row) for row in rows]
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def get_audit_detail(
    engine: Engine,
    caller: Principal,
    audit_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    granted = [item for permission, item in caller.grant_pairs if permission == "audit.read"]
    if not granted:
        _deny(engine, caller, request_id, "audit.read", "audit_log", audit_id)
    with engine.connect() as conn:
        row = get_audit(conn, audit_id)
    if row is None:
        raise AppError(404, "NOT_FOUND")
    scope_id = row["scope_id"]
    if scope_id is not None and not allows(caller, "audit.read", scope_id):
        raise AppError(404, "NOT_FOUND")
    return audit_payload(row)


def record_csrf_denied(
    engine: Engine,
    *,
    principal: Principal | None,
    request_id: UUID,
    source: str,
) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=None if principal is None else principal.user_id,
            actor_type="ANONYMOUS" if principal is None else "USER",
            action="auth.csrf",
            object_type="session",
            object_id=None,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={"source": source},
        )


def principal_payload(principal: Principal, csrf_token: str) -> dict[str, Any]:
    grants = [
        {"permission": permission, "scope_id": str(scope_id)}
        for permission, scope_id in sorted(
            principal.grant_pairs, key=lambda item: (item[0], str(item[1]))
        )
    ]
    business_scopes = [
        {"id": str(item.id), "code": item.code, "name": item.name}
        for item in sorted(principal.business_scopes, key=lambda item: (item.code, str(item.id)))
    ]
    return {
        "user_id": str(principal.user_id),
        "display_name": principal.display_name,
        "role_codes": list(principal.role_codes),
        "grants": grants,
        "business_scopes": business_scopes,
        "global_permissions": sorted(principal.global_permissions),
        "landing_route": principal.landing_route,
        "auth_epoch": principal.auth_epoch,
        "csrf_token": csrf_token,
    }


def user_payload(conn: Any, user: UserRow) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "enabled": user.enabled,
        "version": user.version,
        "role_ids": [str(item) for item in list_role_ids(conn, user.id)],
    }


def role_payload(role: RoleRecord, *, include_quarantine: bool) -> dict[str, Any]:
    scopes = [
        str(scope_id)
        for scope_id, kind, _enabled in role.scopes
        if include_quarantine or kind != "QUARANTINE"
    ]
    return {
        "id": str(role.id),
        "code": role.code,
        "name": role.name,
        "system": role.system,
        "permission_codes": list(role.permissions),
        "scope_ids": scopes,
        "version": role.version,
    }


def scope_payload(scope: ScopeRow) -> dict[str, Any]:
    return {
        "id": str(scope.id),
        "code": scope.code,
        "name": scope.name,
        "kind": scope.kind,
        "enabled": scope.enabled,
        "version": scope.version,
    }


def audit_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "actor_display": row["actor_display"],
        "actor_type": row["actor_type"],
        "action": row["action"],
        "object_type": row["object_type"],
        "object_id": None if row["object_id"] is None else str(row["object_id"]),
        "scope_id": None if row["scope_id"] is None else str(row["scope_id"]),
        "result": row["result"],
        "request_id": str(row["request_id"]),
        "occurred_at": row["occurred_at"].isoformat(),
        "before": redact_document(row["before"]),
        "after": redact_document(row["after"]),
    }


def _preview_session(engine: Engine, token: str | None) -> LiveSession | None:
    if token is None or token == "" or len(token) > 512:
        return None
    with engine.connect() as conn:
        now = db_now(conn)
        row = lock_session_by_hash(conn, digest(token))
        if _row_unusable(row, now):
            return None
        return LiveSession(row.id, row.kind, bytes(row.csrf_hash), None)


def _row_unusable(row: object, now: datetime) -> bool:
    if row is None:
        return True
    return not _session_live(row.revoked_at, row.expires_at, row.idle_expires_at, now)


def _session_live(
    revoked_at: datetime | None,
    expires_at: datetime,
    idle_expires_at: datetime,
    now: datetime,
) -> bool:
    return revoked_at is None and expires_at > now and idle_expires_at > now


def _login_failure(engine: Engine, *, username: str, source: str, request_id: UUID) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=None,
            actor_type="ANONYMOUS",
            action="auth.login",
            object_type="session",
            object_id=None,
            request_id=request_id,
            result="FAILURE",
            before=None,
            after={"username": username, "source": source},
        )


def _require(
    engine: Engine,
    caller: Principal,
    permission: str,
    request_id: UUID,
    action: str,
    object_type: str,
) -> None:
    if permission not in caller.global_permissions:
        _deny(engine, caller, request_id, action, object_type, None)


def _deny(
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
            scope_id=object_id if object_type == "scope" else None,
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
    raise AppError(403, "FORBIDDEN")


def _precheck_roles(
    engine: Engine,
    caller: Principal,
    role_ids: list[UUID],
    request_id: UUID,
) -> None:
    if not role_ids:
        return
    with engine.connect() as conn:
        roles = load_roles(conn, role_ids)
    if len(roles) != len(role_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "role_ids", "reason": "unknown"}]},
        )
    try:
        _ensure_grantable(caller, roles)
    except AppError:
        _deny(engine, caller, request_id, "role.grant", "role", None)
    _ensure_separation(roles)


def _locked_roles(conn: Any, role_ids: list[UUID]) -> list[RoleRecord]:
    roles = [get_role(conn, role_id) for role_id in role_ids]
    if any(role is None for role in roles):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "role_ids", "reason": "unknown"}]},
        )
    return [role for role in roles if role is not None]


def _ensure_grantable(caller: Principal, roles: list[RoleRecord]) -> None:
    for role in roles:
        if not set(role.permissions) <= caller.held_permission_codes:
            raise AppError(403, "FORBIDDEN")


def _ensure_separation(roles: list[RoleRecord]) -> None:
    if audit_separation_violated([set(role.permissions) for role in roles]):
        raise AppError(409, "INVALID_STATE", "审计角色不能与业务角色同时绑定")


def _keep_last_manager(conn: Any, user_id: UUID, *, will_hold: bool) -> None:
    if will_hold or not user_has_permission(conn, user_id, "role.manage"):
        return
    if other_permission_holders(conn, user_id=user_id, permission="role.manage") == 0:
        raise AppError(409, "INVALID_STATE", "不能移除最后一个角色管理员")


def _permission_ids(caller: Principal, codes: list[str]) -> list[UUID]:
    if not codes or len(set(codes)) != len(codes):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "permission_codes", "reason": "invalid"}]},
        )
    if not set(codes) <= caller.held_permission_codes:
        raise AppError(403, "FORBIDDEN")
    ids: list[UUID] = []
    for code in codes:
        item = PERMISSION_BY_CODE.get(code)
        if item is None or code == "webhook.ingest":
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "permission_codes", "reason": "unknown"}]},
            )
        ids.append(item.id)
    return ids


def _delegate_scopes(conn: Any, caller: Principal, scope_ids: list[UUID]) -> list[ScopeRow]:
    if "role.manage" not in caller.global_permissions:
        raise AppError(403, "FORBIDDEN")
    found = lock_scopes(conn, scope_ids)
    if len(found) != len(scope_ids):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "scope_ids", "reason": "unknown"}]},
        )
    for scope in found:
        if scope.kind == "QUARANTINE" and not _sees_quarantine(caller):
            raise AppError(403, "FORBIDDEN")
        if scope.kind not in {"BUSINESS", "QUARANTINE"}:
            raise AppError(422, "VALIDATION_ERROR")
    return found


def _sees_quarantine(caller: Principal) -> bool:
    return "raw.unbound.read" in caller.global_permissions


def _version_conflict(conn: Any, user_id: UUID) -> None:
    current = get_user(conn, user_id)
    if current is None:
        raise AppError(404, "NOT_FOUND")
    raise AppError(409, "VERSION_CONFLICT", details={"current_version": current.version})


def idempotency_enter(
    conn: Any,
    *,
    actor_key: str,
    operation: str,
    key: str | None,
    request_hash: str,
    ttl_seconds: int,
) -> dict[str, Any] | None:
    if not key:
        return None
    idempotency_lock(conn, f"{actor_key}:{operation}:{key}")
    row = idempotency_get(conn, actor_key=actor_key, operation=operation, key=key)
    now = db_now(conn)
    if row is not None and row["expires_at"] <= now:
        idempotency_delete(conn, actor_key=actor_key, operation=operation, key=key)
        row = None
    if row is None:
        idempotency_insert(
            conn,
            actor_key=actor_key,
            operation=operation,
            key=key,
            request_hash=request_hash,
            ttl_seconds=ttl_seconds,
        )
        return None
    if row["request_hash"] != request_hash or row["status_code"] is None:
        raise AppError(409, "IDEMPOTENCY_CONFLICT")
    return {"status_code": row["status_code"], "response": row["response"]}


def canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _page(
    items: list[dict[str, Any]],
    total: int,
    page: int,
    page_size: int,
    as_of: datetime,
    business_tz: str,
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "as_of": as_of.isoformat(),
        "business_timezone": business_tz,
    }
