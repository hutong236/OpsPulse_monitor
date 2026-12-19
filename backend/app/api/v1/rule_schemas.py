"""规则草稿接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class CompoundCondition(ApiModel):
    metric: Literal["cpu", "memory"]
    operator: Literal[">", ">=", "<", "<=", "=="]
    threshold: str = Field(pattern=r"^(100(\.0{1,4})?|[0-9]{1,2}(\.[0-9]{1,4})?)$")


RuleMode = Literal["THRESHOLD", "PROMQL", "COMPOUND"]
Severity = Literal["P1", "P2", "P3", "P4"]
SampleState = Literal["OK", "NO_DATA", "UNAVAILABLE"]


class AppliedVersionModel(ApiModel):
    prom_id: UUID
    version_id: UUID | None
    desired_version_id: UUID | None


class RuleModel(ApiModel):
    id: UUID
    scope_id: UUID
    name: str
    stable_alertname: str
    enabled: bool
    latest_version: int
    draft_version_id: UUID
    desired_version_id: UUID | None
    applied_version_id: UUID | None
    version: int
    mode: RuleMode
    metric: str | None
    operator: str | None
    threshold: str | None
    conditions: list[CompoundCondition] | None = None
    expr: str
    for_seconds: int
    severity: Severity
    labels: dict[str, str]
    annotations: dict[str, str]
    rendered_labels: dict[str, str]
    rendered_annotations: dict[str, str]
    aggregation_label: str | None
    resource_ids: list[UUID]
    target_prom_ids: list[UUID]
    preview_hash: str
    applied_versions: list[AppliedVersionModel]


class RulePage(ApiModel):
    items: list[RuleModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class RuleDraft(ApiModel):
    scope_id: UUID
    name: str = Field(min_length=1, max_length=128)
    target_prom_ids: list[UUID] = Field(min_length=1, max_length=8)
    resource_ids: list[UUID] = Field(default_factory=list, max_length=50)
    mode: RuleMode
    metric: str | None = Field(default=None, max_length=32)
    operator: str | None = Field(default=None, max_length=8)
    threshold: str | None = Field(default=None, max_length=16)
    expr: str | None = Field(default=None, max_length=4096)
    for_seconds: int = Field(ge=0, le=86400)
    severity: Severity
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    aggregation_label: str | None = Field(default=None, max_length=64)
    enabled: bool = True
    conditions: list[CompoundCondition] | None = None


class RulePatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    target_prom_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=8)
    resource_ids: list[UUID] | None = Field(default=None, max_length=50)
    mode: RuleMode | None = None
    metric: str | None = Field(default=None, max_length=32)
    operator: str | None = Field(default=None, max_length=8)
    threshold: str | None = Field(default=None, max_length=16)
    expr: str | None = Field(default=None, max_length=4096)
    for_seconds: int | None = Field(default=None, ge=0, le=86400)
    severity: Severity | None = None
    labels: dict[str, str] | None = None
    annotations: dict[str, str] | None = None
    aggregation_label: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None
    conditions: list[CompoundCondition] | None = None


class RuleVersionModel(ApiModel):
    id: UUID
    rule_id: UUID
    scope_id: UUID
    number: int
    name: str
    mode: RuleMode
    metric: str | None
    operator: str | None
    threshold: str | None
    expr: str
    for_seconds: int
    severity: Severity
    labels: dict[str, str]
    annotations: dict[str, str]
    rendered_labels: dict[str, str]
    rendered_annotations: dict[str, str]
    aggregation_label: str | None
    enabled: bool
    resource_ids: list[UUID]
    target_prom_ids: list[UUID]
    content_hash: str
    author_id: UUID
    created_at: datetime
    conditions: list[CompoundCondition] | None = None


class RuleVersionPage(ApiModel):
    items: list[RuleVersionModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class DiffChangeModel(ApiModel):
    field: str
    left: str | None
    right: str | None


class RuleDiffModel(ApiModel):
    left_version_id: UUID
    right_version_id: UUID
    changes: list[DiffChangeModel]


class PreviewSampleModel(ApiModel):
    prom_id: UUID
    labels: dict[str, str]
    value: str
    observed_at: datetime


class PreviewWarningModel(ApiModel):
    code: str
    message: str


class ConfigRevisionModel(ApiModel):
    prom_id: UUID
    config_epoch: int


class RulePreviewRequest(RuleDraft):
    rule_id: UUID | None = None


ReleaseType = Literal["publish", "rollback"]
ReleaseStatus = Literal["PENDING", "APPLIED", "FAILED", "UNKNOWN", "PARTIAL"]
TargetStatus = Literal[
    "PENDING", "WRITING", "RELOADING", "VERIFYING", "APPLIED", "FAILED", "UNKNOWN"
]


class ReleaseFenceModel(ApiModel):
    prom_id: UUID
    expected_fence: int = Field(ge=0)
    expected_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class RulePublishRequest(ApiModel):
    version_id: UUID
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    targets: list[ReleaseFenceModel] | None = None


class RuleRollbackRequest(ApiModel):
    version_id: UUID
    targets: list[ReleaseFenceModel] | None = None


class ReconcileRequest(ApiModel):
    prom_ids: list[UUID] | None = Field(default=None, max_length=8)


class ReleaseTargetModel(ApiModel):
    prom_id: UUID
    status: TargetStatus
    observed_hash: str | None
    fence_token: int
    error_code: str | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    artifact_sha256: str
    marker: str


class ReleaseModel(ApiModel):
    id: UUID
    scope_id: UUID
    rule_id: UUID
    release_type: ReleaseType
    target_version_id: UUID
    previous_release_id: UUID | None
    artifact_sha256: str
    status: ReleaseStatus
    requested_by: UUID
    created_at: datetime
    rule_version: int
    targets: list[ReleaseTargetModel]


class ReleasePage(ApiModel):
    items: list[ReleaseModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class RulePreviewModel(ApiModel):
    canonical_expr: str
    matched_resource_count: int
    matched_target_count: int
    samples: list[PreviewSampleModel]
    sample_state: SampleState
    normalized_diff: list[DiffChangeModel]
    warnings: list[PreviewWarningModel]
    preview_hash: str
    expires_at: datetime
    config_revisions: list[ConfigRevisionModel]
    stable_alertname: str | None
