"""AM 维护窗口接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class MaintenanceMatcher(ApiModel):
    name: str
    value: str
    isRegex: bool = False
    isEqual: bool = True


class MaintenanceTarget(ApiModel):
    id: UUID
    am_id: UUID
    silence_id: str | None
    desired_state: str
    applied_state: str
    error_code: str | None
    version: int


class MaintenanceWindow(ApiModel):
    id: UUID
    scope_id: UUID
    starts_at: datetime
    ends_at: datetime
    matcher: list[MaintenanceMatcher]
    state: str
    preview_hash: str
    version: int
    created_at: datetime
    targets: list[MaintenanceTarget]
    as_of: datetime | None = None


class MaintenanceWindowPage(ApiModel):
    items: list[MaintenanceWindow]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class MaintenancePreviewRequest(ApiModel):
    scope_id: UUID
    starts_at: str = Field(min_length=10, max_length=64)
    ends_at: str = Field(min_length=10, max_length=64)
    resource_ids: list[UUID] = Field(min_length=1, max_length=100)


class MaintenancePreview(ApiModel):
    matcher: list[MaintenanceMatcher]
    am_ids: list[str]
    resource_count: int
    warnings: list[str]
    preview_hash: str
    expires_at: datetime


class MaintenanceWindowCreate(ApiModel):
    preview_hash: str = Field(min_length=32, max_length=128)
    scope_id: UUID
    starts_at: str = Field(min_length=10, max_length=64)
    ends_at: str = Field(min_length=10, max_length=64)
    matcher: list[MaintenanceMatcher] = Field(min_length=1, max_length=100)
    am_ids: list[UUID] = Field(min_length=1, max_length=20)


class MaintenanceAccepted(ApiModel):
    id: UUID
    state: str
    version: int


class MaintenanceRetry(ApiModel):
    am_ids: list[UUID] = Field(default_factory=list, max_length=20)
    reason: str = Field(min_length=1, max_length=512)


class MaintenanceEnd(ApiModel):
    reason: str = Field(min_length=1, max_length=512)
