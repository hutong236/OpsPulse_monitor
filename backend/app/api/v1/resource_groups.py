"""资源分组路由（S7-02 / 设计 02:84-85）。resource.read/manage 成对复用。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1.resource_group_schemas import (
    ResourceGroup,
    ResourceGroupCreate,
    ResourceGroupPage,
    ResourceGroupPatch,
)
from app.api.v1.schemas import ErrorBody
from app.domains.resource.groups import (
    create_group,
    delete_group,
    get_group,
    list_groups,
    patch_group,
)

router = APIRouter(prefix="/resource-groups", tags=["resource-groups"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


@router.get(
    "",
    response_model=ResourceGroupPage,
    operation_id="resource_group_list",
    responses=_ERRORS,
)
def list_resource_groups(
    request: Request,
    scope_id: UUID,
    search: str | None = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_groups(
        current_engine(request),
        caller,
        scope_id=scope_id,
        search=search,
        page=page,
        page_size=page_size,
        business_tz=current_settings(request).business_tz,
        request_id=request_uuid(request),
    )


@router.post(
    "",
    response_model=ResourceGroup,
    status_code=201,
    operation_id="resource_group_create",
    responses=_ERRORS,
)
def create_resource_group(request: Request, body: ResourceGroupCreate) -> Any:
    caller = require_user(request, write=True)
    return create_group(
        current_engine(request),
        caller,
        scope_id=body.scope_id,
        name=body.name,
        resource_ids=body.resource_ids,
        request_id=request_uuid(request),
    )


@router.get(
    "/{group_id}",
    response_model=ResourceGroup,
    operation_id="resource_group_get",
    responses=_ERRORS,
)
def get_resource_group(request: Request, group_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_group(
        current_engine(request),
        caller,
        group_id,
        request_id=request_uuid(request),
    )


@router.patch(
    "/{group_id}",
    response_model=ResourceGroup,
    operation_id="resource_group_patch",
    responses=_ERRORS,
)
def patch_resource_group(request: Request, group_id: UUID, body: ResourceGroupPatch) -> Any:
    caller = require_user(request, write=True)
    return patch_group(
        current_engine(request),
        caller,
        group_id=group_id,
        name=body.name,
        resource_ids=body.resource_ids,
        request_id=request_uuid(request),
    )


@router.delete(
    "/{group_id}",
    status_code=204,
    operation_id="resource_group_delete",
    responses=_ERRORS,
)
def delete_resource_group(request: Request, group_id: UUID) -> Response:
    caller = require_user(request, write=True)
    delete_group(
        current_engine(request),
        caller,
        group_id,
        request_id=request_uuid(request),
    )
    return Response(status_code=204)
