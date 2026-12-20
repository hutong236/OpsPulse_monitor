import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { useSessionStore } from "../src/stores/session";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";
const SCOPE = "00000000-0000-4000-8000-0000000000a1";
const GROUP_ID = "00000000-0000-4000-8000-0000000000e1";
const RES_A = "00000000-0000-4000-8000-0000000000f1";

function groupRow(overrides: Record<string, unknown> = {}) {
  return {
    id: GROUP_ID,
    scope_id: SCOPE,
    name: "数据库组",
    member_count: 1,
    resource_ids: [RES_A],
    created_at: "2026-12-19T09:00:00Z",
    ...overrides,
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountGroups(fetchImpl: typeof fetch) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "资源管理员",
    grants: ["resource.manage", "resource.read"].map((permission) => ({
      permission,
      scope: SCOPE,
    })),
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    globalPermissions: [],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/settings/resources");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, fetchMock: fetchImpl as unknown as ReturnType<typeof vi.fn> };
}

describe("resource group view", () => {
  it("renders group list and creates a group with members", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/resource-groups") && !url.includes("groups/") && init?.method === "POST") {
        const payload = JSON.parse(String(init.body));
        expect(payload.name).toBe("核心组");
        expect(payload.resource_ids).toEqual([RES_A]);
        return json(groupRow({ name: "核心组" }), 201);
      }
      if (url.includes("/api/v1/resource-groups")) {
        return json({
          items: [groupRow()],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-19T10:05:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountGroups(fetchMock as unknown as typeof fetch);
    expect(wrapper.find('[data-page="resource-groups"]').exists()).toBe(true);
    expect(wrapper.find('[data-table="groups"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("数据库组");

    await wrapper.find('[data-field="group-name"]').setValue("核心组");
    await wrapper.find('[data-field="group-members"]').setValue(RES_A);
    await wrapper.find('[data-form="group-editor"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("已创建");
  });

  it("edits members via patch and blocks delete when non-empty", async () => {
    let emptied = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes(`/api/v1/resource-groups/${GROUP_ID}`) && init?.method === "PATCH") {
        const payload = JSON.parse(String(init.body));
        expect(payload.resource_ids).toEqual([]);
        emptied = true;
        return json(groupRow({ name: "核心库组", member_count: 0, resource_ids: [] }));
      }
      if (url.includes(`/api/v1/resource-groups/${GROUP_ID}`) && init?.method === "DELETE") {
        return new Response(null, { status: 204, headers: { "X-Request-ID": REQUEST_ID } });
      }
      if (url.includes("/api/v1/resource-groups")) {
        return json({
          items: [
            emptied
              ? groupRow({ name: "核心库组", member_count: 0, resource_ids: [] })
              : groupRow(),
          ],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-19T10:05:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountGroups(fetchMock as unknown as typeof fetch);
    // 非空组删除按钮禁用
    const deleteBtn = wrapper.find(`[data-action="delete-${GROUP_ID}"]`);
    expect(deleteBtn.attributes("disabled")).toBeDefined();
    // 编辑清空成员后保存
    await wrapper.find(`[data-action="edit-${GROUP_ID}"]`).trigger("click");
    await flushPromises();
    await wrapper.find('[data-field="group-members"]').setValue("");
    await wrapper.find('[data-form="group-editor"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("已更新");
    const deleteNow = wrapper.find(`[data-action="delete-${GROUP_ID}"]`);
    await deleteNow.trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("已删除");
  });
});
