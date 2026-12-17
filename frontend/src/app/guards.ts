import type { SessionState } from "../stores/session";

export interface AccessRequest {
  requiresAuth: boolean;
  permission?: string;
  scope?: string;
}

export type AccessDecision = { kind: "allow" } | { kind: "unauthenticated" } | { kind: "forbidden" };

export function decideAccess(request: AccessRequest, session: SessionState): AccessDecision {
  const needsIdentity = request.requiresAuth || Boolean(request.permission);
  if (!needsIdentity) return { kind: "allow" };
  if (session.status !== "authenticated") return { kind: "unauthenticated" };
  if (request.permission) {
    const matched = session.grants.some((grant) => {
      if (grant.permission !== request.permission) return false;
      if (request.scope !== undefined && grant.scope !== request.scope) return false;
      return true;
    });
    if (!matched) return { kind: "forbidden" };
  }
  return { kind: "allow" };
}

export function safeInternalPath(value: unknown): string | null {
  if (typeof value !== "string") return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  if (value.includes("\\") || value.includes("://") || /[\r\n]/.test(value)) return null;
  return value;
}
