"""管理端运维路由：健康聚合、死信列表/重放、接入与发送运行日志（S7-06）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.deps import current_engine, request_uuid, require_user
from app.api.v1.ops_schemas import (
    AdminHealth,
    DeadLetterPage,
    DeadLetterReplay,
    LogEntryPage,
    RawReplayAccepted,
)
from app.api.v1.schemas import ErrorBody
from app.domains.integration.alertmanager_service import replay_raw
from app.domains.ops import ops_dead_letters, ops_health, ops_logs, ops_replay_dead_letter

router = APIRouter(prefix="/admin", tags=["admin"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    422: {"model": ErrorBody},
}


@router.get(
    "/health", response_model=AdminHealth, operation_id="admin_ops_health", responses=_ERRORS
)
def get_admin_health(request: Request) -> Any:
    caller = require_user(request, write=False)
    return ops_health(
        current_engine(request),
        caller,
        request_id=request_uuid(request),
    )


@router.get(
    "/dead-letters",
    response_model=DeadLetterPage,
    operation_id="admin_dead_letter_list",
    responses=_ERRORS,
)
def list_dead_letters(
    request: Request,
    scope_id: UUID | None = None,
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return ops_dead_letters(
        current_engine(request),
        caller,
        scope_id=scope_id,
        cursor=cursor,
        limit=limit,
        request_id=request_uuid(request),
    )


@router.post(
    "/dead-letters/{raw_id}/replay",
    response_model=RawReplayAccepted,
    status_code=202,
    operation_id="admin_dead_letter_replay",
    responses=_ERRORS,
)
def replay_dead_letter(request: Request, raw_id: UUID, body: DeadLetterReplay) -> Any:
    caller = require_user(request, write=True)
    return ops_replay_dead_letter(
        current_engine(request),
        replay_raw,
        caller,
        raw_id=raw_id,
        reason=body.reason,
        request_id=request_uuid(request),
    )


@router.get(
    "/logs", response_model=LogEntryPage, operation_id="admin_run_log_list", responses=_ERRORS
)
def list_run_logs(
    request: Request,
    component: str | None = Query(default=None, max_length=32),
    level: str | None = Query(default=None, max_length=8),
    request_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return ops_logs(
        current_engine(request),
        caller,
        component=component,
        level=level,
        request_id_filter=request_id,
        start=start,
        end=end,
        cursor=cursor,
        limit=limit,
        request_id=request_uuid(request),
    )
