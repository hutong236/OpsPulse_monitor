"""业务路由。当前挂载身份、会话、管理、系统配置、Prometheus、Alertmanager、资源、告警、规则草稿、工作台、报表、拓扑、维护窗口与运维日志。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.admin_ops import router as admin_ops_router
from app.api.v1.admin_settings import router as admin_settings_router
from app.api.v1.alertmanager import router as alertmanager_router
from app.api.v1.alerts import router as alert_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboards import router as dashboard_router
from app.api.v1.integrations import router as integration_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.notifications import router as notification_router
from app.api.v1.releases import router as release_router
from app.api.v1.reports import router as report_router
from app.api.v1.resource_groups import router as resource_group_router
from app.api.v1.resources import router as resource_router
from app.api.v1.rules import router as rule_router
from app.api.v1.topologies import router as topology_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(integration_router)
router.include_router(alertmanager_router)
router.include_router(resource_router)
router.include_router(resource_group_router)
router.include_router(alert_router)
router.include_router(rule_router)
router.include_router(release_router)

router.include_router(notification_router)
router.include_router(dashboard_router)
router.include_router(report_router)
router.include_router(topology_router)
router.include_router(admin_ops_router)
router.include_router(admin_settings_router)
router.include_router(maintenance_router)
