import { decideAccess, safeInternalPath } from "./guards";
import { moduleRoutes, type ModuleRoute } from "./routes";
import type { SessionState } from "../stores/session";

export function canSeeRoute(session: SessionState, route: ModuleRoute): boolean {
  if (session.status !== "authenticated") return true;
  return (
    decideAccess(
      { requiresAuth: true, permission: route.permission, access: route.access },
      session,
    ).kind === "allow"
  );
}

export function visibleModuleRoutes(session: SessionState): readonly ModuleRoute[] {
  return moduleRoutes.filter((route) => canSeeRoute(session, route));
}

export function routeByPath(path: string): ModuleRoute | undefined {
  const pathname = path.split("?")[0] ?? path;
  return moduleRoutes.find((route) => route.path === pathname);
}

export function canOpenPath(session: SessionState, path: string): boolean {
  const route = routeByPath(path);
  if (!route) return safeInternalPath(path) !== null;
  return canSeeRoute(session, route);
}

export function landingPath(session: SessionState, requested: string | null): string {
  if (session.status !== "authenticated") return "/login";
  if (requested && canOpenPath(session, requested)) return requested;
  const landing = session.landingRoute;
  if (landing && safeInternalPath(landing) && canOpenPath(session, landing)) return landing;
  const visible = visibleModuleRoutes(session);
  return visible[0]?.path ?? "/";
}
