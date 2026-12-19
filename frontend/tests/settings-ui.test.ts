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

function settingsView(version = 0) {
  return {
    settings: { low_health_threshold: 0.8, retention_days: 90 },
    version,
    evaluation: {
      stale_after_cycles: 2,
      note: "指标超过 2 个采集周期未更新即视为过期，未知计入非健康；该周期当前为平台常量，未开放配置。",
    },
    retention: {
      proposed_days: 90,
      effective: false,
      status: "PENDING_APPROVAL",
      note: "保留策略仅记录建议值，未生效：保存不会删除任何数据，生效前需单独审批。",
    },
    channel_secrets: [
      { kind: "SMS", enabled: true, credential_ref_masked: "****1234" },
    ],
  } as const;
}

function impactView() {
  return {
    low_health: {
      threshold: 0.5,
      scope_total: 2,
      scopes_below: [
        { scope_id: "00000000-0000-4000-8000-0000000000a1", scope_name: "业务A", health_rate: 0.5 },
      ],
    },
    retention: {
      proposed_days: 90,
      cutoff: "2026-09-19T00:00:00Z",
      closed_events_older: 3,
      raw_received_older: 7,
      active_events_in_range: 1,
      effective: false,
    },
  } as const;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountSettings(
  fetchImpl: typeof fetch,
  globalPermissions: string[] = ["settings.manage"],
  path = "/settings/system",
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "管理员",
    grants: [],
    globalPermissions,
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push(path);
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("system settings ui", () => {
  it("renders masked secret refs, evaluation note and retention state without plaintext", async () => {
    const fetchMock = vi.fn(async () => json(settingsView()));
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch);

    expect(wrapper.find('[data-channel="SMS"]').text()).toContain("****1234");
    expect(wrapper.find('[data-field="evaluation-note"]').exists()).toBe(true);
    expect(wrapper.find('[data-field="retention-state"]').text()).toContain("未生效");
    expect(wrapper.find('[data-field="retention-state"]').text()).toContain("PENDING_APPROVAL");
    expect(wrapper.find('[data-field="threshold"]').element).toBeTruthy();
    // 不出现密码输入（boundaries 门禁：type=password 仅限 Login/Users）
    expect(wrapper.find('input[type="password"]').exists()).toBe(false);
  });

  it("saves with If-Match version and shows the returned new version", async () => {
    const bodies: Array<Record<string, unknown>> = [];
    const ifMatch: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/settings") && (init?.method ?? "GET") === "PATCH") {
        const headers = new Headers(init?.headers);
        ifMatch.push(headers.get("If-Match") ?? "");
        bodies.push(JSON.parse(String(init?.body)));
        return json(settingsView(1));
      }
      return json(settingsView(0));
    });
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch);

    await wrapper.find('[data-action="save-settings"]').trigger("submit");
    await flushPromises();
    expect(ifMatch).toEqual(["0"]);
    expect(bodies[0]).toEqual({ low_health_threshold: 0.8, retention_days: 90 });
    // 保存后新版本回填，下一次保存应携带 If-Match: 1
    await wrapper.find('[data-action="save-settings"]').trigger("submit");
    await flushPromises();
    expect(ifMatch).toEqual(["0", "1"]);
  });

  it("renders the conflict state with the current version on 409", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if ((init?.method ?? "GET") === "PATCH") {
        return json(
          {
            code: "VERSION_CONFLICT",
            message: "配置已被他人更新，请刷新后重试",
            request_id: REQUEST_ID,
            details: { current_version: 3 },
          },
          409,
        );
      }
      return json(settingsView(0));
    });
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch);
    await wrapper.find('[data-action="save-settings"]').trigger("submit");
    await flushPromises();
    const conflict = wrapper.find('[data-state="conflict"]');
    expect(conflict.exists()).toBe(true);
    expect(conflict.text()).toContain("3");
  });

  it("shows the generic failure message when a save fails with a non-conflict error", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if ((init?.method ?? "GET") === "PATCH") {
        return json(
          {
            code: "VALIDATION_ERROR",
            message: "保留天数不能低于 90",
            request_id: REQUEST_ID,
            details: { field: "retention_days", reason: "out_of_range" },
          },
          422,
        );
      }
      return json(settingsView(0));
    });
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch);
    await wrapper.find('[data-action="save-settings"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-field="page-error"]').exists()).toBe(true);
    expect(wrapper.find('[data-field="page-error"]').text()).toContain("保留天数不能低于 90");
    // 表单仍在，可修正后重试
    expect(wrapper.find('[data-section="settings-form"]').exists()).toBe(true);
  });

  it("loads the read-only impact preview without deleting anything", async () => {
    const methods: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      methods.push(init?.method ?? "GET");
      if (url.includes("/api/v1/admin/settings/impact")) return json(impactView());
      return json(settingsView());
    });
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch);
    await wrapper.find('[data-action="load-impact"]').trigger("click");
    await flushPromises();

    expect(methods.every((method) => method === "GET")).toBe(true);
    expect(wrapper.find('[data-field="impact-low-health"]').text()).toContain("1/2");
    expect(wrapper.find('[data-field="impact-retention"]').text()).toContain("未生效");
    expect(wrapper.find('[data-field="impact-retention"]').text()).toContain("3");
    expect(wrapper.find('[data-field="impact-retention"]').text()).toContain("1 条活动事件不受影响");
  });

  it("renders forbidden for accounts without settings.manage", async () => {
    const fetchMock = vi.fn(async () =>
      json(
        {
          code: "FORBIDDEN",
          message: "需要系统配置权限",
          request_id: REQUEST_ID,
          details: {},
        },
        403,
      ),
    );
    const { wrapper } = await mountSettings(fetchMock as unknown as typeof fetch, []);
    expect(wrapper.find('[data-state="forbidden"]').exists()).toBe(true);
  });
});
