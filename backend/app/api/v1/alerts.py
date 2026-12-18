"""告警事件列表、详情、注解、成员与时间线。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1.alert_schemas import (
    AlertAnnotationModel,
    AlertEventDetail,
    AlertEventPage,
    AlertMemberPage,
    AlertTimelinePage,
    QuarantineRawPage,
)
from app.api.v1.schemas import ErrorBody
from app.domains.alert.read import (
    get_event,
    list_annotations,
    list_events,
    list_members,
    list_quarantine,
    list_timeline,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


@router.get("", response_model=AlertEventPage, operation_id="alert_event_list", responses=_ERRORS)
def list_alert_events(
    request: Request,
    scope_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=128),
    severity: str | None = Query(default=None, max_length=8),
    lifecycle: str | None = Query(default=None, max_length=16),
    source: str | None = Query(default=None, max_length=320),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_events(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        search=search,
        severity=severity,
        lifecycle=lifecycle,
        source_key=source,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.get(
    "/quarantine",
    response_model=QuarantineRawPage,
    operation_id="alert_quarantine_list",
    responses=_ERRORS,
)
def list_quarantined_raws(request: Request) -> Any:
    caller = require_user(request, write=False)
    return list_quarantine(current_engine(request), caller, request_uuid(request))


@router.get(
    "/{event_id}",
    response_model=AlertEventDetail,
    operation_id="alert_event_get",
    responses=_ERRORS,
)
def get_alert_event(request: Request, event_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_event(current_engine(request), caller, event_id, request_uuid(request))


@router.get(
    "/{event_id}/annotations",
    response_model=AlertAnnotationModel,
    operation_id="alert_event_annotations",
    responses=_ERRORS,
)
def get_annotations(request: Request, event_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return list_annotations(current_engine(request), caller, event_id, request_uuid(request))


@router.get(
    "/{event_id}/members",
    response_model=AlertMemberPage,
    operation_id="alert_event_members",
    responses=_ERRORS,
)
def get_members(
    request: Request,
    event_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_members(
        current_engine(request),
        current_settings(request),
        caller,
        event_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.get(
    "/{event_id}/timeline",
    response_model=AlertTimelinePage,
    operation_id="alert_event_timeline",
    responses=_ERRORS,
)
def get_timeline(
    request: Request,
    event_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_timeline(
        current_engine(request),
        current_settings(request),
        caller,
        event_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )
