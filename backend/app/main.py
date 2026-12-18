"""ASGI 入口。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.health import router as health_router
from app.api.middleware import RequestIdMiddleware
from app.api.v1.router import router as v1_router
from app.core.config import Settings, get_settings
from app.core.db import create_db_engine
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.domains.integration.probe import RealTlsProbe

_DESCRIPTION = (
    "OpsPulse Monitor API。本修订提供进程探针、服务端会话、CSRF、RBAC、"
    "Prometheus 接入、资源监控、Alertmanager Webhook v4 原始收件、告警事件化，"
    "以及规则草稿、阈值模板和只读预览。本修订不发布 Prometheus 规则。"
    "202 只表示 raw 已提交，不是通知成功。"
    "DD-04 已于 2026-12-18 批准：创建级别不变，当前级别取活动成员最高级，同 K 不同级别隔离。"
    "DD-02、DD-03、DD-06 与 DD-07 仍是 Proposed。"
)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else get_settings()
    docs = "/docs" if resolved.expose_docs else None
    redoc = "/redoc" if resolved.expose_docs else None
    openapi_url = "/openapi.json" if resolved.expose_docs else None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved.log_level)
        engine = create_db_engine(resolved)
        app.state.engine = engine
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title="OpsPulse Monitor",
        version=__version__,
        description=_DESCRIPTION,
        servers=[{"url": "http://127.0.0.1:8000", "description": "local"}],
        docs_url=docs,
        redoc_url=redoc,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )
    app.state.settings = resolved
    app.state.engine = None
    app.state.probe = RealTlsProbe()
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(v1_router, prefix="/api/v1")
    app.add_middleware(RequestIdMiddleware)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )
