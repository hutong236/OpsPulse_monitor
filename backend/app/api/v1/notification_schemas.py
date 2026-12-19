from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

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
    # TEST 测试任务（stage='TEST'）event_id 为 NULL（0020），可空对齐。
    event_id: UUID | None = None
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


Kind = Literal["WECOM", "SMS", "EMAIL", "FEISHU"]
# 掩码回写：GET 返回 ****尾4位；PUT 收到掩码形态时由服务层替换为已存原文（防覆盖）。
# 掩码分支只用于渠道输入；contacts 引用走严格 SecretRef（无掩码回写路径，防止字面掩码落库）。
_MASKED = r"|\*\*\*\*[^*]{0,120}"
SecretRef = Annotated[str, Field(pattern=r"^secret://[a-z0-9][a-z0-9_-]{0,79}$")]
Reference = Annotated[str, Field(pattern=r"^(secret://[a-z0-9][a-z0-9_-]{0,79}" + _MASKED + r")$")]
# FEISHU 的 endpoint_ref 是内嵌 token 的自定义机器人 webhook；其余渠道沿用 secret:// 引用。
EndpointRef = Annotated[
    str,
    Field(
        pattern=(
            r"^(secret://[a-z0-9][a-z0-9_-]{0,79}"
            r"|https://open\.feishu\.cn/open-apis/bot/v2/hook/[0-9a-f][0-9a-f-]{35}"
            + _MASKED
            + r")$"
        )
    ),
]
Role = Literal["FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER"]


class ContactInput(ApiModel):
    scope_id: UUID
    user_id: UUID
    enabled: bool
    roles: list[Role] = Field(max_length=4)
    endpoint_refs: dict[Kind, SecretRef]


class ContactInfo(ContactInput):
    config_epoch: int


class ChannelInput(ApiModel):
    kind: Kind
    enabled: bool
    credential_ref: Reference
    endpoint_ref: EndpointRef


class ChannelInfo(ApiModel):
    """渠道输出：引用为掩码（设计 02 credential_ref_masked），不套输入 pattern。"""

    kind: Kind
    enabled: bool
    credential_ref: str | None = None
    endpoint_ref: str | None = None
    config_epoch: int
    verified_epoch: int | None = None


class ChannelTestInput(ApiModel):
    """测试发送：显式联系人与渠道 epoch 前置（设计 02：标TEST，独立任务）。"""

    expected_epoch: int = Field(ge=0)
    test_contact_id: UUID


class ChannelTestAccepted(ApiModel):
    job_id: UUID


class ContactsPage(ApiModel):
    items: list[ContactInfo]
    total: int
    page: int
    page_size: int


class WindowMatchers(ApiModel):
    resource_id: UUID | None = None
    severity: Literal["P1", "P2", "P3", "P4"] | None = None
    all_scope: bool = False


class WindowInput(ApiModel):
    scope_id: UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    matchers: WindowMatchers
    enabled: bool = True


class WindowPatch(ApiModel):
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    matchers: WindowMatchers | None = None
    enabled: bool | None = None


class WindowInfo(WindowInput):
    id: UUID
    version: int


class WindowsPage(ApiModel):
    items: list[WindowInfo]
    total: int
    page: int
    page_size: int


class PreviewStage(ApiModel):
    stage: str
    interval_key: str
    due_at: datetime
    recorded_at: datetime
    channels: list[str]
    muted: bool
    roles: dict[str, list[str]]


class StagePreview(ApiModel):
    event_id: UUID
    scope_id: UUID
    as_of: datetime
    muted: bool
    eligible: list[str]
    stages: list[PreviewStage]
    delivery_enabled: Literal[False]
    gaps: bool


class NotificationPolicyCreated(ApiModel):
    policy_id: UUID
    number: int
    enabled: bool


class StageRoutes(ApiModel):
    initial: dict[str, list[str]] | None = None
    escalation: dict[str, dict[str, list[str]]] | None = None


class NotificationPolicyDraft(ApiModel):
    scope_id: UUID | None = None
    stage_routes: StageRoutes
    recovery_enabled: bool = True


class NotificationPolicyValidate(ApiModel):
    policy_id: UUID
    issues: list[str]
    conflicts: list[UUID]
    current: bool
    can_enable: bool


class NotificationPolicyState(ApiModel):
    id: UUID
    scope_id: UUID | None
    enabled: bool
    version: int
    created_at: datetime
    active_version_id: UUID | None = None
    active_number: int | None = None
    stage_routes: StageRoutes | None = None
    recovery_enabled: bool | None = None
    content_hash: str | None = None
    latest_number: int | None = None
    latest_stage_routes: StageRoutes | None = None
    latest_recovery_enabled: bool | None = None
    latest_content_hash: str | None = None
