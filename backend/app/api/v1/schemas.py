"""身份接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel


class ErrorBody(ApiModel):
    code: str
    message: str
    request_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class GrantModel(ApiModel):
    permission: str
    scope_id: UUID


class BusinessScopeModel(ApiModel):
    id: UUID
    code: str
    name: str


class PrincipalModel(ApiModel):
    user_id: UUID
    display_name: str
    role_codes: list[str]
    grants: list[GrantModel]
    business_scopes: list[BusinessScopeModel]
    global_permissions: list[str]
    landing_route: str
    auth_epoch: int
    csrf_token: str


class CsrfModel(ApiModel):
    csrf_token: str


class LoginBody(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    csrf_token: str | None = None


class UserModel(ApiModel):
    id: UUID
    username: str
    display_name: str
    enabled: bool
    version: int
    role_ids: list[UUID]


class UserCreate(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)
    role_ids: list[UUID] = Field(default_factory=list)


class UserPatch(ApiModel):
    display_name: str | None = None
    enabled: bool | None = None


class RoleAssignment(ApiModel):
    role_ids: list[UUID]


class DisableBody(ApiModel):
    reason: str = Field(min_length=1, max_length=500)


class PasswordBody(ApiModel):
    password: str = Field(min_length=1, max_length=128)


class RoleModel(ApiModel):
    id: UUID
    code: str
    name: str
    system: bool
    permission_codes: list[str]
    scope_ids: list[UUID]
    version: int


class RoleCreate(ApiModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    permission_codes: list[str]
    scope_ids: list[UUID] = Field(default_factory=list)


class RolePatch(ApiModel):
    name: str | None = None
    permission_codes: list[str] | None = None


class ScopeAssignment(ApiModel):
    scope_ids: list[UUID]


class ScopeModel(ApiModel):
    id: UUID
    code: str
    name: str
    kind: str
    enabled: bool
    version: int


class ScopeCreate(ApiModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)


class ScopePatch(ApiModel):
    name: str | None = None
    enabled: bool | None = None


class AuditModel(ApiModel):
    id: UUID
    actor_display: str | None
    actor_type: str
    action: str
    object_type: str
    object_id: UUID | None
    scope_id: UUID | None
    result: str
    request_id: UUID
    occurred_at: datetime
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class UserPage(ApiModel):
    items: list[UserModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class RolePage(ApiModel):
    items: list[RoleModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class ScopePage(ApiModel):
    items: list[ScopeModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str


class AuditPage(ApiModel):
    items: list[AuditModel]
    total: int
    page: int
    page_size: int
    as_of: datetime
    business_timezone: str
