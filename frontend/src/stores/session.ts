import { defineStore } from "pinia";
import { ref } from "vue";

import type { ApiClient } from "../api/client";
import { ApiError } from "../api/errors";
import type { components } from "../api/generated/openapi";

export type Principal = components["schemas"]["PrincipalModel"];

export type Grant = {
  permission: string;
  scope: string;
};

export type BusinessScope = {
  id: string;
  name: string;
  code: string;
};

export type SessionState =
  | { status: "anonymous" }
  | {
      status: "authenticated";
      subject: string;
      grants: readonly Grant[];
      businessScopes?: readonly BusinessScope[];
      userId?: string;
      roleCodes?: readonly string[];
      globalPermissions?: readonly string[];
      landingRoute?: string;
      authEpoch?: number;
      csrfToken?: string;
    };

export interface SessionSource {
  load(): Promise<SessionState>;
}

export const anonymousSessionSource: SessionSource = {
  async load() {
    return { status: "anonymous" };
  },
};

export function principalToSession(principal: Principal): SessionState {
  return {
    status: "authenticated",
    subject: principal.display_name,
    userId: principal.user_id,
    roleCodes: principal.role_codes,
    grants: principal.grants.map((grant) => ({
      permission: grant.permission,
      scope: grant.scope_id,
    })),
    // 旧后端响应可能缺少目录：安全降级为 undefined，展示层提示刷新
    businessScopes: (principal.business_scopes ?? []).map((item) => ({
      id: item.id,
      name: item.name,
      code: item.code,
    })),
    globalPermissions: principal.global_permissions,
    landingRoute: principal.landing_route,
    authEpoch: principal.auth_epoch,
    csrfToken: principal.csrf_token,
  };
}

export function createRemoteSessionSource(client: ApiClient): SessionSource {
  return {
    async load() {
      try {
        const principal = await client.request<Principal>("/api/v1/auth/me");
        return principalToSession(principal);
      } catch (error) {
        if (error instanceof ApiError && error.kind === "unauthenticated") {
          return { status: "anonymous" };
        }
        throw error;
      }
    },
  };
}

export const useSessionStore = defineStore("session", () => {
  const snapshot = ref<SessionState>({ status: "anonymous" });
  const ready = ref(false);

  async function load(source: SessionSource = anonymousSessionSource): Promise<void> {
    snapshot.value = await source.load();
    ready.value = true;
  }

  function apply(next: SessionState): void {
    snapshot.value = next;
    ready.value = true;
  }

  function clear(): void {
    snapshot.value = { status: "anonymous" };
    ready.value = true;
  }

  function csrfToken(): string | null {
    const current = snapshot.value;
    return current.status === "authenticated" ? (current.csrfToken ?? null) : null;
  }

  return { snapshot, ready, load, apply, clear, csrfToken };
});
