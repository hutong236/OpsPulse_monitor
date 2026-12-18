"""告警事件接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel

Severity = Literal["P1", "P2", "P3", "P4"]
Lifecycle = Literal["FIRING", "PROCESSING", "RECOVERED", "CLOSED"]
MappingState = Literal["BOUND", "PENDING_BIND", "QUARANTINE"]
SourceState = Literal["ACTIVE", "RESOLVED", "SUPERSEDED"]
CloseReason = Literal[
    "RESOLVED_CONFIRMED",
    "FALSE_POSITIVE",
    "DUPLICATE",
    "KNOWN_ISSUE",
    "OTHER",
]
IntentType = Literal[
    "EVENT_CREATED",
    "EVENT_ESCALATED",
    "EVENT_CLAIMED",
    "EVENT_ASSIGNED",
    "EVENT_HANDOVER",
    "EVENT_RECOVERED",
    "EVENT_CLOSED",
]
IntentStatus = Literal["PENDING", "CANCELLED", "DISPATCHED"]


class AlertSuggestionModel(ApiModel):
    code: str
    category: str
    title: str
    steps: list[str]


class AlertSuggestionResponse(ApiModel):
    event_id: UUID
    disclaimer: str
    items: list[AlertSuggestionModel]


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
    source_still_firing: bool
    source_residual: bool
    owner_id: UUID | None
    assignee_id: UUID | None
    created_at: datetime
    claimed_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    last_firing_at: datetime | None
    repeat_count: int
    close_reason: CloseReason | None
    close_description: str | None
    aggregation_key: str | None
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


class ManualInput(ApiModel):
    title: str = Field(min_length=1, max_length=256)
    severity: Severity
    resource_id: UUID | None = None
    node_ids: list[UUID] = Field(default_factory=list, max_length=100)
    description: str | None = Field(default=None, max_length=2000)


class ManualTarget(ApiModel):
    kind: Literal["resource", "node"]
    id: UUID
    scope_id: UUID
    name: str


class AlertEventDetail(AlertEventModel):
    node_ids: list[UUID]
    node_names: list[str]
    description: str | None
    labels: dict[str, str]
    annotations: dict[str, str]
    expr_status: Literal["UNAVAILABLE", "VERIFIED"]
    expr: str | None
    rule_snapshot: RuleSnapshotModel
    suggestions: list[AlertSuggestionModel]
    suggestion_disclaimer: str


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


class AlertNoteModel(ApiModel):
    id: UUID
    event_id: UUID
    timeline_seq: int
    author_id: UUID
    author_display: str
    body: str
    created_at: datetime


class AlertNoteCreated(AlertNoteModel):
    event_version: int


class AlertNotePage(ApiModel):
    items: list[AlertNoteModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class AlertNotificationIntentModel(ApiModel):
    id: UUID
    scope_id: UUID
    event_id: UUID
    intent_type: IntentType
    severity: Severity
    lifecycle_status: Lifecycle
    source_still_firing: bool
    status: IntentStatus
    dedupe_key: str
    payload: dict[str, Any]
    created_at: datetime


class AlertNotificationIntentPage(ApiModel):
    items: list[AlertNotificationIntentModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class AlertClaimRequest(ApiModel):
    pass


class AlertAssignRequest(ApiModel):
    assignee_id: UUID
    reason: str | None = Field(default=None, max_length=500)


class AlertHandoverRequest(ApiModel):
    owner_id: UUID
    reason: str = Field(min_length=1, max_length=500)


class AlertNoteCreateRequest(ApiModel):
    body: str = Field(min_length=1, max_length=2000)


class AlertCloseRequest(ApiModel):
    reason: CloseReason
    description: str | None = Field(default=None, max_length=1000)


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
