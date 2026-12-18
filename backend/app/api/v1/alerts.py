"""告警事件列表、详情、处置、注解、成员、备注、排查建议与时间线。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.alert_schemas import (
    AlertAnnotationModel,
    AlertAssignRequest,
    AlertClaimRequest,
    AlertCloseRequest,
    AlertEventDetail,
    AlertEventPage,
    AlertHandoverRequest,
    AlertMemberPage,
    AlertNoteCreated,
    AlertNoteCreateRequest,
    AlertNotePage,
    AlertNotificationIntentPage,
    AlertSuggestionResponse,
    AlertTimelinePage,
    ManualInput,
    ManualTarget,
    QuarantineRawPage,
)
from app.api.v1.schemas import ErrorBody
from app.domains.alert.disposal import (
    add_note,
    assign_event,
    claim_event,
    close_event,
    handover_event,
)
from app.domains.alert.manual import recover, register
from app.domains.alert.read import (
    get_event,
    get_suggestions,
    list_annotations,
    list_events,
    list_members,
    list_notes,
    list_notification_intents,
    list_quarantine,
    list_timeline,
)
from app.domains.topology.selection import targets

router = APIRouter(prefix="/alerts", tags=["alerts"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    422: {"model": ErrorBody},
}
_WRITE_ERRORS = {
    **_ERRORS,
    409: {"model": ErrorBody},
    428: {"model": ErrorBody},
}


@router.get("", response_model=AlertEventPage, operation_id="alert_event_list", responses=_ERRORS)
def list_alert_events(
    request: Request,
    scope_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=128),
    severity: str | None = Query(default=None, max_length=8),
    created_severity: str | None = Query(default=None, max_length=8),
    lifecycle: str | None = Query(default=None, max_length=32),
    source: str | None = Query(default=None, max_length=320),
    owner_id: UUID | None = None,
    assignee_id: UUID | None = None,
    resource_id: UUID | None = None,
    residual: bool | None = None,
    muted: bool | None = None,
    node_id: UUID | None = None,
    source_still_firing: bool | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    closed_from: datetime | None = None,
    closed_to: datetime | None = None,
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
        created_severity=created_severity,
        lifecycle=lifecycle,
        source_key=source,
        owner_id=owner_id,
        assignee_id=assignee_id,
        resource_id=resource_id,
        residual=residual,
        muted=muted,
        node_id=node_id,
        source_still_firing=source_still_firing,
        created_from=created_from,
        created_to=created_to,
        closed_from=closed_from,
        closed_to=closed_to,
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
    "/manual/targets",
    response_model=list[ManualTarget],
    operation_id="manual_targets",
    responses=_ERRORS,
)
def manual_targets(
    request: Request,
    search: str = Query(default="", max_length=128, pattern=r"^[^\x00]*$"),
    page: int = Query(default=1, ge=1, le=2147483647),
) -> Any:
    caller = require_user(request, write=False)
    with current_engine(request).connect() as conn:
        return targets(conn, caller, search, page)


@router.post(
    "/manual",
    response_model=AlertEventDetail,
    status_code=201,
    operation_id="manual_alert_create",
    responses=_WRITE_ERRORS,
)
def post_manual(
    request: Request,
    body: ManualInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    caller = require_user(request, write=True)
    return register(
        current_engine(request),
        caller,
        request_uuid(request),
        key=key,
        ttl=current_settings(request).idempotency_ttl_seconds,
        **body.model_dump(),
    )


@router.post(
    "/{event_id}/recover",
    response_model=AlertEventDetail,
    operation_id="manual_alert_recover",
    responses=_WRITE_ERRORS,
)
def post_recover(
    request: Request, event_id: UUID, if_match: str | None = Header(default=None, alias="If-Match")
) -> Any:
    caller = require_user(request, write=True)
    return recover(
        current_engine(request),
        caller,
        event_id,
        request_uuid(request),
        parse_if_match(if_match),
    )


@router.get(
    "/{event_id}",
    response_model=AlertEventDetail,
    operation_id="alert_event_get",
    responses=_ERRORS,
)
def get_alert_event(request: Request, event_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_event(current_engine(request), caller, event_id, request_uuid(request))


@router.post(
    "/{event_id}/claim",
    response_model=AlertEventDetail,
    operation_id="alert_event_claim",
    responses=_WRITE_ERRORS,
)
def post_claim_alert(
    request: Request,
    event_id: UUID,
    body: AlertClaimRequest | None = None,
) -> Any:
    del body
    caller = require_user(request, write=True)
    return claim_event(
        current_engine(request),
        caller,
        event_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        request_id=request_uuid(request),
    )


@router.post(
    "/{event_id}/assign",
    response_model=AlertEventDetail,
    operation_id="alert_event_assign",
    responses=_WRITE_ERRORS,
)
def post_assign_alert(
    request: Request,
    event_id: UUID,
    body: AlertAssignRequest,
) -> Any:
    caller = require_user(request, write=True)
    return assign_event(
        current_engine(request),
        caller,
        event_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        assignee_id=body.assignee_id,
        reason=body.reason,
        request_id=request_uuid(request),
    )


@router.post(
    "/{event_id}/handover",
    response_model=AlertEventDetail,
    operation_id="alert_event_handover",
    responses=_WRITE_ERRORS,
)
def post_handover_alert(
    request: Request,
    event_id: UUID,
    body: AlertHandoverRequest,
) -> Any:
    caller = require_user(request, write=True)
    return handover_event(
        current_engine(request),
        caller,
        event_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        owner_id=body.owner_id,
        reason=body.reason,
        request_id=request_uuid(request),
    )


@router.get(
    "/{event_id}/notes",
    response_model=AlertNotePage,
    operation_id="alert_event_notes_list",
    responses=_ERRORS,
)
def get_alert_notes(
    request: Request,
    event_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_notes(
        current_engine(request),
        current_settings(request),
        caller,
        event_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/{event_id}/notes",
    response_model=AlertNoteCreated,
    status_code=201,
    operation_id="alert_event_notes_create",
    responses=_WRITE_ERRORS,
)
def post_alert_note(
    request: Request,
    event_id: UUID,
    body: AlertNoteCreateRequest,
) -> Any:
    caller = require_user(request, write=True)
    return add_note(
        current_engine(request),
        caller,
        event_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        body=body.body,
        request_id=request_uuid(request),
    )


@router.post(
    "/{event_id}/close",
    response_model=AlertEventDetail,
    operation_id="alert_event_close",
    responses=_WRITE_ERRORS,
)
def post_close_alert(
    request: Request,
    event_id: UUID,
    body: AlertCloseRequest,
) -> Any:
    caller = require_user(request, write=True)
    return close_event(
        current_engine(request),
        caller,
        event_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        reason=body.reason,
        description=body.description,
        request_id=request_uuid(request),
    )


@router.get(
    "/{event_id}/suggestions",
    response_model=AlertSuggestionResponse,
    operation_id="alert_event_suggestions",
    responses=_ERRORS,
)
def get_alert_suggestions(request: Request, event_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_suggestions(current_engine(request), caller, event_id, request_uuid(request))


@router.get(
    "/{event_id}/notification-intents",
    response_model=AlertNotificationIntentPage,
    operation_id="alert_event_notification_intents",
    responses=_ERRORS,
)
def get_alert_notification_intents(
    request: Request,
    event_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_notification_intents(
        current_engine(request),
        current_settings(request),
        caller,
        event_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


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
