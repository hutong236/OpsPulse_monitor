"""Alertmanager 纳管、token 轮换与 Webhook v4 inbox。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.alertmanager_schemas import (
    AlertmanagerCreated,
    AlertmanagerModel,
    AlertmanagerPage,
    AlertmanagerPatch,
    AlertmanagerWrite,
    ConfigTemplateModel,
    PrometheusBindingWrite,
    RawReplayResult,
    RotateTokenRequest,
    RotateTokenResult,
    TestReceiptAccepted,
    TestReceiptPage,
    TestReceiptWrite,
    WebhookAccepted,
)
from app.api.v1.schemas import ErrorBody
from app.core.failures import AppError
from app.domains.integration.alertmanager_service import (
    bind_prometheus,
    config_template,
    create_alertmanager,
    create_test_receipt,
    get_alertmanager,
    ingest_webhook,
    list_alertmanagers,
    list_test_receipts,
    patch_alertmanager,
    reject_oversized_webhook,
    replay_raw,
    rotate_webhook_token,
)
from app.domains.integration.probe import RealTlsProbe

router = APIRouter(prefix="/integrations/alertmanager", tags=["alertmanager"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    428: {"model": ErrorBody},
}


def _probe(request: Request) -> Any:
    probe = getattr(request.app.state, "probe", None)
    if probe is None:
        return RealTlsProbe()
    return probe


@router.post(
    "/raw/{raw_id}/replay",
    response_model=RawReplayResult,
    operation_id="alertmanager_replay_raw",
    responses=_ERRORS,
)
def replay_raw_alert(request: Request, raw_id: UUID) -> Any:
    caller = require_user(request, write=True)
    return replay_raw(
        current_engine(request),
        caller,
        raw_id=raw_id,
        request_id=request_uuid(request),
    )


@router.get(
    "",
    response_model=AlertmanagerPage,
    operation_id="alertmanager_list",
    responses=_ERRORS,
)
def list_alertmanager(
    request: Request,
    scope_id: UUID | None = None,
    status: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_alertmanagers(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        status=status,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "",
    response_model=AlertmanagerCreated,
    status_code=201,
    operation_id="alertmanager_create",
    responses=_ERRORS,
)
def create_alertmanager_route(request: Request, body: AlertmanagerWrite) -> Any:
    caller = require_user(request, write=True)
    return create_alertmanager(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        scope_id=body.scope_id,
        name=body.name,
        api_endpoint=body.api_endpoint,
        credential_ref=body.credential_ref,
        request_id=request_uuid(request),
    )


@router.get(
    "/{am_id}",
    response_model=AlertmanagerModel,
    operation_id="alertmanager_get",
    responses=_ERRORS,
)
def get_alertmanager_route(request: Request, am_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_alertmanager(
        current_engine(request),
        caller,
        am_id,
        request_uuid(request),
    )


@router.patch(
    "/{am_id}",
    response_model=AlertmanagerModel,
    operation_id="alertmanager_patch",
    responses=_ERRORS,
)
def patch_alertmanager_route(request: Request, am_id: UUID, body: AlertmanagerPatch) -> Any:
    caller = require_user(request, write=True)
    return patch_alertmanager(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        am_id=am_id,
        version=parse_if_match(request.headers.get("if-match")),
        name=body.name,
        api_endpoint=body.api_endpoint,
        credential_ref=body.credential_ref,
        credential_set="credential_ref" in body.model_fields_set,
        status=body.status,
        request_id=request_uuid(request),
    )


@router.post(
    "/{am_id}/rotate-token",
    response_model=RotateTokenResult,
    operation_id="alertmanager_rotate_token",
    responses=_ERRORS,
)
def rotate_token_route(request: Request, am_id: UUID, body: RotateTokenRequest) -> Any:
    caller = require_user(request, write=True)
    return rotate_webhook_token(
        current_engine(request),
        caller,
        am_id=am_id,
        version=parse_if_match(request.headers.get("if-match")),
        overlap_seconds=body.overlap_seconds,
        reason=body.reason,
        request_id=request_uuid(request),
    )


@router.get(
    "/{am_id}/config-template",
    response_model=ConfigTemplateModel,
    operation_id="alertmanager_config_template",
    responses=_ERRORS,
)
def config_template_route(request: Request, am_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return config_template(
        current_engine(request),
        current_settings(request),
        caller,
        am_id,
    )


@router.put(
    "/{am_id}/prometheus",
    response_model=AlertmanagerModel,
    operation_id="alertmanager_bind_prometheus",
    responses=_ERRORS,
)
def bind_prometheus_route(request: Request, am_id: UUID, body: PrometheusBindingWrite) -> Any:
    caller = require_user(request, write=True)
    return bind_prometheus(
        current_engine(request),
        caller,
        am_id=am_id,
        version=parse_if_match(request.headers.get("if-match")),
        prom_ids=body.prom_ids,
        request_id=request_uuid(request),
    )


@router.post(
    "/{am_id}/test",
    response_model=TestReceiptAccepted,
    status_code=202,
    operation_id="alertmanager_create_test_receipt",
    responses=_ERRORS,
)
def create_test_route(request: Request, am_id: UUID, body: TestReceiptWrite) -> Any:
    caller = require_user(request, write=True)
    return create_test_receipt(
        current_engine(request),
        caller,
        am_id=am_id,
        expected_epoch=body.expected_epoch,
        prom_id=body.prom_id,
        request_id=request_uuid(request),
    )


@router.get(
    "/{am_id}/test-receipts",
    response_model=TestReceiptPage,
    operation_id="alertmanager_list_test_receipts",
    responses=_ERRORS,
)
def list_test_route(request: Request, am_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return list_test_receipts(current_engine(request), caller, am_id)


@router.post(
    "/{am_id}/webhook",
    response_model=WebhookAccepted,
    status_code=202,
    operation_id="alertmanager_webhook",
    responses={
        **_ERRORS,
        413: {"model": ErrorBody},
        503: {"model": ErrorBody},
    },
)
async def webhook_route(request: Request, am_id: UUID) -> Any:
    engine = current_engine(request)
    settings = current_settings(request)
    authorization = request.headers.get("authorization")
    request_id = request_uuid(request)
    try:
        body = await read_capped_body(request, settings.max_webhook_bytes)
    except AppError as exc:
        if exc.status_code == 413:
            await run_in_threadpool(
                lambda: reject_oversized_webhook(
                    engine,
                    am_id=am_id,
                    request_id=request_id,
                )
            )
        raise
    return await run_in_threadpool(
        lambda: ingest_webhook(
            engine,
            settings,
            am_id=am_id,
            authorization=authorization,
            body=body,
            request_id=request_id,
        )
    )


async def read_capped_body(request: Request, limit: int) -> bytes:
    """停在 limit+1。Content-Length 超限时不读正文。"""
    declared = request.headers.get("content-length")
    if declared is not None and declared.strip().isdigit() and int(declared) > limit:
        raise AppError(413, "PAYLOAD_TOO_LARGE")
    buf = bytearray()
    cap = limit + 1
    async for chunk in request.stream():
        if not chunk:
            continue
        room = cap - len(buf)
        if room <= 0:
            raise AppError(413, "PAYLOAD_TOO_LARGE")
        buf.extend(chunk[:room])
        if len(chunk) > room or len(buf) > limit:
            raise AppError(413, "PAYLOAD_TOO_LARGE")
    return bytes(buf)
