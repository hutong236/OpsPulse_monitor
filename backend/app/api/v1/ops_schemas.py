"""管理端运维接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class IntegrationHealth(ApiModel):
    prom_total: int
    am_total: int
    not_ready: int


class NotificationFailures(ApiModel):
    failed: int
    unknown: int


class DriftHealth(ApiModel):
    targets_not_applied: int


class AdminHealth(ApiModel):
    as_of: datetime
    queue_lag_seconds: int | None
    dead_letters: int
    integrations: IntegrationHealth
    notification_failures: NotificationFailures
    drift: DriftHealth
    worker_heartbeat: datetime | None


class DeadLetterItem(ApiModel):
    id: UUID
    received_at: datetime
    scope_id: UUID
    source_key: str
    severity: str
    bucket: str
    attempts: int
    error_code: str | None
    processed_at: datetime | None


class DeadLetterPage(ApiModel):
    items: list[DeadLetterItem]
    cursor: str | None
    as_of: datetime


class DeadLetterReplay(ApiModel):
    reason: str = Field(min_length=1, max_length=512)


class RawReplayAccepted(ApiModel):
    id: UUID
    batch_id: UUID
    bucket: str
    received_at: datetime
    attempts: int


class LogEntryItem(ApiModel):
    component: str
    level: str
    request_id: UUID | None
    message: str
    occurred_at: datetime


class LogEntryPage(ApiModel):
    items: list[LogEntryItem]
    cursor: str | None
    as_of: datetime
