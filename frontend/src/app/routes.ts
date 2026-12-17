export type RouteAccess = "any-scope" | "global";

export interface ModuleRoute {
  path: string;
  name: string;
  title: string;
  permission: string;
  access: RouteAccess;
}

function scoped(path: string, name: string, title: string, permission: string): ModuleRoute {
  return { path, name, title, permission, access: "any-scope" };
}

function global(path: string, name: string, title: string, permission: string): ModuleRoute {
  return { path, name, title, permission, access: "global" };
}

export const moduleRoutes: readonly ModuleRoute[] = [
  scoped("/dashboard", "dashboard", "工作台", "dashboard.read"),
  scoped("/resources", "resources", "资源监控", "resource.read"),
  scoped("/alerts", "alerts", "告警中心", "alert.read"),
  scoped("/topology", "topology", "应用拓扑", "topology.read"),
  scoped("/inbox", "inbox", "消息中心", "inbox.read"),
  scoped("/reports", "reports", "报表复盘", "report.read"),
  scoped("/settings/integrations", "settings-integrations", "接入", "integration.manage"),
  scoped("/settings/resources", "settings-resources", "资源分组", "resource.manage"),
  scoped("/settings/rules", "settings-rules", "规则", "rule.manage"),
  scoped("/settings/releases", "settings-releases", "发布记录", "release.manage"),
  scoped("/settings/maintenance", "settings-maintenance", "维护窗口", "maintenance.manage"),
  global("/settings/users", "settings-users", "用户", "user.manage"),
  global("/settings/roles", "settings-roles", "角色", "role.manage"),
  scoped("/settings/oncall", "settings-oncall", "值班", "contact.manage"),
  global("/settings/channels", "settings-channels", "渠道", "channel.manage"),
  scoped("/settings/notifications", "settings-notifications", "通知策略", "policy.manage"),
  global("/settings/system", "settings-system", "系统配置", "settings.manage"),
  global("/settings/health", "settings-health", "运行状态", "health.read"),
  scoped("/settings/audit", "settings-audit", "操作审计", "audit.read"),
];
