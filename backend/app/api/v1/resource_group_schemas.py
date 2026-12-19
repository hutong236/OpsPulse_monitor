"""资源分组接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class ResourceGroup(ApiModel):
    id: UUID
    scope_id: UUID
    name: str
    member_count: int
    resource_ids: list[str]
    created_at: datetime


class ResourceGroupPage(ApiModel):
    items: list[ResourceGroup]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class ResourceGroupCreate(ApiModel):
    scope_id: UUID
    name: str = Field(min_length=1, max_length=128)
    resource_ids: list[UUID] = Field(default_factory=list, max_length=500)


class ResourceGroupPatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    resource_ids: list[UUID] | None = Field(default=None, max_length=500)
