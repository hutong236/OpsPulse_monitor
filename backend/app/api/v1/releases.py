"""发布记录查询与 UNKNOWN 对账。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1.rule_schemas import ReconcileRequest, ReleaseModel
from app.api.v1.rules import _probe
from app.api.v1.schemas import ErrorBody
from app.domains.rule.release_service import get_release, reconcile_release

router = APIRouter(prefix="/releases", tags=["releases"])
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


@router.get(
    "/{release_id}",
    response_model=ReleaseModel,
    operation_id="release_get",
    responses=_ERRORS,
)
def get_one(request: Request, release_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return get_release(
        current_engine(request),
        caller,
        release_id,
        request_uuid(request),
    )


@router.post(
    "/{release_id}/reconcile",
    response_model=ReleaseModel,
    operation_id="release_reconcile",
    responses=_ERRORS,
)
def reconcile_one(request: Request, release_id: UUID, body: ReconcileRequest) -> Any:
    caller = require_user(request, write=True)
    return reconcile_release(
        current_engine(request),
        current_settings(request),
        caller,
        _probe(request),
        release_id=release_id,
        prom_ids=body.prom_ids,
        request_id=request_uuid(request),
    )
