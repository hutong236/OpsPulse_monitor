"""报表接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel

Severity = Literal["P1", "P2", "P3", "P4"]
Lifecycle = Literal["FIRING", "PROCESSING", "RECOVERED", "CLOSED"]


class ReportBuckets(ApiModel):
    pending: int
    dead_letter: int
    merged: int
    stale: int
    closed_active: int
    resolved: int


class BreakdownKey(ApiModel):
    day: str | None = None
    severity: Severity | None = None
    resource_id: UUID | None = None
    resource_name: str | None = None
    group_id: UUID | None = None
    group_name: str | None = None


class BreakdownRow(ApiModel):
    key: BreakdownKey
    created: int


class RecoveryStats(ApiModel):
    """FR-RPT-06：窗口内首次恢复事件的平均恢复时长；零样本为 null。"""

    avg_seconds: float | None = None
    sample_count: int


CloseReason = Literal[
    "RESOLVED_CONFIRMED",
    "FALSE_POSITIVE",
    "DUPLICATE",
    "KNOWN_ISSUE",
    "OTHER",
    "UNKNOWN",
]


class CloseReasonCount(ApiModel):
    """关闭原因分布（按 closed_at 落入窗口）；UNKNOWN 表示未记录结构化原因。"""

    reason: CloseReason
    count: int


class AlertReport(ApiModel):
    as_of: datetime
    business_timezone: str
    scope_id: UUID
    start: datetime
    end: datetime
    created_count: int
    closed_throughput: int
    cohort_closed: int
    completion_rate: float | None = Field(default=None, ge=0, le=1)
    high_created_count: int = 0
    high_created_ratio: float | None = Field(default=None, ge=0, le=1)
    breakdown: list[BreakdownRow] = Field(default_factory=list)
    recovery: RecoveryStats
    close_reasons: list[CloseReasonCount] = Field(default_factory=list)
    raw_firing_count: int
    new_event_raw_count: int
    compression_rate: float | None = Field(default=None, ge=0, le=1)
    settled: bool
    buckets: ReportBuckets


class ReportDrillItem(ApiModel):
    id: UUID
    title: str
    severity: Severity
    created_severity: Severity
    lifecycle_status: Lifecycle
    resource_id: UUID | None
    created_at: datetime
    closed_at: datetime | None
    close_reason: str | None = None
    resolved_at: datetime | None = None


class ReportDrillPage(ApiModel):
    items: list[ReportDrillItem]
    total: int
    page: int
    page_size: int
    business_timezone: str
    as_of: datetime


class RawDeliveryItem(ApiModel):
    id: UUID
    received_at: datetime
    source_key: str
    identity_key: str
    source_status: Literal["FIRING", "RESOLVED"]
    severity: Severity
    bucket: str
    event_id: UUID | None
    processed_at: datetime | None


class RawDeliveryPage(ApiModel):
    items: list[RawDeliveryItem]
    cursor: str | None
    as_of: datetime
