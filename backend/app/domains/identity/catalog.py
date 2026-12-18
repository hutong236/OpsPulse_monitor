"""权限目录与五个系统角色。矩阵来自 FRS §3。DD-02 与 DD-06 仍是 Proposed。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid5

NAMESPACE = UUID("c0a4e2b6-7d18-4a5e-9f30-6b1d8c2e4a70")


def stable_id(kind: str, code: str) -> UUID:
    return uuid5(NAMESPACE, f"{kind}:{code}")


@dataclass(frozen=True)
class PermissionDef:
    code: str
    name: str
    binding: str

    @property
    def id(self) -> UUID:
        return stable_id("permission", self.code)


@dataclass(frozen=True)
class RoleDef:
    code: str
    name: str
    permissions: tuple[str, ...]

    @property
    def id(self) -> UUID:
        return stable_id("role", self.code)


QUARANTINE_SCOPE_ID = stable_id("scope", "quarantine")

PERMISSIONS: tuple[PermissionDef, ...] = (
    PermissionDef("dashboard.read", "查看工作台", "SCOPED"),
    PermissionDef("resource.read", "查看资源", "SCOPED"),
    PermissionDef("alert.read", "查看告警", "SCOPED"),
    PermissionDef("topology.read", "查看拓扑", "SCOPED"),
    PermissionDef("report.read", "查看报表", "SCOPED"),
    PermissionDef("alert.claim", "认领告警", "SCOPED"),
    PermissionDef("alert.recover", "登记恢复", "SCOPED"),
    PermissionDef("alert.close", "关闭告警", "SCOPED"),
    PermissionDef("alert.note", "备注告警", "SCOPED"),
    PermissionDef("alert.manual", "人工登记告警", "SCOPED"),
    PermissionDef("alert.assign", "派单", "SCOPED"),
    PermissionDef("alert.handover", "交接", "SCOPED"),
    PermissionDef("inbox.read", "查看本人消息", "SCOPED"),
    PermissionDef("inbox.mark_read", "标记本人消息已读", "SCOPED"),
    PermissionDef("integration.manage", "管理接入", "SCOPED"),
    PermissionDef("resource.manage", "管理资源", "SCOPED"),
    PermissionDef("rule.manage", "管理规则", "SCOPED"),
    PermissionDef("rule.promql", "高级 PromQL", "SCOPED"),
    PermissionDef("release.manage", "管理发布", "SCOPED"),
    PermissionDef("topology.manage", "管理拓扑", "SCOPED"),
    PermissionDef("maintenance.manage", "管理维护窗口", "SCOPED"),
    PermissionDef("contact.manage", "管理联系人与值班组", "SCOPED"),
    PermissionDef("policy.manage", "管理通知策略", "SCOPED"),
    PermissionDef("notification.retry", "重试通知", "SCOPED"),
    PermissionDef("notification.reconcile", "对账通知", "SCOPED"),
    PermissionDef("source.check", "复核来源状态", "SCOPED"),
    PermissionDef("audit.read", "查看授权范围审计", "SCOPED"),
    PermissionDef("channel.manage", "管理全局渠道", "GLOBAL"),
    PermissionDef("user.manage", "管理用户", "GLOBAL"),
    PermissionDef("role.manage", "管理角色与范围", "GLOBAL"),
    PermissionDef("settings.manage", "管理系统配置", "GLOBAL"),
    PermissionDef("health.read", "查看平台运行状态", "GLOBAL"),
    PermissionDef("job.replay", "重放死信", "GLOBAL"),
    PermissionDef("raw.read", "查看原始投递", "GLOBAL"),
    PermissionDef("raw.unbound.read", "查看未绑定原始告警", "GLOBAL"),
    PermissionDef("unbound.bind", "绑定未归属告警", "GLOBAL"),
    PermissionDef("webhook.ingest", "接收 Alertmanager Webhook", "GLOBAL"),
)

DUTY_PERMISSIONS: tuple[str, ...] = (
    "dashboard.read",
    "resource.read",
    "alert.read",
    "topology.read",
    "report.read",
    "alert.claim",
    "alert.recover",
    "alert.close",
    "alert.note",
    "alert.manual",
    "alert.assign",
    "alert.handover",
    "inbox.read",
    "inbox.mark_read",
)

MANAGER_PERMISSIONS: tuple[str, ...] = (
    "dashboard.read",
    "resource.read",
    "alert.read",
    "topology.read",
    "report.read",
    "inbox.read",
    "inbox.mark_read",
    "audit.read",
)

AUDITOR_PERMISSIONS: tuple[str, ...] = ("audit.read",)

ADMIN_PERMISSIONS: tuple[str, ...] = DUTY_PERMISSIONS + (
    "integration.manage",
    "resource.manage",
    "rule.manage",
    "rule.promql",
    "release.manage",
    "topology.manage",
    "maintenance.manage",
    "contact.manage",
    "policy.manage",
    "notification.retry",
    "notification.reconcile",
    "source.check",
    "audit.read",
    "channel.manage",
    "user.manage",
    "role.manage",
    "settings.manage",
    "health.read",
    "job.replay",
    "raw.read",
    "raw.unbound.read",
    "unbound.bind",
)

SYSTEM_ROLES: tuple[RoleDef, ...] = (
    RoleDef("duty", "值班员", DUTY_PERMISSIONS),
    RoleDef("owner", "应用负责人", DUTY_PERMISSIONS),
    RoleDef("admin", "监控管理员", ADMIN_PERMISSIONS),
    RoleDef("manager", "管理层", MANAGER_PERMISSIONS),
    RoleDef("auditor", "审计员", AUDITOR_PERMISSIONS),
)

_BY_CODE = {item.code: item for item in PERMISSIONS}
if len(_BY_CODE) != len(PERMISSIONS):
    raise RuntimeError("权限代码重复")
for _role in SYSTEM_ROLES:
    _missing = [code for code in _role.permissions if code not in _BY_CODE]
    if _missing:
        raise RuntimeError(f"{_role.code} 引用未知权限 {_missing}")

PERMISSION_BY_CODE = _BY_CODE
SYSTEM_ROLE_CODES = frozenset(role.code for role in SYSTEM_ROLES)
