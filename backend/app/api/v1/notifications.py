from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1 import notification_schemas as schemas
from app.api.v1.schemas import ErrorBody
from app.domains.notification import config, escalation, policy, service, windows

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
    scope_id: UUID | None = None,
    event_id: UUID | None = None,
    status: str | None = Query(None, max_length=40, pattern="^[A-Z_]+$"),
    stage: str | None = Query(None, max_length=40, pattern="^[A-Z0-9_]+$"),
    page: int = Query(1, ge=1, le=2147483647),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    return service.jobs(
        current_engine(request),
        require_user(request, write=False),
        page,
        page_size,
        scope_id,
        event_id,
        status,
        stage,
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
        app_env=current_settings(request).app_env,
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
        app_env=current_settings(request).app_env,
        retry=False,
    )


@router.post(
    # 设计 02:134 的 POST 同路径已被 #21 epoch 草稿占用（API 兼容），scoped
    # 创建走子路径（计划复核记录声明偏离）。
    "/notification-policies/scoped",
    response_model=schemas.NotificationPolicyCreated,
    status_code=201,
    operation_id="notification_policy_draft_scoped",
)
def draft_scoped_policy(request: Request, body: schemas.NotificationPolicyDraft) -> Any:
    return policy.create_or_draft(
        current_engine(request),
        require_user(request, write=True),
        scope_id=body.scope_id,
        stage_routes=body.stage_routes.model_dump(exclude_none=True),
        recovery_enabled=body.recovery_enabled,
        request_id=request_uuid(request),
    )


@router.get(
    "/notification-policies",
    response_model=list[schemas.NotificationPolicyState],
    operation_id="notification_policy_list_scoped",
)
def list_scoped_policies(request: Request, scope_id: UUID | None = None) -> Any:
    return policy.list_policies(
        current_engine(request),
        require_user(request, write=False),
        scope_id=scope_id,
        request_id=request_uuid(request),
    )


@router.get(
    "/notification-policies/{policy_id}",
    response_model=schemas.NotificationPolicyState,
    operation_id="notification_policy_get_scoped",
)
def get_scoped_policy(request: Request, policy_id: UUID) -> Any:
    return policy.get_policy(
        current_engine(request),
        require_user(request, write=False),
        policy_id,
        request_uuid(request),
    )


@router.post(
    "/notification-policies/{policy_id}/validate",
    response_model=schemas.NotificationPolicyValidate,
    operation_id="notification_policy_validate",
)
def validate_scoped_policy(request: Request, policy_id: UUID) -> Any:
    return policy.validate_policy(
        current_engine(request),
        require_user(request, write=True),
        policy_id,
        request_uuid(request),
    )


@router.post(
    "/notification-policies/{policy_id}/enable",
    response_model=schemas.NotificationPolicyState,
    operation_id="notification_policy_enable",
)
def enable_scoped_policy(request: Request, policy_id: UUID) -> Any:
    return policy.enable_policy(
        current_engine(request),
        require_user(request, write=True),
        policy_id,
        request_uuid(request),
    )


@router.post(
    "/notification-policies/{policy_id}/disable",
    response_model=schemas.NotificationPolicyState,
    operation_id="notification_policy_disable",
)
def disable_scoped_policy(request: Request, policy_id: UUID) -> Any:
    return policy.disable_policy(
        current_engine(request),
        require_user(request, write=True),
        policy_id,
        request_uuid(request),
    )


@router.post(
    "/notification-policies/preflight",
    response_model=schemas.CheckResult,
    operation_id="notification_preflight",
)
def preflight(request: Request, body: schemas.Preflight) -> Any:
    return config.check(current_engine(request), require_user(request, write=True), body.scope_id)


@router.get(
    "/channels", response_model=list[schemas.ChannelInfo], operation_id="notification_channels"
)
def channels(request: Request) -> Any:
    return config.channels(current_engine(request), require_user(request, write=False))


@router.put(
    "/channels",
    response_model=schemas.ChannelInfo,
    operation_id="configure_channel",
    responses={428: {"model": ErrorBody}},
)
def put_channel(
    request: Request,
    body: schemas.ChannelInput,
    epoch: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    return config.configure_channel(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        parse_if_match(epoch),
        body.model_dump(),
    )


@router.post(
    "/channels/{kind}/test",
    response_model=schemas.ChannelTestAccepted,
    status_code=202,
    operation_id="channel_test_send",
)
def test_channel(
    request: Request,
    kind: str,
    body: schemas.ChannelTestInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    return config.test_channel(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        kind=kind,
        expected_epoch=body.expected_epoch,
        test_contact_id=body.test_contact_id,
        key=key,
        ttl=current_settings(request).idempotency_ttl_seconds,
    )


@router.get("/contacts", response_model=schemas.ContactsPage, operation_id="notification_contacts")
def contacts(
    request: Request,
    scope_id: UUID,
    page: int = Query(1, ge=1, le=2147483647),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    return config.contacts(
        current_engine(request), require_user(request, write=False), scope_id, page, page_size
    )


@router.put(
    "/contacts",
    response_model=schemas.ContactInfo,
    operation_id="configure_contact",
    responses={428: {"model": ErrorBody}},
)
def put_contact(
    request: Request,
    body: schemas.ContactInput,
    epoch: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    return config.configure_contact(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        parse_if_match(epoch),
        body.model_dump(),
    )


@router.post(
    "/notification-policies",
    response_model=schemas.PolicyDraft,
    status_code=201,
    operation_id="notification_policy_draft",
    responses={428: {"model": ErrorBody}},
)
def draft(
    request: Request,
    body: schemas.Preflight,
    epoch: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    return config.draft(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        body.scope_id,
        parse_if_match(epoch),
    )


@router.get("/notification-windows", response_model=schemas.WindowsPage, operation_id="window_list")
def list_windows(
    request: Request,
    scope_id: UUID,
    active: bool | None = None,
    page: int = Query(1, ge=1, le=2147483647),
    page_size: int = Query(20, ge=1, le=100),
) -> Any:
    return windows.listing(
        current_engine(request),
        require_user(request, write=False),
        scope_id,
        active,
        page,
        page_size,
    )


@router.get(
    "/notification-windows/{window_id}",
    response_model=schemas.WindowInfo,
    operation_id="window_get",
)
def get_window(request: Request, window_id: UUID) -> Any:
    return windows.get(current_engine(request), require_user(request, write=False), window_id)


@router.post(
    "/notification-windows",
    response_model=schemas.WindowInfo,
    operation_id="window_create",
    status_code=201,
)
def create_window(
    request: Request,
    body: schemas.WindowInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
) -> Any:
    return windows.create(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        body.model_dump(),
        key,
        current_settings(request).idempotency_ttl_seconds,
    )


@router.patch(
    "/notification-windows/{window_id}",
    response_model=schemas.WindowInfo,
    operation_id="window_patch",
    responses={428: {"model": ErrorBody}},
)
def patch_window(
    request: Request,
    window_id: UUID,
    body: schemas.WindowPatch,
    version: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    return windows.patch(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        window_id,
        parse_if_match(version),
        {k: v for k, v in body.model_dump().items() if k in body.model_fields_set},
    )


@router.delete(
    "/notification-windows/{window_id}",
    status_code=204,
    operation_id="window_disable",
    responses={428: {"model": ErrorBody}},
)
def disable_window(
    request: Request, window_id: UUID, version: str | None = Header(default=None, alias="If-Match")
) -> None:
    windows.patch(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        window_id,
        parse_if_match(version),
        {"enabled": False},
    )


@router.post(
    "/alerts/{event_id}/notification-preview",
    response_model=schemas.StagePreview,
    operation_id="preview_escalation",
)
def preview_stages(request: Request, event_id: UUID, scope_id: UUID | None = None) -> Any:
    return escalation.preview(
        current_engine(request),
        require_user(request, write=True),
        request_uuid(request),
        event_id,
        current_settings(request).app_env,
        scope_id,
    )
