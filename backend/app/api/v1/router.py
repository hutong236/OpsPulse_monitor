"""业务路由。当前挂载身份、会话、管理、Prometheus、Alertmanager、资源与告警事件。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.alertmanager import router as alertmanager_router
from app.api.v1.alerts import router as alert_router
from app.api.v1.auth import router as auth_router
from app.api.v1.integrations import router as integration_router
from app.api.v1.resources import router as resource_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(integration_router)
router.include_router(alertmanager_router)
router.include_router(resource_router)
router.include_router(alert_router)
