import {
  createRouter,
  createWebHistory,
  type RouteRecordRaw,
  type Router,
  type RouterHistory,
} from "vue-router";

import ConfigView from "../domains/notifications/ConfigView.vue";
import InboxView from "../domains/notifications/InboxView.vue";
import AuditView from "../domains/admin/AuditView.vue";
import HealthView from "../domains/admin/HealthView.vue";
import RolesView from "../domains/admin/RolesView.vue";
import SystemSettingsView from "../domains/admin/SystemSettingsView.vue";
import UsersView from "../domains/admin/UsersView.vue";
import DashboardView from "../domains/dashboard/DashboardView.vue";
import MaintenanceView from "../domains/maintenance/MaintenanceView.vue";
import ReportsView from "../domains/reports/ReportsView.vue";
import TopologyView from "../domains/topology/TopologyView.vue";
import AlertDetailView from "../domains/alerts/AlertDetailView.vue";
import AlertsView from "../domains/alerts/AlertsView.vue";
import IntegrationsView from "../domains/integrations/IntegrationsView.vue";
import ResourcesView from "../domains/resources/ResourcesView.vue";
import ResourceGroupView from "../domains/resources/ResourceGroupView.vue";
import RulesView from "../domains/rules/RulesView.vue";
import type { SessionState } from "../stores/session";
import ForbiddenView from "../views/ForbiddenView.vue";
import LoginView from "../views/LoginView.vue";
import ModulePlaceholderView from "../views/ModulePlaceholderView.vue";
import NotFoundView from "../views/NotFoundView.vue";
import ShellView from "../views/ShellView.vue";
import UnauthenticatedView from "../views/UnauthenticatedView.vue";
import { decideAccess, safeInternalPath } from "./guards";
import { landingPath } from "./navigation";
import { moduleRoutes } from "./routes";

const deliveredViews = {
  dashboard: DashboardView,
  reports: ReportsView,
  "settings-health": HealthView,
  topology: TopologyView,
  inbox: InboxView,
  "settings-channels": ConfigView,
  "settings-oncall": ConfigView,
  "settings-notifications": ConfigView,
  "settings-users": UsersView,
  "settings-roles": RolesView,
  "settings-audit": AuditView,
  "settings-system": SystemSettingsView,
  "settings-maintenance": MaintenanceView,
  "settings-integrations": IntegrationsView,
  resources: ResourcesView,
  "settings-resources": ResourceGroupView,
  alerts: AlertsView,
  "settings-rules": RulesView,
} as const;

export function createAppRouter(options: {
  history?: RouterHistory;
  getSession: () => SessionState;
  routes?: readonly RouteRecordRaw[];
}): Router {
  const records: RouteRecordRaw[] = [
    { path: "/", name: "shell", component: ShellView },
    { path: "/login", name: "login", component: LoginView },
    ...moduleRoutes.map((route): RouteRecordRaw => {
      const delivered = route.name in deliveredViews;
      // 告警详情以抽屉呈现（PRD §11）：作为 /alerts 的子路由，列表保持在下层。
      const children =
        route.name === "alerts"
          ? [
              {
                path: ":eventId",
                name: "alert-detail",
                component: AlertDetailView,
                meta: {
                  requiresAuth: true,
                  title: "告警详情",
                  delivered: true,
                  permission: "alert.read",
                  access: "any-scope",
                },
              },
            ]
          : undefined;
      return {
        path: route.path,
        name: route.name,
        component: delivered
          ? deliveredViews[route.name as keyof typeof deliveredViews]
          : ModulePlaceholderView,
        meta: {
          requiresAuth: true,
          title: route.title,
          delivered,
          permission: route.permission,
          access: route.access,
        },
        ...(children ? { children } : {}),
      };
    }),
    ...(options.routes ?? []),
    { path: "/unauthenticated", name: "unauthenticated", component: UnauthenticatedView },
    { path: "/forbidden", name: "forbidden", component: ForbiddenView },
    { path: "/:pathMatch(.*)*", name: "not-found", component: NotFoundView },
  ];
  const router = createRouter({
    history: options.history ?? createWebHistory(),
    routes: records,
  });

  router.beforeEach((to) => {
    const session = options.getSession();
    if (to.name === "login") {
      if (session.status !== "authenticated") return true;
      const requested = safeInternalPath(to.query.return_to);
      return landingPath(session, requested);
    }
    if (to.name === "unauthenticated" || to.name === "forbidden" || to.name === "not-found") {
      return true;
    }
    const permission = typeof to.meta.permission === "string" ? to.meta.permission : undefined;
    const scope = typeof to.meta.scope === "string" ? to.meta.scope : undefined;
    const access = to.meta.access === "global" || to.meta.access === "any-scope" ? to.meta.access : undefined;
    const decision = decideAccess(
      {
        requiresAuth: to.meta.requiresAuth === true,
        permission,
        scope,
        access,
      },
      session,
    );
    if (decision.kind === "allow") return true;
    if (decision.kind === "unauthenticated") {
      const returnTo = safeInternalPath(to.fullPath);
      if (returnTo === null) return { name: "login" };
      return { name: "login", query: { return_to: returnTo } };
    }
    return { name: "forbidden" };
  });

  return router;
}
