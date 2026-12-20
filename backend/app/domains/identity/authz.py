"""成对授权。全局权限不能补成某个 scope 上的对象权限。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

_REDACTED = {"password", "password_hash", "token", "csrf", "csrf_token", "secret"}


@dataclass(frozen=True)
class BusinessScopeRef:
    id: UUID
    code: str
    name: str


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    username: str
    display_name: str
    enabled: bool
    auth_epoch: int
    version: int
    role_ids: tuple[UUID, ...]
    role_codes: tuple[str, ...]
    grant_pairs: frozenset[tuple[str, UUID]]
    global_permissions: frozenset[str]
    held_permission_codes: frozenset[str]
    landing_route: str
    business_scopes: tuple[BusinessScopeRef, ...] = ()


def allows(principal: Principal, permission: str, scope_id: UUID | None = None) -> bool:
    if scope_id is None:
        return permission in principal.global_permissions
    return (permission, scope_id) in principal.grant_pairs


def landing_route(
    role_codes: set[str],
    pairs: set[tuple[str, UUID]],
    global_permissions: set[str],
) -> str:
    if role_codes == {"auditor"}:
        return "/settings/audit"
    if any(permission == "dashboard.read" for permission, _scope in pairs):
        return "/dashboard"
    if "user.manage" in global_permissions or "role.manage" in global_permissions:
        return "/settings/users"
    if any(permission == "audit.read" for permission, _scope in pairs):
        return "/settings/audit"
    return "/dashboard"


def audit_separation_violated(permission_sets: list[set[str]]) -> bool:
    audit_only = False
    other = False
    for permissions in permission_sets:
        if permissions and permissions <= {"audit.read"}:
            audit_only = True
        else:
            other = True
    return audit_only and other


def redact_document(document: dict[str, Any] | None) -> dict[str, Any] | None:
    if document is None:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in document.items():
        if key in _REDACTED:
            continue
        cleaned[key] = value
    return cleaned
