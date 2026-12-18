from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class InboxItem(ApiModel):
    id: UUID
    scope_id: UUID
    event_id: UUID
    subject: str
    created_at: datetime
    read_at: datetime | None


class InboxPage(ApiModel):
    items: list[InboxItem]
    total: int
    page: int
    page_size: int
    unread_count: int
    as_of: datetime


class MarkRead(ApiModel):
    read: Literal[True]


class ReadReceipt(ApiModel):
    id: UUID
    read_at: datetime


class NotificationJob(ApiModel):
    id: UUID
    scope_id: UUID
    event_id: UUID
    channel_kind: str
    status: str
    attempt_count: int
    version: int
    simulated: bool
    last_error: str | None


class NotificationPage(ApiModel):
    items: list[NotificationJob]
    total: int
    page: int
    page_size: int


class Retry(ApiModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00]+$")


class Reconcile(Retry):
    outcome: Literal["SIMULATED", "FAILED"]
    evidence_ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")


class Preflight(ApiModel):
    scope_id: UUID


class PolicyDraft(ApiModel):
    version: int
    delivery_enabled: Literal[False]


class CheckResult(ApiModel):
    version: int
    current: bool
    issues: list[str]
    routes: dict[str, list[str]]
    delivery_enabled: Literal[False]


Kind = Literal["WECOM", "SMS", "EMAIL"]
Reference = Annotated[str, Field(pattern=r"^secret://[a-z0-9][a-z0-9_-]{0,79}$")]
Role = Literal["FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER"]


class ContactInput(ApiModel):
    scope_id: UUID
    user_id: UUID
    enabled: bool
    roles: list[Role] = Field(max_length=4)
    endpoint_refs: dict[Kind, Reference]


class ContactInfo(ContactInput):
    config_epoch: int


class ChannelInput(ApiModel):
    kind: Kind
    enabled: bool
    credential_ref: Reference
    endpoint_ref: Reference


class ChannelInfo(ChannelInput):
    config_epoch: int
    verified_epoch: int | None


class ContactsPage(ApiModel):
    items: list[ContactInfo]
    total: int
    page: int
    page_size: int
