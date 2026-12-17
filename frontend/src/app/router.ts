import {
  createRouter,
  createWebHistory,
  type RouteRecordRaw,
  type Router,
  type RouterHistory,
} from "vue-router";

import type { SessionState } from "../stores/session";
import ForbiddenView from "../views/ForbiddenView.vue";
import ModulePlaceholderView from "../views/ModulePlaceholderView.vue";
import NotFoundView from "../views/NotFoundView.vue";
import ShellView from "../views/ShellView.vue";
import UnauthenticatedView from "../views/UnauthenticatedView.vue";
import { decideAccess, safeInternalPath } from "./guards";
import { moduleRoutes } from "./routes";

export function createAppRouter(options: {
  history?: RouterHistory;
  getSession: () => SessionState;
  routes?: readonly RouteRecordRaw[];
}): Router {
  const records: RouteRecordRaw[] = [
    { path: "/", name: "shell", component: ShellView },
    ...moduleRoutes.map(
      (route): RouteRecordRaw => ({
        path: route.path,
        name: route.name,
        component: ModulePlaceholderView,
        meta: { requiresAuth: true, title: route.title, delivered: false },
      }),
    ),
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
    if (to.name === "unauthenticated" || to.name === "forbidden" || to.name === "not-found") {
      return true;
    }
    const permission = typeof to.meta.permission === "string" ? to.meta.permission : undefined;
    const scope = typeof to.meta.scope === "string" ? to.meta.scope : undefined;
    const decision = decideAccess(
      {
        requiresAuth: to.meta.requiresAuth === true,
        permission,
        scope,
      },
      options.getSession(),
    );
    if (decision.kind === "allow") return true;
    if (decision.kind === "unauthenticated") {
      const returnTo = safeInternalPath(to.fullPath);
      if (returnTo === null) return { name: "unauthenticated" };
      return { name: "unauthenticated", query: { return_to: returnTo } };
    }
    return { name: "forbidden" };
  });

  return router;
}
