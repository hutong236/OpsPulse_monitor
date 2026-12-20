import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { visibleModuleRoutes } from "../src/app/navigation";
import App from "../src/App.vue";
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

describe("scope management", () => {
  const SCOPE_A = "00000000-0000-4000-8000-0000000000a1";
  const SCOPE_B = "00000000-0000-4000-8000-0000000000b2";

  interface ScopeItem {
    id: string;
    code: string;
    name: string;
    kind: string;
    enabled: boolean;
    version: number;
  }

  function json(body: unknown, status: number): Response {
    return new Response(JSON.stringify(body), { status });
  }

  function rolesPage() {
    return {
      items: [
        {
          id: "00000000-0000-4000-8000-0000000000aa",
          code: "duty",
          name: "值班员",
          system: true,
          permission_codes: ["alert.read"],
          scope_ids: [],
          version: 1,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      as_of: "2026-12-20T00:00:00Z",
      business_timezone: "Asia/Shanghai",
    };
  }

  function scopesPage(scopes: ScopeItem[]) {
    return {
      items: scopes,
      total: scopes.length,
      page: 1,
      page_size: 100,
      as_of: "2026-12-20T00:00:00Z",
      business_timezone: "Asia/Shanghai",
    };
  }

  interface PatchRecord {
    ifMatch: string | null;
    body: Record<string, unknown>;
  }

  function scopeFetch(
    scopes: ScopeItem[],
    patches: PatchRecord[],
    failure?: { status: number; body: Record<string, unknown> },
  ) {
    return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "PATCH") {
        patches.push({
          ifMatch: new Headers(init?.headers).get("If-Match"),
          body: JSON.parse(String(init?.body)),
        });
        if (failure) return json(failure.body, failure.status);
        const scopeId = url.split("/").pop() ?? "";
        const scope = scopes.find((item) => item.id === scopeId);
        if (!scope) return json({ message: "not found" }, 404);
        if (typeof patches.at(-1)?.body.name === "string") {
          scope.name = String(patches.at(-1)?.body.name);
        }
        if (typeof patches.at(-1)?.body.enabled === "boolean") {
          scope.enabled = Boolean(patches.at(-1)?.body.enabled);
        }
        scope.version += 1;
        return json(scope, 200);
      }
      if (url.includes("/admin/roles")) return json(rolesPage(), 200);
      if (url.includes("/admin/scopes")) return json(scopesPage(scopes), 200);
      return json({ message: `unexpected ${url}` }, 500);
    });
  }

  async function mountRoles(fetchImpl: ReturnType<typeof scopeFetch>) {
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "管理员",
      grants: [],
      globalPermissions: ["role.manage"],
      csrfToken: "csrf-token",
    };
    const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    await router.push("/settings/roles");
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    return { wrapper };
  }

  function initialScopes(): ScopeItem[] {
    return [
      { id: SCOPE_A, code: "scopea", name: "范围A", kind: "BUSINESS", enabled: true, version: 1 },
      { id: SCOPE_B, code: "scopeb", name: "范围B", kind: "BUSINESS", enabled: false, version: 1 },
    ];
  }

  it("renders scope status and action buttons, disabling checkboxes of stopped scopes", async () => {
    const { wrapper } = await mountRoles(scopeFetch(initialScopes(), []));

    const rowA = wrapper.get(`[data-scope-id="${SCOPE_A}"]`);
    expect(rowA.get('[data-field="scope-status"]').text()).toBe("启用");
    expect(rowA.get('[data-action="scope-toggle"]').text()).toBe("停用");
    const rowB = wrapper.get(`[data-scope-id="${SCOPE_B}"]`);
    expect(rowB.get('[data-field="scope-status"]').text()).toBe("已停用");
    expect(rowB.get('[data-action="scope-toggle"]').text()).toBe("启用");

    const boxes = wrapper.findAll("input[type='checkbox']");
    expect(boxes).toHaveLength(2);
    expect((boxes[0]?.element as HTMLInputElement | undefined)?.disabled).toBe(false);
    expect((boxes[1]?.element as HTMLInputElement | undefined)?.disabled).toBe(true);
  });

  it("renames a scope through the confirm dialog with prefilled name", async () => {
    const scopes = initialScopes();
    const patches: PatchRecord[] = [];
    const { wrapper } = await mountRoles(scopeFetch(scopes, patches));

    await wrapper.get(`[data-scope-id="${SCOPE_A}"] [data-action="scope-rename"]`).trigger("click");
    await flushPromises();
    const nameInput = wrapper.get('[data-field="confirm-name"]');
    expect((nameInput.element as HTMLInputElement).value).toBe("范围A");
    await nameInput.setValue("范围A新");
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    expect(patches).toEqual([{ ifMatch: "1", body: { name: "范围A新" } }]);
    expect(wrapper.find('[data-form="confirm"]').exists()).toBe(false);
    const rowA = wrapper.get(`[data-scope-id="${SCOPE_A}"]`);
    expect(rowA.get('[data-field="scope-name"]').text()).toContain("范围A新");
  });

  it("disables an enabled scope through the danger confirm dialog", async () => {
    const scopes = initialScopes();
    const patches: PatchRecord[] = [];
    const { wrapper } = await mountRoles(scopeFetch(scopes, patches));

    await wrapper.get(`[data-scope-id="${SCOPE_A}"] [data-action="scope-toggle"]`).trigger("click");
    await flushPromises();
    expect(wrapper.get('[data-action="confirm-accept"]').text()).toBe("停用");
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    expect(patches).toEqual([{ ifMatch: "1", body: { enabled: false } }]);
    expect(
      wrapper.get(`[data-scope-id="${SCOPE_A}"] [data-field="scope-status"]`).text(),
    ).toBe("已停用");
  });

  it("keeps conflict state with current version when patch hits version conflict", async () => {
    const patches: PatchRecord[] = [];
    const { wrapper } = await mountRoles(
      scopeFetch(initialScopes(), patches, {
        status: 409,
        body: {
          code: "VERSION_CONFLICT",
          message: "资源版本冲突",
          request_id: REQUEST_ID,
          details: { current_version: 4 },
        },
      }),
    );

    await wrapper.get(`[data-scope-id="${SCOPE_A}"] [data-action="scope-rename"]`).trigger("click");
    await flushPromises();
    await wrapper.get('[data-field="confirm-name"]').setValue("范围A新");
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    expect(patches).toHaveLength(1);
    expect(wrapper.get('[data-state="conflict"]').text()).toContain("4");
  });

  it("shows the reference guard message when disable is rejected", async () => {
    const patches: PatchRecord[] = [];
    const { wrapper } = await mountRoles(
      scopeFetch(initialScopes(), patches, {
        status: 409,
        body: {
          code: "INVALID_STATE",
          message: "范围仍被角色引用",
          request_id: REQUEST_ID,
          details: {},
        },
      }),
    );

    await wrapper.get(`[data-scope-id="${SCOPE_A}"] [data-action="scope-toggle"]`).trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    expect(patches).toHaveLength(1);
    expect(wrapper.text()).toContain("范围仍被角色引用");
  });
});
