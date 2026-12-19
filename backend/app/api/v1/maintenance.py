"""AM 维护窗口路由（S7-01 / 设计 02:144-148）。全部 maintenance.manage 成对校验。

preview 200；create/retry/end 均为 202（逐目标 AM 外呼后落库），create 幂等键
防重复提交，retry/end 走 If-Match 版本前置条件（缺失 428）。
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.maintenance_schemas import (
    MaintenanceAccepted,
    MaintenanceEnd,
    MaintenancePreview,
    MaintenancePreviewRequest,
    MaintenanceRetry,
    MaintenanceWindow,
    MaintenanceWindowCreate,
    MaintenanceWindowPage,
)
from app.api.v1.schemas import ErrorBody
from app.domains.integration.probe import RealTlsProbe
from app.domains.maintenance import (
    create_window,
    end_window,
    get_window,
    list_windows,
    preview,
    retry_window,
)

router = APIRouter(tags=["maintenance"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    428: {"model": ErrorBody},
}


def _probe(request: Request) -> Any:
    probe = getattr(request.app.state, "probe", None)
    return probe if probe is not None else RealTlsProbe()


@router.get(
    "/maintenance-windows",
    response_model=MaintenanceWindowPage,
    operation_id="maintenance_window_list",
    responses=_ERRORS,
)
def list_maintenance_windows(
    request: Request,
    scope_id: UUID,
    state: str | None = Query(default=None, max_length=16),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_windows(
        current_engine(request),
        caller,
        scope_id=scope_id,
        state=state,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
        business_tz=current_settings(request).business_tz,
    )


@router.post(
    "/maintenance-windows/preview",
    response_model=MaintenancePreview,
    operation_id="maintenance_window_preview",
    responses=_ERRORS,
)
def preview_maintenance_window(request: Request, body: MaintenancePreviewRequest) -> Any:
    caller = require_user(request, write=False)
    return preview(
        current_engine(request),
        caller,
        scope_id=body.scope_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        resource_ids=body.resource_ids,
        request_id=request_uuid(request),
    )


@router.post(
    "/maintenance-windows",
    response_model=MaintenanceAccepted,
    status_code=202,
    operation_id="maintenance_window_create",
    responses=_ERRORS,
)
def create_maintenance_window(
    request: Request,
    body: MaintenanceWindowCreate,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    caller = require_user(request, write=True)
    window = create_window(
        current_engine(request),
        caller,
        current_settings(request),
        _probe(request),
        scope_id=body.scope_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        matcher=[entry.model_dump() for entry in body.matcher],
        am_ids=body.am_ids,
        preview_hash=body.preview_hash,
        idempotency_key=key,
        request_id=request_uuid(request),
    )
    return MaintenanceAccepted(id=window["id"], state=window["state"], version=window["version"])


@router.get(
    "/maintenance-windows/{window_id}",
    response_model=MaintenanceWindow,
    operation_id="maintenance_window_get",
    responses=_ERRORS,
)
def get_maintenance_window(request: Request, window_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_window(
        current_engine(request),
        caller,
        window_id,
        request_id=request_uuid(request),
    )


@router.post(
    "/maintenance-windows/{window_id}/retry",
    response_model=MaintenanceAccepted,
    status_code=202,
    operation_id="maintenance_window_retry",
    responses=_ERRORS,
)
def retry_maintenance_window(
    request: Request,
    window_id: UUID,
    body: MaintenanceRetry,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    caller = require_user(request, write=True)
    window = retry_window(
        current_engine(request),
        caller,
        current_settings(request),
        _probe(request),
        window_id=window_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        am_ids=body.am_ids,
        reason=body.reason,
        idempotency_key=key,
        request_id=request_uuid(request),
    )
    return MaintenanceAccepted(id=window["id"], state=window["state"], version=window["version"])


@router.post(
    "/maintenance-windows/{window_id}/end",
    response_model=MaintenanceAccepted,
    status_code=202,
    operation_id="maintenance_window_end",
    responses=_ERRORS,
)
def end_maintenance_window(
    request: Request,
    window_id: UUID,
    body: MaintenanceEnd,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    caller = require_user(request, write=True)
    window = end_window(
        current_engine(request),
        caller,
        current_settings(request),
        _probe(request),
        window_id=window_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        reason=body.reason,
        idempotency_key=key,
        request_id=request_uuid(request),
    )
    return MaintenanceAccepted(id=window["id"], state=window["state"], version=window["version"])
