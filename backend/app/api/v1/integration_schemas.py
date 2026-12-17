"""Prometheus 接入接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class ConfigStateModel(ApiModel):
    fence: int
    blocked: bool
    state: str
    applied_revision: int
    desired_revision: int


class CheckResultModel(ApiModel):
    epoch: int
    step: str
    ok: bool
    error_code: str | None
    detail: dict[str, Any]
    checked_at: datetime


class IntegrationModel(ApiModel):
    id: UUID
    logical_source_id: str
    name: str
    query_endpoint: str
    credential_ref: str | None
    adapter_type: str
    config_epoch: int
    ready_epoch: int | None
    status: str
    scrape_interval_seconds: int
    version: int
    scope_ids: list[UUID]
    checks: list[CheckResultModel]
    config_state: ConfigStateModel


class IntegrationPage(ApiModel):
    items: list[IntegrationModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class IntegrationWrite(ApiModel):
    scope_id: UUID
    logical_source_id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    query_endpoint: str = Field(min_length=8, max_length=300)
    credential_ref: str | None = Field(default=None, max_length=128)
    scrape_interval_seconds: int = Field(ge=1, le=3600)


class IntegrationPatch(ApiModel):
    name: str | None = Field(default=None, max_length=128)
    query_endpoint: str | None = Field(default=None, max_length=300)
    credential_ref: str | None = Field(default=None, max_length=128)
    scrape_interval_seconds: int | None = Field(default=None, ge=1, le=3600)


class CheckRequest(ApiModel):
    expected_epoch: int = Field(ge=1)
    step: Literal["connectivity", "mapping", "publish", "scrape_up"]


class MappingModel(ApiModel):
    id: UUID
    source_key: str
    map_label: str


class TargetModel(ApiModel):
    id: UUID
    prom_id: UUID
    scope_id: UUID
    job: str
    instance: str
    enabled: bool
    version: int
    mapping: MappingModel | None


class TargetPage(ApiModel):
    items: list[TargetModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class TargetWrite(ApiModel):
    scope_id: UUID
    job: str = Field(min_length=1, max_length=63)
    instance: str = Field(min_length=3, max_length=280)


class MappingWrite(ApiModel):
    map_label: str = Field(default="unassigned", min_length=1, max_length=63)


class MappingCreated(ApiModel):
    id: UUID
    prom_id: UUID
    target_id: UUID
    source_key: str
    map_label: str
    config_epoch: int


class PublishRequest(ApiModel):
    expected_epoch: int = Field(ge=1)
    expected_revision: int = Field(ge=0)
