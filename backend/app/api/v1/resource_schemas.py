"""资源与指标接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel

HealthStatus = Literal["NORMAL", "WARNING", "CRITICAL", "UNKNOWN"]
Freshness = Literal["FRESH", "STALE", "MISSING"]


class MetricValueModel(ApiModel):
    value: str
    observed_at: datetime
    fresh: bool
    unit: str


class LastGoodValueModel(ApiModel):
    value: str
    observed_at: datetime
    unit: str


class MetricSnapshotModel(ApiModel):
    cpu: MetricValueModel | None
    memory: MetricValueModel | None
    up: MetricValueModel | None


class LastGoodModel(ApiModel):
    cpu: LastGoodValueModel | None = None
    memory: LastGoodValueModel | None = None


class HealthModel(ApiModel):
    status: HealthStatus
    observed_at: datetime
    metrics_observed_at: datetime | None
    freshness: Freshness
    reason: dict[str, Any]
    metrics: MetricSnapshotModel
    last_good_metrics: LastGoodModel
    refresh_error_code: str | None
    active_source_evidence: list[dict[str, Any]]
    projection_version: int


class ResourceTargetModel(ApiModel):
    id: UUID
    prom_id: UUID
    target_id: UUID
    job: str
    instance: str
    critical: bool
    enabled: bool
    scrape_interval_seconds: int


class ResourceModel(ApiModel):
    id: UUID
    scope_id: UUID
    name: str
    type: str
    ip: str | None
    owner_id: UUID | None
    owner_display_name: str | None
    environment: str
    enabled: bool
    version: int
    targets: list[ResourceTargetModel]
    health: HealthModel


class ResourcePage(ApiModel):
    items: list[ResourceModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class ResourceWrite(ApiModel):
    scope_id: UUID
    name: str = Field(min_length=1, max_length=128)
    type: str = Field(min_length=1, max_length=32)
    ip: str | None = Field(default=None, max_length=64)
    owner_id: UUID | None = None
    environment: str = Field(min_length=1, max_length=32)
    enabled: bool = True
    target_id: UUID | None = None


class ResourcePatch(ApiModel):
    name: str | None = Field(default=None, max_length=128)
    type: str | None = Field(default=None, max_length=32)
    ip: str | None = Field(default=None, max_length=64)
    owner_id: UUID | None = None
    environment: str | None = Field(default=None, max_length=32)
    enabled: bool | None = None
    target_id: UUID | None = None


class MetricPointModel(ApiModel):
    timestamp: datetime
    value: str | None


class MetricSeriesItem(ApiModel):
    labels: dict[str, str]
    points: list[MetricPointModel]


class MetricSeriesModel(ApiModel):
    resource_id: UUID
    metric: str
    unit: str
    mode: Literal["instant", "range"]
    series: list[MetricSeriesItem]
    observed_at: datetime | None
    freshness: Freshness
    error_code: str | None
    last_good: LastGoodValueModel | None


class RefreshRequest(ApiModel):
    scope_id: UUID | None = None
    resource_ids: list[UUID] = Field(default_factory=list, max_length=100)


class RefreshFailureModel(ApiModel):
    resource_id: UUID
    error_code: str


class RefreshResultModel(ApiModel):
    items: list[ResourceModel]
    failures: list[RefreshFailureModel]
