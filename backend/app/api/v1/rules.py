"""规则草稿、版本对比与只读预览。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.rule_schemas import (
    ReleaseModel,
    ReleasePage,
    RuleDiffModel,
    RuleDraft,
    RuleModel,
    RulePage,
    RulePatch,
    RulePreviewModel,
    RulePreviewRequest,
    RulePublishRequest,
    RuleRollbackRequest,
    RuleVersionModel,
    RuleVersionPage,
)
from app.api.v1.schemas import ErrorBody
from app.core.failures import AppError
from app.domains.integration.probe import RealTlsProbe
from app.domains.rule.release_service import list_rule_releases, publish_rule, rollback_rule
from app.domains.rule.service import (
    create_rule,
    diff_versions,
    get_rule,
    get_version,
    list_rules,
    list_versions,
    patch_rule,
    preview_rule,
)

router = APIRouter(prefix="/rules", tags=["rules"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    428: {"model": ErrorBody},
    502: {"model": ErrorBody},
    503: {"model": ErrorBody},
}


def _probe(request: Request) -> Any:
    probe = getattr(request.app.state, "probe", None)
    if probe is None:
        return RealTlsProbe()
    return probe


@router.get("", response_model=RulePage, operation_id="rule_list", responses=_ERRORS)
def list_rule_page(
    request: Request,
    scope_id: UUID | None = None,
    enabled: bool | None = None,
    search: str | None = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_rules(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        enabled=enabled,
        search=search,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "",
    response_model=RuleModel,
    status_code=201,
    operation_id="rule_create",
    responses=_ERRORS,
)
def create_one(request: Request, body: RuleDraft) -> Any:
    caller = require_user(request, write=True)
    return create_rule(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=body.scope_id,
        name=body.name,
        target_prom_ids=body.target_prom_ids,
        resource_ids=body.resource_ids,
        mode=body.mode,
        metric=body.metric,
        operator=body.operator,
        threshold=body.threshold,
        expr=body.expr,
        for_seconds=body.for_seconds,
        severity=body.severity,
        labels=body.labels,
        annotations=body.annotations,
        aggregation_label=body.aggregation_label,
        enabled=body.enabled,
        request_id=request_uuid(request),
        conditions=[c.model_dump() for c in body.conditions] if body.conditions else None,
    )


@router.post(
    "/preview",
    response_model=RulePreviewModel,
    operation_id="rule_preview",
    responses=_ERRORS,
)
def preview_one(request: Request, body: RulePreviewRequest) -> Any:
    caller = require_user(request, write=True)
    return preview_rule(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        scope_id=body.scope_id,
        name=body.name,
        target_prom_ids=body.target_prom_ids,
        resource_ids=body.resource_ids,
        mode=body.mode,
        metric=body.metric,
        operator=body.operator,
        threshold=body.threshold,
        expr=body.expr,
        for_seconds=body.for_seconds,
        severity=body.severity,
        labels=body.labels,
        annotations=body.annotations,
        aggregation_label=body.aggregation_label,
        enabled=body.enabled,
        rule_id=body.rule_id,
        request_id=request_uuid(request),
        conditions=[c.model_dump() for c in body.conditions] if body.conditions else None,
    )


@router.get(
    "/{rule_id}",
    response_model=RuleModel,
    operation_id="rule_get",
    responses=_ERRORS,
)
def get_one(request: Request, rule_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_rule(current_engine(request), caller, rule_id, request_uuid(request))


@router.patch(
    "/{rule_id}",
    response_model=RuleModel,
    operation_id="rule_patch",
    responses=_ERRORS,
)
def patch_one(request: Request, rule_id: UUID, body: RulePatch) -> Any:
    caller = require_user(request, write=True)
    changes = {field: getattr(body, field) for field in body.model_fields_set}
    return patch_rule(
        current_engine(request),
        current_settings(request),
        caller,
        rule_id=rule_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        changes=changes,
        request_id=request_uuid(request),
    )


@router.get(
    "/{rule_id}/versions",
    response_model=RuleVersionPage,
    operation_id="rule_version_list",
    responses=_ERRORS,
)
def list_version_page(
    request: Request,
    rule_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_versions(
        current_engine(request),
        current_settings(request),
        caller,
        rule_id=rule_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.get(
    "/{rule_id}/versions/{version_id}",
    response_model=RuleVersionModel,
    operation_id="rule_version_get",
    responses=_ERRORS,
)
def get_version_one(request: Request, rule_id: UUID, version_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_version(
        current_engine(request),
        caller,
        rule_id,
        version_id,
        request_uuid(request),
    )


def _expectations(
    body: RulePublishRequest | RuleRollbackRequest,
) -> dict[UUID, tuple[int, str]] | None:
    if body.targets is None:
        return None
    found: dict[UUID, tuple[int, str]] = {}
    for item in body.targets:
        if item.prom_id in found:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"field": "targets", "reason": "duplicate"},
            )
        found[item.prom_id] = (item.expected_fence, item.expected_hash)
    return found


@router.post(
    "/{rule_id}/publish",
    response_model=ReleaseModel,
    operation_id="rule_publish",
    responses=_ERRORS,
)
def publish_one(request: Request, rule_id: UUID, body: RulePublishRequest) -> Any:
    caller = require_user(request, write=True)
    return publish_rule(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        rule_id=rule_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        version_id=body.version_id,
        preview_hash=body.preview_hash,
        expectations=_expectations(body),
        request_id=request_uuid(request),
    )


@router.post(
    "/{rule_id}/rollback",
    response_model=ReleaseModel,
    operation_id="rule_rollback",
    responses=_ERRORS,
)
def rollback_one(request: Request, rule_id: UUID, body: RuleRollbackRequest) -> Any:
    caller = require_user(request, write=True)
    return rollback_rule(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        rule_id=rule_id,
        expected_version=parse_if_match(request.headers.get("if-match")),
        version_id=body.version_id,
        expectations=_expectations(body),
        request_id=request_uuid(request),
    )


@router.get(
    "/{rule_id}/releases",
    response_model=ReleasePage,
    operation_id="rule_release_list",
    responses=_ERRORS,
)
def list_release_page(
    request: Request,
    rule_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return list_rule_releases(
        current_engine(request),
        current_settings(request),
        caller,
        rule_id=rule_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.get(
    "/{rule_id}/diff",
    response_model=RuleDiffModel,
    operation_id="rule_diff",
    responses=_ERRORS,
)
def diff_one(
    request: Request,
    rule_id: UUID,
    left: UUID,
    right: UUID,
) -> Any:
    caller = require_user(request, write=False)
    return diff_versions(
        current_engine(request),
        caller,
        rule_id,
        left,
        right,
        request_uuid(request),
    )
