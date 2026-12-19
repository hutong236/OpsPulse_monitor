"""系统配置接口模型（S8-01）。未知字段拒绝，禁止明文秘密。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel
from app.domains.platform.settings import (
    LOW_HEALTH_THRESHOLD_DEFAULT,
    RETENTION_DAYS_DEFAULT,
    RETENTION_DAYS_MAX,
    RETENTION_DAYS_MIN,
)


class PlatformSettings(ApiModel):
    low_health_threshold: float = Field(default=LOW_HEALTH_THRESHOLD_DEFAULT, ge=0, le=1)
    retention_days: int = Field(
        default=RETENTION_DAYS_DEFAULT, ge=RETENTION_DAYS_MIN, le=RETENTION_DAYS_MAX
    )


class SettingsPatch(ApiModel):
    """部分更新；没有任何密钥字段，未知字段（含明文秘密）一律 422。"""

    low_health_threshold: float | None = Field(default=None, ge=0, le=1)
    retention_days: int | None = Field(default=None, ge=RETENTION_DAYS_MIN, le=RETENTION_DAYS_MAX)


class ChannelSecretRef(ApiModel):
    kind: str
    enabled: bool
    credential_ref_masked: str | None


class EvaluationNote(ApiModel):
    stale_after_cycles: int
    note: str


class RetentionPolicyState(ApiModel):
    proposed_days: int
    effective: bool
    status: str
    note: str


class AdminSettingsView(ApiModel):
    settings: PlatformSettings
    version: int
    evaluation: EvaluationNote
    retention: RetentionPolicyState
    channel_secrets: list[ChannelSecretRef]


class ScopeHealth(ApiModel):
    scope_id: UUID
    scope_name: str
    health_rate: float | None = Field(default=None, ge=0, le=1)


class LowHealthImpact(ApiModel):
    threshold: float
    scope_total: int
    scopes_below: list[ScopeHealth]


class RetentionImpact(ApiModel):
    proposed_days: int
    cutoff: datetime
    closed_events_older: int
    raw_received_older: int
    active_events_in_range: int
    effective: bool


class SettingsImpact(ApiModel):
    low_health: LowHealthImpact
    retention: RetentionImpact
