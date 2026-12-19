"""资源 CRUD、模板查询与健康刷新。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.resource_schemas import (
    MetricSeriesModel,
    RefreshRequest,
    RefreshResultModel,
    ResourceModel,
    ResourcePage,
    ResourcePatch,
    ResourceWrite,
)
from app.api.v1.schemas import ErrorBody
from app.domains.integration.probe import RealTlsProbe
from app.domains.resource.service import (
    create_resource,
    delete_resource,
    get_resource_detail,
    list_resource_page,
    patch_resource,
    read_metrics,
    refresh_resource,
    refresh_resources,
)

router = APIRouter(prefix="/resources", tags=["resources"])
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
    if probe is None:
        return RealTlsProbe()
    return probe


@router.get("", response_model=ResourcePage, operation_id="resource_list", responses=_ERRORS)
def list_resources(
    request: Request,
    scope_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=128),
    status: str | None = Query(default=None, max_length=16),
    environment: str | None = Query(default=None, max_length=32),
    group_id: UUID | None = None,
    sort: str = Query(default="status", max_length=16),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_resource_page(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        search=search,
        status=status,
        environment=environment,
        sort=sort,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
        group_id=group_id,
    )


@router.post(
    "",
    response_model=ResourceModel,
    status_code=201,
    operation_id="resource_create",
    responses=_ERRORS,
)
def create_one(request: Request, body: ResourceWrite) -> Any:
    caller = require_user(request, write=True)
    return create_resource(
        current_engine(request),
        caller,
        scope_id=body.scope_id,
        name=body.name,
        resource_type=body.type,
        ip=body.ip,
        owner_id=body.owner_id,
        environment=body.environment,
        enabled=body.enabled,
        target_id=body.target_id,
        request_id=request_uuid(request),
    )


@router.post(
    "/refresh",
    response_model=RefreshResultModel,
    operation_id="resource_refresh_batch",
    responses=_ERRORS,
)
def refresh_batch(request: Request, body: RefreshRequest) -> Any:
    caller = require_user(request, write=True)
    return refresh_resources(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        scope_id=body.scope_id,
        resource_ids=body.resource_ids,
        request_id=request_uuid(request),
    )


@router.get(
    "/{resource_id}",
    response_model=ResourceModel,
    operation_id="resource_get",
    responses=_ERRORS,
)
def get_one(request: Request, resource_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_resource_detail(
        current_engine(request),
        caller,
        resource_id,
        request_uuid(request),
    )


@router.patch(
    "/{resource_id}",
    response_model=ResourceModel,
    operation_id="resource_patch",
    responses=_ERRORS,
)
def patch_one(request: Request, resource_id: UUID, body: ResourcePatch) -> Any:
    caller = require_user(request, write=True)
    fields = body.model_fields_set
    return patch_resource(
        current_engine(request),
        caller,
        resource_id=resource_id,
        version=parse_if_match(request.headers.get("if-match")),
        name=body.name,
        resource_type=body.type,
        ip=body.ip,
        ip_set="ip" in fields,
        owner_id=body.owner_id,
        owner_set="owner_id" in fields,
        environment=body.environment,
        enabled=body.enabled,
        target_id=body.target_id,
        target_set="target_id" in fields,
        request_id=request_uuid(request),
    )


@router.delete(
    "/{resource_id}",
    status_code=204,
    operation_id="resource_delete",
    responses=_ERRORS,
)
def delete_one(request: Request, resource_id: UUID) -> Response:
    caller = require_user(request, write=True)
    delete_resource(
        current_engine(request),
        caller,
        resource_id=resource_id,
        version=parse_if_match(request.headers.get("if-match")),
        request_id=request_uuid(request),
    )
    return Response(status_code=204)


@router.get(
    "/{resource_id}/metrics",
    response_model=MetricSeriesModel,
    operation_id="resource_metrics",
    responses=_ERRORS,
)
def metrics(
    request: Request,
    resource_id: UUID,
    metric: str = Query(min_length=1, max_length=64),
    mode: str = Query(default="instant", max_length=16),
    start: datetime | None = None,
    end: datetime | None = None,
    step: int | None = Query(default=None, ge=1, le=3600),
) -> Any:
    caller = require_user(request, write=False)
    return read_metrics(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        resource_id=resource_id,
        metric=metric,
        mode=mode,
        start=start,
        end=end,
        step=step,
        request_id=request_uuid(request),
    )


@router.post(
    "/{resource_id}/refresh",
    response_model=ResourceModel,
    operation_id="resource_refresh",
    responses=_ERRORS,
)
def refresh_one(request: Request, resource_id: UUID) -> Any:
    caller = require_user(request, write=True)
    return refresh_resource(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        resource_id=resource_id,
        request_id=request_uuid(request),
    )
