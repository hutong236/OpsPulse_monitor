"""工作台摘要接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel

Severity = Literal["P1", "P2", "P3", "P4"]
Lifecycle = Literal["FIRING", "PROCESSING", "RECOVERED", "CLOSED"]
EffectiveStatus = Literal["NORMAL", "WARNING", "CRITICAL", "UNKNOWN"]


class TrendDay(ApiModel):
    date: date
    created: int


class RiskObject(ApiModel):
    resource_id: UUID
    name: str
    effective_status: EffectiveStatus
    active_alerts: int


class LatestAlertItem(ApiModel):
    id: UUID
    title: str
    severity: Severity
    created_severity: Severity
    lifecycle_status: Lifecycle
    resource_id: UUID | None
    resource_name: str | None
    created_at: datetime


class DashboardSummary(ApiModel):
    as_of: datetime
    business_timezone: str
    resource_total: int
    health_rate: float | None = Field(default=None, ge=0, le=1)
    active_total: int
    muted_active: int
    actionable_active: int
    pending_archive: int
    closed_source_active: int
    avg_response_seconds: float | None = None
    avg_response_window_days: int = 7
    trend_7d: list[TrendDay]
    risk_objects: list[RiskObject]
    latest_alerts: list[LatestAlertItem]
