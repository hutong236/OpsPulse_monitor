"""进程探针。响应保持最小，不使用业务错误信封。"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.health import HealthLive, HealthReady, check_ready
from app.core.paths import alembic_ini

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthLive, operation_id="health_live")
def live() -> HealthLive:
    return HealthLive(status="ok")


@router.get(
    "/health/ready",
    operation_id="health_ready",
    response_model=HealthReady,
    responses={
        200: {"model": HealthReady, "description": "数据库与 schema 可用"},
        503: {"model": HealthReady, "description": "数据库或 schema 不可用"},
    },
)
def ready(request: Request) -> JSONResponse:
    report = check_ready(getattr(request.app.state, "engine", None), alembic_ini())
    status_code = 200 if report.status == "ok" else 503
    return JSONResponse(status_code=status_code, content=report.model_dump(mode="json"))
