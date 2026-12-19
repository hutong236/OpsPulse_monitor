"""工作台摘要。只读聚合，dashboard.read 成对校验，默认拒绝。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1.dashboard_schemas import DashboardSummary
from app.api.v1.schemas import ErrorBody
from app.domains.report.summary import dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


@router.get(
    "/summary",
    response_model=DashboardSummary,
    operation_id="dashboard_summary",
    responses=_ERRORS,
)
def get_dashboard_summary(
    request: Request,
    scope_id: UUID = Query(),
    days: int = Query(default=7, ge=1, le=31),
) -> Any:
    caller = require_user(request, write=False)
    return dashboard_summary(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        request_id=request_uuid(request),
        response_days=days,
    )
