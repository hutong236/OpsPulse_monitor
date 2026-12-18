from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1 import notification_schemas as schemas
from app.api.v1.schemas import ErrorBody
from app.domains.notification import config, service

router = APIRouter(
    tags=["notifications"],
    responses={status: {"model": ErrorBody} for status in (401, 403, 404, 409, 422)},
)


@router.get("/inbox", response_model=schemas.InboxPage, operation_id="inbox_list")
def inbox(
    request: Request,
    unread: bool | None = None,
    page: int = Query(1, ge=1, le=2147483647),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    return service.inbox(
        current_engine(request), require_user(request, write=False), unread, page, page_size
    )


@router.patch(
    "/inbox/{message_id}/read", response_model=schemas.ReadReceipt, operation_id="inbox_mark"
)
def mark(request: Request, message_id: UUID, body: schemas.MarkRead) -> Any:
    return service.mark_read(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        message_id,
    )


@router.get(
    "/notification-jobs", response_model=schemas.NotificationPage, operation_id="notification_jobs"
)
def jobs(
    request: Request,
    page: int = Query(1, ge=1, le=2147483647),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    return service.jobs(
        current_engine(request), require_user(request, write=False), page, page_size
    )


@router.post(
    "/notification-jobs/{job_id}/retry",
    response_model=schemas.NotificationJob,
    operation_id="notification_retry",
    status_code=202,
)
def retry(
    request: Request,
    job_id: UUID,
    body: schemas.Retry,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    return service.change_job(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        job_id,
        key,
        current_settings(request).idempotency_ttl_seconds,
        body.model_dump(),
        retry=True,
    )


@router.post(
    "/notification-jobs/{job_id}/reconcile",
    response_model=schemas.NotificationJob,
    operation_id="notification_reconcile",
)
def reconcile(
    request: Request,
    job_id: UUID,
    body: schemas.Reconcile,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    return service.change_job(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        job_id,
        key,
        current_settings(request).idempotency_ttl_seconds,
        body.model_dump(),
        retry=False,
    )


@router.post(
    "/notification-policies/preflight",
    response_model=schemas.CheckResult,
    operation_id="notification_preflight",
)
def preflight(request: Request, body: schemas.Preflight) -> Any:
    return config.check(current_engine(request), require_user(request, write=True), body.scope_id)
