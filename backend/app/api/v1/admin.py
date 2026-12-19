"""用户、角色、业务范围与审计读取。"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.schemas import (
    AuditModel,
    AuditPage,
    DisableBody,
    ErrorBody,
    PasswordBody,
    RoleAssignment,
    RoleCreate,
    RoleModel,
    RolePage,
    RolePatch,
    ScopeAssignment,
    ScopeCreate,
    ScopeModel,
    ScopePage,
    ScopePatch,
    UserCreate,
    UserModel,
    UserPage,
    UserPatch,
)
from app.core.failures import AppError
from app.domains.identity.service import (
    change_password,
    create_role,
    create_scope,
    create_user,
    disable_user,
    get_audit_detail,
    get_role_detail,
    get_user_detail,
    list_audit_page,
    list_role_page,
    list_scope_page,
    list_user_page,
    patch_role,
    patch_scope,
    patch_user,
    set_role_scopes,
    set_user_roles,
)

router = APIRouter(prefix="/admin", tags=["admin"])
_ERRORS = {401: {"model": ErrorBody}, 403: {"model": ErrorBody}, 409: {"model": ErrorBody}}
_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


@router.get("/users", response_model=UserPage, operation_id="admin_list_users", responses=_ERRORS)
def list_users(
    request: Request,
    search: str | None = Query(default=None, max_length=128),
    enabled: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_user_page(
        current_engine(request),
        current_settings(request),
        caller,
        search=search,
        enabled=enabled,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/users",
    response_model=UserModel,
    status_code=201,
    operation_id="admin_create_user",
    responses=_ERRORS,
)
def post_user(body: UserCreate, request: Request) -> Any:
    caller = require_user(request, write=True)
    result = create_user(
        current_engine(request),
        current_settings(request),
        caller,
        username=body.username,
        display_name=body.display_name,
        password=body.password,
        role_ids=body.role_ids,
        request_id=request_uuid(request),
        idempotency_key=_idempotency_key(request),
        raw_body=body.model_dump(mode="json"),
    )
    if result.status_code != 201:
        payload = UserModel.model_validate(result.body).model_dump_json()
        return Response(
            content=payload,
            status_code=result.status_code,
            media_type="application/json",
        )
    return result.body


@router.get(
    "/users/{user_id}",
    response_model=UserModel,
    operation_id="admin_get_user",
    responses=_ERRORS,
)
def get_user(user_id: UUID, request: Request) -> Any:
    caller = require_user(request, write=False)
    return get_user_detail(current_engine(request), caller, user_id, request_uuid(request))


@router.patch(
    "/users/{user_id}",
    response_model=UserModel,
    operation_id="admin_patch_user",
    responses=_ERRORS,
)
def patch_user_route(user_id: UUID, body: UserPatch, request: Request) -> Any:
    caller = require_user(request, write=True)
    return patch_user(
        current_engine(request),
        caller,
        user_id=user_id,
        version=parse_if_match(request.headers.get("if-match")),
        display_name=body.display_name,
        enabled=body.enabled,
        request_id=request_uuid(request),
    )


@router.put(
    "/users/{user_id}/roles",
    response_model=UserModel,
    operation_id="admin_set_user_roles",
    responses=_ERRORS,
)
def put_user_roles(user_id: UUID, body: RoleAssignment, request: Request) -> Any:
    caller = require_user(request, write=True)
    return set_user_roles(
        current_engine(request),
        caller,
        user_id=user_id,
        version=parse_if_match(request.headers.get("if-match")),
        role_ids=body.role_ids,
        request_id=request_uuid(request),
    )


@router.post(
    "/users/{user_id}/disable",
    response_model=UserModel,
    operation_id="admin_disable_user",
    responses=_ERRORS,
)
def post_disable(user_id: UUID, body: DisableBody, request: Request) -> Any:
    caller = require_user(request, write=True)
    return disable_user(
        current_engine(request),
        caller,
        user_id=user_id,
        version=parse_if_match(request.headers.get("if-match")),
        reason=body.reason,
        request_id=request_uuid(request),
    )


@router.post(
    "/users/{user_id}/password",
    response_model=UserModel,
    operation_id="admin_change_password",
    responses=_ERRORS,
)
def post_password(user_id: UUID, body: PasswordBody, request: Request) -> Any:
    caller = require_user(request, write=True)
    return change_password(
        current_engine(request),
        caller,
        user_id=user_id,
        version=parse_if_match(request.headers.get("if-match")),
        password=body.password,
        request_id=request_uuid(request),
    )


@router.get("/roles", response_model=RolePage, operation_id="admin_list_roles", responses=_ERRORS)
def list_roles(
    request: Request,
    search: str | None = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_role_page(
        current_engine(request),
        current_settings(request),
        caller,
        search=search,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/roles",
    response_model=RoleModel,
    status_code=201,
    operation_id="admin_create_role",
    responses=_ERRORS,
)
def post_role(body: RoleCreate, request: Request) -> Any:
    caller = require_user(request, write=True)
    return create_role(
        current_engine(request),
        caller,
        code=body.code,
        name=body.name,
        permission_codes=body.permission_codes,
        scope_ids=body.scope_ids,
        request_id=request_uuid(request),
    )


@router.get(
    "/roles/{role_id}",
    response_model=RoleModel,
    operation_id="admin_get_role",
    responses=_ERRORS,
)
def get_role(role_id: UUID, request: Request) -> Any:
    caller = require_user(request, write=False)
    return get_role_detail(current_engine(request), caller, role_id, request_uuid(request))


@router.patch(
    "/roles/{role_id}",
    response_model=RoleModel,
    operation_id="admin_patch_role",
    responses=_ERRORS,
)
def patch_role_route(role_id: UUID, body: RolePatch, request: Request) -> Any:
    caller = require_user(request, write=True)
    return patch_role(
        current_engine(request),
        caller,
        role_id=role_id,
        version=parse_if_match(request.headers.get("if-match")),
        name=body.name,
        permission_codes=body.permission_codes,
        request_id=request_uuid(request),
    )


@router.put(
    "/roles/{role_id}/scopes",
    response_model=RoleModel,
    operation_id="admin_set_role_scopes",
    responses=_ERRORS,
)
def put_role_scopes(role_id: UUID, body: ScopeAssignment, request: Request) -> Any:
    caller = require_user(request, write=True)
    return set_role_scopes(
        current_engine(request),
        caller,
        role_id=role_id,
        version=parse_if_match(request.headers.get("if-match")),
        scope_ids=body.scope_ids,
        request_id=request_uuid(request),
    )


@router.get(
    "/scopes",
    response_model=ScopePage,
    operation_id="admin_list_scopes",
    responses=_ERRORS,
)
def list_scopes(
    request: Request,
    search: str | None = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_scope_page(
        current_engine(request),
        current_settings(request),
        caller,
        search=search,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/scopes",
    response_model=ScopeModel,
    status_code=201,
    operation_id="admin_create_scope",
    responses=_ERRORS,
)
def post_scope(body: ScopeCreate, request: Request) -> Any:
    caller = require_user(request, write=True)
    return create_scope(
        current_engine(request),
        caller,
        code=body.code,
        name=body.name,
        request_id=request_uuid(request),
    )


@router.patch(
    "/scopes/{scope_id}",
    response_model=ScopeModel,
    operation_id="admin_patch_scope",
    responses=_ERRORS,
)
def patch_scope_route(scope_id: UUID, body: ScopePatch, request: Request) -> Any:
    caller = require_user(request, write=True)
    return patch_scope(
        current_engine(request),
        caller,
        scope_id=scope_id,
        version=parse_if_match(request.headers.get("if-match")),
        name=body.name,
        enabled=body.enabled,
        request_id=request_uuid(request),
    )


@router.get(
    "/audit-logs",
    response_model=AuditPage,
    operation_id="admin_list_audit_logs",
    responses=_ERRORS,
)
def list_audit_logs(
    request: Request,
    scope_id: UUID | None = None,
    actor: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=128),
    object: str | None = Query(default=None, max_length=128),
    object_id: UUID | None = None,
    action_prefix: str | None = Query(default=None, max_length=128),
    result: str | None = Query(default=None, max_length=32),
    request_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_audit_page(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        action=action,
        result=result,
        request_filter=request_id,
        object_id=object_id,
        action_prefix=action_prefix,
        actor=actor,
        object=object,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.get(
    "/audit-logs/{audit_id}",
    response_model=AuditModel,
    operation_id="admin_get_audit_log",
    responses=_ERRORS,
)
def get_audit_log(audit_id: UUID, request: Request) -> Any:
    caller = require_user(request, write=False)
    return get_audit_detail(current_engine(request), caller, audit_id, request_uuid(request))


def _idempotency_key(request: Request) -> str | None:
    value = request.headers.get("idempotency-key")
    if value is None or value == "":
        return None
    if _KEY.fullmatch(value) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "Idempotency-Key", "reason": "invalid"}]},
        )
    return value
