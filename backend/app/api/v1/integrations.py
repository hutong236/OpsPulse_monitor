"""Prometheus 集群、目标映射与最小配置发布。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.alertmanager_schemas import AlertmanagerBindingWrite, PromBindingResult
from app.api.v1.integration_schemas import (
    CheckRequest,
    CheckResultModel,
    IntegrationModel,
    IntegrationPage,
    IntegrationPatch,
    IntegrationWrite,
    MappingCreated,
    MappingWrite,
    PublishRequest,
    TargetModel,
    TargetPage,
    TargetWrite,
)
from app.api.v1.schemas import ErrorBody
from app.domains.integration.alertmanager_service import bind_alertmanagers_for_prom
from app.domains.integration.probe import RealTlsProbe
from app.domains.integration.service import (
    create_integration,
    create_mapping,
    create_target,
    get_integration,
    list_integrations,
    list_target_page,
    patch_integration,
    publish_integration,
    run_check,
)

router = APIRouter(prefix="/integrations/prometheus", tags=["integrations"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


def _probe(request: Request) -> Any:
    probe = getattr(request.app.state, "probe", None)
    if probe is None:
        return RealTlsProbe()
    return probe


@router.get(
    "",
    response_model=IntegrationPage,
    operation_id="integration_list_prometheus",
    responses=_ERRORS,
)
def list_prometheus(
    request: Request,
    scope_id: UUID | None = None,
    status: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_integrations(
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
    response_model=IntegrationModel,
    status_code=201,
    operation_id="integration_create_prometheus",
    responses=_ERRORS,
)
def create_prometheus(request: Request, body: IntegrationWrite) -> Any:
    caller = require_user(request, write=True)
    return create_integration(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        scope_id=body.scope_id,
        logical_source_id=body.logical_source_id,
        name=body.name,
        query_endpoint=body.query_endpoint,
        credential_ref=body.credential_ref,
        scrape_interval_seconds=body.scrape_interval_seconds,
        request_id=request_uuid(request),
    )


@router.get(
    "/{prom_id}",
    response_model=IntegrationModel,
    operation_id="integration_get_prometheus",
    responses=_ERRORS,
)
def get_prometheus(request: Request, prom_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_integration(
        current_engine(request),
        caller,
        prom_id,
        request_uuid(request),
    )


@router.patch(
    "/{prom_id}",
    response_model=IntegrationModel,
    operation_id="integration_patch_prometheus",
    responses=_ERRORS,
)
def patch_prometheus(request: Request, prom_id: UUID, body: IntegrationPatch) -> Any:
    caller = require_user(request, write=True)
    return patch_integration(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        prom_id=prom_id,
        version=parse_if_match(request.headers.get("if-match")),
        name=body.name,
        query_endpoint=body.query_endpoint,
        credential_ref=body.credential_ref,
        credential_set="credential_ref" in body.model_fields_set,
        scrape_interval_seconds=body.scrape_interval_seconds,
        request_id=request_uuid(request),
    )


@router.post(
    "/{prom_id}/check",
    response_model=CheckResultModel,
    operation_id="integration_check_prometheus",
    responses=_ERRORS,
)
def check_prometheus(request: Request, prom_id: UUID, body: CheckRequest) -> Any:
    caller = require_user(request, write=True)
    return run_check(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        prom_id=prom_id,
        expected_epoch=body.expected_epoch,
        step=body.step,
        request_id=request_uuid(request),
    )


@router.get(
    "/{prom_id}/targets",
    response_model=TargetPage,
    operation_id="integration_list_targets",
    responses=_ERRORS,
)
def list_prometheus_targets(
    request: Request,
    prom_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_target_page(
        current_engine(request),
        current_settings(request),
        caller,
        prom_id=prom_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/{prom_id}/targets",
    response_model=TargetModel,
    status_code=201,
    operation_id="integration_create_target",
    responses=_ERRORS,
)
def create_prometheus_target(request: Request, prom_id: UUID, body: TargetWrite) -> Any:
    caller = require_user(request, write=True)
    return create_target(
        current_engine(request),
        current_settings(request),
        caller,
        prom_id=prom_id,
        scope_id=body.scope_id,
        job=body.job,
        instance=body.instance,
        request_id=request_uuid(request),
    )


@router.post(
    "/{prom_id}/targets/{target_id}/mappings",
    response_model=MappingCreated,
    status_code=201,
    operation_id="integration_create_mapping",
    responses=_ERRORS,
)
def create_prometheus_mapping(
    request: Request,
    prom_id: UUID,
    target_id: UUID,
    body: MappingWrite,
) -> Any:
    caller = require_user(request, write=True)
    return create_mapping(
        current_engine(request),
        caller,
        prom_id=prom_id,
        target_id=target_id,
        map_label=body.map_label,
        request_id=request_uuid(request),
    )


@router.put(
    "/{prom_id}/alertmanagers",
    response_model=PromBindingResult,
    operation_id="integration_bind_alertmanagers",
    responses=_ERRORS,
)
def bind_alertmanagers(request: Request, prom_id: UUID, body: AlertmanagerBindingWrite) -> Any:
    caller = require_user(request, write=True)
    return bind_alertmanagers_for_prom(
        current_engine(request),
        caller,
        prom_id=prom_id,
        version=parse_if_match(request.headers.get("if-match")),
        am_ids=body.am_ids,
        request_id=request_uuid(request),
    )


@router.post(
    "/{prom_id}/publish",
    response_model=IntegrationModel,
    operation_id="integration_publish_prometheus",
    responses=_ERRORS,
)
def publish_prometheus(request: Request, prom_id: UUID, body: PublishRequest) -> Any:
    caller = require_user(request, write=True)
    return publish_integration(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        prom_id=prom_id,
        version=parse_if_match(request.headers.get("if-match")),
        expected_epoch=body.expected_epoch,
        expected_revision=body.expected_revision,
        request_id=request_uuid(request),
    )
