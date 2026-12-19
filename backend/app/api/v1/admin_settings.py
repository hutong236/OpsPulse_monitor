"""系统配置路由（S8-01 / #32）：读取、版本化更新与影响预览（settings.manage 全局权限）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.schemas import ErrorBody
from app.api.v1.settings_schemas import (
    AdminSettingsView,
    SettingsImpact,
    SettingsPatch,
)
from app.domains.platform import settings as settings_domain

router = APIRouter(prefix="/admin", tags=["admin"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    428: {"model": ErrorBody},
}


@router.get(
    "/settings",
    response_model=AdminSettingsView,
    operation_id="admin_settings_get",
    responses=_ERRORS,
)
def get_settings(request: Request) -> Any:
    caller = require_user(request, write=False)
    return settings_domain.settings_view(current_engine(request), caller, request_uuid(request))


@router.patch(
    "/settings",
    response_model=AdminSettingsView,
    operation_id="admin_settings_update",
    responses=_ERRORS,
)
def update_settings(
    request: Request,
    body: SettingsPatch,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    caller = require_user(request, write=True)
    engine = current_engine(request)
    request_id = request_uuid(request)
    # 默认拒绝：先校验权限并写 DENIED 审计，再解析版本前置条件。
    settings_domain.require_manage(engine, caller, request_id, "settings.update")
    expected_version = parse_if_match(if_match)
    return settings_domain.update_settings(
        engine,
        caller,
        expected_version=expected_version,
        patch=body.model_dump(exclude_none=True),
        request_id=request_id,
    )


@router.get(
    "/settings/impact",
    response_model=SettingsImpact,
    operation_id="admin_settings_impact",
    responses=_ERRORS,
)
def get_settings_impact(
    request: Request,
    low_health_threshold: float | None = Query(default=None, ge=0, le=1),
    retention_days: int | None = Query(
        default=None,
        ge=settings_domain.RETENTION_DAYS_MIN,
        le=settings_domain.RETENTION_DAYS_MAX,
    ),
) -> Any:
    caller = require_user(request, write=False)
    return settings_domain.settings_impact(
        current_engine(request),
        caller,
        low_health_threshold=low_health_threshold,
        retention_days=retention_days,
        request_id=request_uuid(request),
    )
