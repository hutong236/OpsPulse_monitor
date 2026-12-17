"""Alertmanager 纳管与 Webhook inbox 的接口模型。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class AlertmanagerModel(ApiModel):
    id: UUID
    name: str
    api_endpoint: str
    credential_ref: str | None
    config_epoch: int
    ready_epoch: int | None
    status: str
    version: int
    scope_ids: list[UUID]
    prom_ids: list[UUID]


class AlertmanagerCreated(AlertmanagerModel):
    token_once: str


class AlertmanagerPage(ApiModel):
    items: list[AlertmanagerModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class AlertmanagerWrite(ApiModel):
    scope_id: UUID
    name: str = Field(min_length=1, max_length=128)
    api_endpoint: str = Field(min_length=8, max_length=300)
    credential_ref: str | None = Field(default=None, max_length=128)


class AlertmanagerPatch(ApiModel):
    name: str | None = Field(default=None, max_length=128)
    api_endpoint: str | None = Field(default=None, max_length=300)
    credential_ref: str | None = Field(default=None, max_length=128)
    status: str | None = Field(default=None, max_length=32)


class RotateTokenRequest(ApiModel):
    overlap_seconds: int = Field(ge=0, le=3600)
    reason: str = Field(min_length=1, max_length=200)


class RotateTokenResult(ApiModel):
    token_once: str
    expires_old_at: datetime | None
    version: int
    config_epoch: int


class ConfigTemplateModel(ApiModel):
    yaml_template: str
    required_refs: list[str]
    warnings: list[str]


class PrometheusBindingWrite(ApiModel):
    prom_ids: list[UUID] = Field(max_length=20)


class AlertmanagerBindingWrite(ApiModel):
    am_ids: list[UUID] = Field(max_length=1)


class PromBindingResult(ApiModel):
    prom_id: UUID
    am_ids: list[UUID]


class TestReceiptWrite(ApiModel):
    expected_epoch: int = Field(ge=1)
    prom_id: UUID


class TestReceiptAccepted(ApiModel):
    receipt_id: UUID
    status: str
    marker_once: str


class TestReceiptModel(ApiModel):
    id: UUID
    prom_id: UUID | None
    config_epoch: int
    status: str
    created_at: datetime
    received_at: datetime | None


class TestReceiptPage(ApiModel):
    items: list[TestReceiptModel]


class WebhookAccepted(ApiModel):
    batch_id: UUID
    accepted_count: int
    truncated_count: int


class RawReplayResult(ApiModel):
    id: UUID
    batch_id: UUID
    bucket: str
    received_at: datetime
    attempts: int
