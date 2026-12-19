"""报表、下钻与原始投递明细。report.read 成对校验默认拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, current_settings, request_uuid, require_user
from app.api.v1.report_schemas import (
    AlertReport,
    RawDeliveryPage,
    ReportDrillPage,
)
from app.api.v1.schemas import ErrorBody
from app.domains.report.alerts import alerts_drilldown, alerts_report, raw_deliveries

router = APIRouter(prefix="/reports", tags=["reports"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


@router.get("/alerts", response_model=AlertReport, operation_id="report_alerts", responses=_ERRORS)
def get_alert_report(
    request: Request,
    scope_id: UUID = Query(),
    start: datetime = Query(),
    end: datetime = Query(),
    severity: str | None = Query(default=None, max_length=8),
    group_by: str | None = Query(default=None, max_length=64),
    group_id: UUID | None = None,
    resource_id: UUID | None = None,
) -> Any:
    caller = require_user(request, write=False)
    return alerts_report(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        start=start,
        end=end,
        severity=severity,
        request_id=request_uuid(request),
        group_by=group_by,
        group_id=group_id,
        resource_id=resource_id,
    )


@router.get(
    "/alerts/drilldown",
    response_model=ReportDrillPage,
    operation_id="report_alerts_drilldown",
    responses=_ERRORS,
)
def get_report_drilldown(
    request: Request,
    scope_id: UUID = Query(),
    start: datetime = Query(),
    end: datetime = Query(),
    metric: str = Query(max_length=24),
    severity: str | None = Query(default=None, max_length=8),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    group_id: UUID | None = None,
    resource_id: UUID | None = None,
    reason: str | None = Query(default=None, max_length=24),
) -> Any:
    caller = require_user(request, write=False)
    return alerts_drilldown(
        current_engine(request),
        current_settings(request),
        caller,
        scope_id=scope_id,
        start=start,
        end=end,
        metric=metric,
        severity=severity,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
        group_id=group_id,
        resource_id=resource_id,
        reason=reason,
    )


@router.get(
    "/raw-deliveries",
    response_model=RawDeliveryPage,
    operation_id="report_raw_deliveries",
    responses=_ERRORS,
)
def get_raw_deliveries(
    request: Request,
    scope_id: UUID = Query(),
    start: datetime = Query(),
    end: datetime = Query(),
    bucket: str | None = Query(default=None, max_length=24),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return raw_deliveries(
        current_engine(request),
        caller,
        scope_id=scope_id,
        start=start,
        end=end,
        bucket=bucket,
        cursor=cursor,
        limit=limit,
        request_id=request_uuid(request),
    )
