export interface ModuleRoute {
  path: string;
  name: string;
  title: string;
}

export const moduleRoutes: readonly ModuleRoute[] = [
  { path: "/dashboard", name: "dashboard", title: "工作台" },
  { path: "/resources", name: "resources", title: "资源监控" },
  { path: "/alerts", name: "alerts", title: "告警中心" },
  { path: "/topology", name: "topology", title: "应用拓扑" },
  { path: "/inbox", name: "inbox", title: "消息中心" },
  { path: "/reports", name: "reports", title: "报表复盘" },
  { path: "/settings/integrations", name: "settings-integrations", title: "接入" },
  { path: "/settings/resources", name: "settings-resources", title: "资源分组" },
  { path: "/settings/rules", name: "settings-rules", title: "规则" },
  { path: "/settings/releases", name: "settings-releases", title: "发布记录" },
  { path: "/settings/maintenance", name: "settings-maintenance", title: "维护窗口" },
  { path: "/settings/users", name: "settings-users", title: "用户" },
  { path: "/settings/roles", name: "settings-roles", title: "角色" },
  { path: "/settings/oncall", name: "settings-oncall", title: "值班" },
  { path: "/settings/channels", name: "settings-channels", title: "渠道" },
  { path: "/settings/notifications", name: "settings-notifications", title: "通知策略" },
  { path: "/settings/system", name: "settings-system", title: "系统配置" },
  { path: "/settings/health", name: "settings-health", title: "运行状态" },
  { path: "/settings/audit", name: "settings-audit", title: "操作审计" },
];
