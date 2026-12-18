"""告警事件接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from app.api.models import ApiModel

Severity = Literal["P1", "P2", "P3", "P4"]
Lifecycle = Literal["FIRING", "PROCESSING", "RECOVERED", "CLOSED"]
MappingState = Literal["BOUND", "PENDING_BIND", "QUARANTINE"]
SourceState = Literal["ACTIVE", "RESOLVED", "SUPERSEDED"]


class AlertEventModel(ApiModel):
    id: UUID
    scope_id: UUID
    source_type: Literal["AUTO", "MANUAL"]
    title: str
    alertname: str | None
    resource_id: UUID | None
    resource_name: str | None
    severity: Severity
    created_severity: Severity
    lifecycle_status: Lifecycle
    notification_muted: bool
    source_residual: bool
    owner_id: UUID | None
    assignee_id: UUID | None
    created_at: datetime
    claimed_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    last_firing_at: datetime | None
    repeat_count: int
    version: int
    mapping_state: MappingState
    severity_anomaly: bool
    fingerprint: str | None
    identity_key: str
    source_key: str


class AlertEventPage(ApiModel):
    items: list[AlertEventModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class RuleSnapshotModel(ApiModel):
    status: Literal["UNAVAILABLE", "VERIFIED"]
    reason: Literal["HISTORICAL_EXPR_UNVERIFIED", "PUBLISHED_VERSION"]
    rule_id: UUID | None
    version_id: UUID | None
    release_id: UUID | None
    expr: str | None
    severity: Severity | None
    for_seconds: int | None
    labels: dict[str, str] | None


class AlertEventDetail(AlertEventModel):
    description: str | None
    labels: dict[str, str]
    annotations: dict[str, str]
    expr_status: Literal["UNAVAILABLE", "VERIFIED"]
    expr: str | None
    rule_snapshot: RuleSnapshotModel


class AlertAnnotationModel(ApiModel):
    event_id: UUID
    annotations: dict[str, str]
    expr_status: Literal["UNAVAILABLE", "VERIFIED"]
    expr: str | None
    rule_snapshot: RuleSnapshotModel


class AlertMemberModel(ApiModel):
    id: UUID
    source_key: str
    identity_key: str
    starts_at: datetime
    starts_at_exact: str
    severity: Severity
    severity_anomaly: bool
    original_severity: str | None
    source_state: SourceState
    resource_id: UUID | None
    last_received_at: datetime
    resolved_at: datetime | None
    labels: dict[str, str]


class AlertMemberPage(ApiModel):
    items: list[AlertMemberModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class AlertTimelineModel(ApiModel):
    id: UUID
    seq: int
    action: str
    actor_type: Literal["USER", "SYSTEM"]
    actor_id: UUID | None
    occurred_at: datetime
    metadata: dict[str, Any]


class AlertTimelinePage(ApiModel):
    items: list[AlertTimelineModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class QuarantineRawModel(ApiModel):
    id: UUID
    isolation_reason: str | None
    severity: Severity
    original_severity: str | None
    source_key: str
    alertname: str | None
    received_at: datetime


class QuarantineRawPage(ApiModel):
    items: list[QuarantineRawModel]
    as_of: datetime
