import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { visibleModuleRoutes } from "../src/app/navigation";
import RolesView from "../src/domains/admin/RolesView.vue";
import UsersView from "../src/domains/admin/UsersView.vue";
import { createRemoteSessionSource, useSessionStore, type SessionState } from "../src/stores/session";
import LoginView from "../src/views/LoginView.vue";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";

function authenticated(partial: Omit<Extract<SessionState, { status: "authenticated" }>, "status" | "subject">): SessionState {
  return { status: "authenticated", subject: "synthetic-user", ...partial };
}

describe("role menus", () => {
  it("shows each of the five roles only the permissions it holds", () => {
    const duty = authenticated({
      roleCodes: ["duty"],
      grants: [
        { permission: "dashboard.read", scope: "scope-a" },
        { permission: "alert.read", scope: "scope-a" },
      ],
      globalPermissions: [],
    });
    const owner = authenticated({
      roleCodes: ["owner"],
      grants: [{ permission: "resource.read", scope: "scope-a" }],
      globalPermissions: [],
    });
    const manager = authenticated({
      roleCodes: ["manager"],
      grants: [
        { permission: "report.read", scope: "scope-a" },
        { permission: "audit.read", scope: "scope-a" },
      ],
      globalPermissions: [],
    });
    const auditor = authenticated({
      roleCodes: ["auditor"],
      grants: [{ permission: "audit.read", scope: "scope-a" }],
      globalPermissions: [],
      landingRoute: "/settings/audit",
    });
    const admin = authenticated({
      roleCodes: ["admin"],
      grants: [{ permission: "dashboard.read", scope: "scope-a" }],
      globalPermissions: ["user.manage", "role.manage"],
    });

    expect(visibleModuleRoutes(duty).map((route) => route.path)).toEqual(["/dashboard", "/alerts"]);
    expect(visibleModuleRoutes(owner).map((route) => route.path)).toEqual(["/resources"]);
    expect(visibleModuleRoutes(manager).map((route) => route.path)).toEqual([
      "/reports",
      "/settings/audit",
    ]);
    expect(visibleModuleRoutes(auditor).some((route) => route.path === "/dashboard")).toBe(false);
    expect(visibleModuleRoutes(auditor).map((route) => route.path)).toEqual(["/settings/audit"]);
    expect(visibleModuleRoutes(admin).map((route) => route.path)).toEqual([
      "/dashboard",
      "/settings/users",
      "/settings/roles",
    ]);
  });
});

describe("login and session", () => {
  it("loads an anonymous session when the server returns 401", async () => {
    const client = createApiClient({
      fetchImpl: vi.fn(async () =>
        new Response(
          JSON.stringify({
            code: "AUTH_REQUIRED",
            message: "需要身份认证",
            request_id: REQUEST_ID,
            details: {},
          }),
          { status: 401, headers: { "X-Request-ID": REQUEST_ID } },
        ),
      ),
    });
    await expect(createRemoteSessionSource(client).load()).resolves.toEqual({ status: "anonymous" });
  });

  it("submits the real login request and follows the landing route", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/csrf")) {
        return new Response(JSON.stringify({ csrf_token: "csrf-1" }), { status: 200 });
      }
      expect(url).toContain("/api/v1/auth/login");
      expect(init?.credentials).toBe("same-origin");
      expect(new Headers(init?.headers).get("X-CSRF-Token")).toBe("csrf-1");
      expect(String(init?.body)).not.toContain("localStorage");
      return new Response(
        JSON.stringify({
          user_id: "00000000-0000-4000-8000-000000000001",
          display_name: "测试管理员",
          role_codes: ["auditor"],
          grants: [{ permission: "audit.read", scope_id: "00000000-0000-4000-8000-0000000000aa" }],
          global_permissions: [],
          landing_route: "/settings/audit",
          auth_epoch: 1,
          csrf_token: "csrf-2",
        }),
        { status: 200 },
      );
    });
    const api = createApiClient({ fetchImpl });
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    const wrapper = mount(LoginView, { global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } } });
    await flushPromises();
    await wrapper.get("input[name='username']").setValue("audit.only");
    await wrapper.get("input[name='password']").setValue("Horse-Battery-9");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(session.snapshot.status).toBe("authenticated");
    if (session.snapshot.status === "authenticated") {
      expect(session.snapshot.subject).toBe("测试管理员");
      expect(session.snapshot.csrfToken).toBe("csrf-2");
    }
    expect(router.currentRoute.value.path).toBe("/settings/audit");
    expect(window.localStorage.length).toBe(0);
  });

  it("redirects to login when a protected call returns 401", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.apply(
      authenticated({
        grants: [{ permission: "user.manage", scope: "ignored" }],
        globalPermissions: ["user.manage"],
      }),
    );
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    const api = createApiClient({
      fetchImpl: vi.fn(async () =>
        new Response(
          JSON.stringify({
            code: "AUTH_REQUIRED",
            message: "需要身份认证",
            request_id: REQUEST_ID,
            details: {},
          }),
          { status: 401, headers: { "X-Request-ID": REQUEST_ID } },
        ),
      ),
      onUnauthenticated: () => {
        session.clear();
        void router.replace({ name: "login", query: { return_to: "/settings/users" } });
      },
    });
    await router.push("/settings/users");
    mount(UsersView, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();

    expect(router.currentRoute.value.name).toBe("login");
    expect(session.snapshot.status).toBe("anonymous");
  });
});

describe("admin failures", () => {
  it("shows forbidden and conflict without clearing the form", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const responses = [
      new Response(
        JSON.stringify({
          code: "FORBIDDEN",
          message: "没有权限执行该操作",
          request_id: REQUEST_ID,
          details: {},
        }),
        { status: 403, headers: { "X-Request-ID": REQUEST_ID } },
      ),
    ];
    const api = createApiClient({
      fetchImpl: vi.fn(async () => responses.shift() ?? new Response("", { status: 500 })),
    });
    const forbidden = mount(UsersView, {
      global: { plugins: [pinia], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    expect(forbidden.text()).toContain("没有权限执行该操作");
    expect(forbidden.find("form").exists()).toBe(false);

    const conflictApi = createApiClient({
      fetchImpl: vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        if (init?.method === "POST") {
          return new Response(
            JSON.stringify({
              code: "VERSION_CONFLICT",
              message: "用户已更新",
              request_id: REQUEST_ID,
              details: { current_version: 4 },
            }),
            { status: 409, headers: { "X-Request-ID": REQUEST_ID } },
          );
        }
        return new Response(
          JSON.stringify({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-17T00:00:00Z",
            business_timezone: "Asia/Shanghai",
          }),
          { status: 200 },
        );
      }),
    });
    const conflict = mount(UsersView, {
      global: { plugins: [createPinia()], provide: { [apiClientKey as symbol]: conflictApi } },
    });
    await flushPromises();
    await conflict.get("input[name='username']").setValue("keep.me");
    await conflict.get("input[name='display_name']").setValue("保留");
    await conflict.get("input[name='password']").setValue("Horse-Battery-9");
    await conflict.get("form").trigger("submit");
    await flushPromises();

    expect(conflict.text()).toContain("用户已更新");
    expect(conflict.text()).toContain("4");
    expect((conflict.get("input[name='username']").element as HTMLInputElement).value).toBe("keep.me");
  });
});

describe("role scope editor", () => {
  it("prefills the selected role scopes and saves that same set", async () => {
    const roleId = "00000000-0000-4000-8000-0000000000aa";
    const scopeA = "00000000-0000-4000-8000-0000000000a1";
    const scopeB = "00000000-0000-4000-8000-0000000000b2";
    const saved: unknown[] = [];
    const api = createApiClient({
      fetchImpl: vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (init?.method === "PUT") {
          saved.push(JSON.parse(String(init.body)));
          return new Response(
            JSON.stringify({
              id: roleId,
              code: "duty",
              name: "值班员",
              system: true,
              permission_codes: ["alert.read"],
              scope_ids: [scopeA],
              version: 2,
            }),
            { status: 200 },
          );
        }
        if (url.includes("/admin/roles")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  id: roleId,
                  code: "duty",
                  name: "值班员",
                  system: true,
                  permission_codes: ["alert.read"],
                  scope_ids: [scopeA],
                  version: 1,
                },
              ],
              total: 1,
              page: 1,
              page_size: 20,
              as_of: "2026-12-17T00:00:00Z",
              business_timezone: "Asia/Shanghai",
            }),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify({
            items: [
              {
                id: scopeA,
                code: "scopea",
                name: "范围A",
                kind: "BUSINESS",
                enabled: true,
                version: 1,
              },
              {
                id: scopeB,
                code: "scopeb",
                name: "范围B",
                kind: "BUSINESS",
                enabled: true,
                version: 1,
              },
            ],
            total: 2,
            page: 1,
            page_size: 20,
            as_of: "2026-12-17T00:00:00Z",
            business_timezone: "Asia/Shanghai",
          }),
          { status: 200 },
        );
      }),
    });
    const wrapper = mount(RolesView, {
      global: { plugins: [createPinia()], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    await wrapper.get("select[name='role']").setValue(roleId);
    await flushPromises();

    const checked = wrapper
      .findAll("input[type='checkbox']")
      .filter((box) => (box.element as HTMLInputElement).checked)
      .map((box) => (box.element as HTMLInputElement).value);
    expect(checked).toEqual([scopeA]);

    await wrapper.findAll("form")[1]?.trigger("submit");
    await flushPromises();

    expect(saved).toEqual([{ scope_ids: [scopeA] }]);
  });
});
