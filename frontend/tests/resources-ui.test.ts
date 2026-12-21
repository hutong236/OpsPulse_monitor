import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { useRefreshStore } from "../src/stores/refresh";
import { useSessionStore } from "../src/stores/session";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";
const SCOPE = "00000000-0000-4000-8000-0000000000a1";
const RESOURCE = "00000000-0000-4000-8000-0000000000b1";

function resource(overrides: Record<string, unknown> = {}) {
  return {
    id: RESOURCE,
    scope_id: SCOPE,
    name: "web-edge",
    type: "node",
    ip: "10.12.0.21",
    owner_id: null,
    owner_display_name: "值班甲",
    environment: "lab",
    enabled: true,
    version: 2,
    targets: [],
    health: {
      status: "UNKNOWN",
      observed_at: "2026-12-17T01:00:00Z",
      metrics_observed_at: "2026-12-17T00:40:00Z",
      freshness: "STALE",
      reason: { codes: ["stale"] },
      metrics: {
        cpu: {
          value: "99",
          observed_at: "2026-12-17T00:40:00Z",
          fresh: false,
          unit: "percent",
        },
        memory: null,
        up: null,
      },
      last_good_metrics: {
        cpu: { value: "12.5", observed_at: "2026-12-17T00:10:00Z", unit: "percent" },
        memory: null,
      },
      refresh_error_code: "UPSTREAM_ERROR",
      active_source_evidence: [],
      projection_version: 4,
    },
    ...overrides,
  };
}

function page(items = [resource()]) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    as_of: "2026-12-17T01:02:00Z",
    business_timezone: "Asia/Shanghai",
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

afterEach(() => {
  vi.useRealTimers();
});

async function mountResources(fetchImpl: typeof fetch) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: [
      { permission: "resource.read", scope: SCOPE },
      { permission: "resource.manage", scope: SCOPE },
    ],
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({
    csrfToken: () => "csrf-token",
    fetchImpl,
  });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/resources");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, pinia, session };
}

describe("resource monitoring page", () => {
  it("shows stale unknown values and filters with search or status", async () => {
    const calls: string[] = [];
    const { wrapper } = await mountResources(
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        calls.push(url);
        return json(page());
      }),
    );
    expect(wrapper.text()).toContain("web-edge");
    expect(wrapper.text()).toContain("未知");
    // 采集时间改为按业务时区渲染（formatDateTime），不再直出 ISO 字符串
    expect(wrapper.text()).toContain("陈旧");
    expect(wrapper.text()).toContain("2026/12/17");
    expect(wrapper.text()).toContain("暂无数据");
    expect(wrapper.text()).toContain("刷新失败，展示最后成功值");
    expect(wrapper.text()).toContain("值班甲");

    vi.useFakeTimers();
    await wrapper.get("[data-field=search]").setValue("web");
    await vi.advanceTimersByTimeAsync(300);
    await flushPromises();
    expect(calls.some((url) => url.includes("search=web"))).toBe(true);

    await wrapper.get("[data-field=status]").setValue("UNKNOWN");
    await flushPromises();
    expect(calls.some((url) => url.includes("status=UNKNOWN") && url.includes("search=web"))).toBe(
      true,
    );
  });

  it("keeps the last list when global refresh fails and disables the button while loading", async () => {
    const gate: { resolve: (value: Response) => void } = {
      resolve: () => undefined,
    };
    const pending = new Promise<Response>((resolve) => {
      gate.resolve = resolve;
    });
    let refreshCalls = 0;
    const { wrapper } = await mountResources(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        if (method === "POST" && url.includes("/resources/refresh")) {
          refreshCalls += 1;
          if (refreshCalls === 1) return pending;
          return Promise.reject(new TypeError("network down"));
        }
        return json(page());
      }),
    );
    const button = wrapper.get("[data-action=global-refresh]");
    await button.trigger("click");
    await flushPromises();
    expect(button.attributes("disabled")).toBeDefined();
    gate.resolve(json({ items: [], failures: [] }));
    await flushPromises();
    expect(wrapper.get("[data-field=last-success]").text()).toMatch(/最近刷新.*09:02:00$/);
    expect(button.attributes("disabled")).toBeUndefined();

    await button.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("web-edge");
    expect(wrapper.get("[data-field=refresh-error]").text()).toContain("网络");
  });

  it("fires global refresh on the selected interval", async () => {
    const calls: string[] = [];
    const { wrapper, pinia } = await mountResources(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push(`${init?.method ?? "GET"} ${String(input)}`);
        return json(page());
      }),
    );
    vi.useFakeTimers();
    await wrapper.get("[data-field=refresh-interval]").setValue("15");
    const before = calls.filter((item) => item.includes("/resources/refresh")).length;
    await vi.advanceTimersByTimeAsync(15_000);
    await flushPromises();
    const after = calls.filter((item) => item.includes("/resources/refresh")).length;
    expect(after).toBeGreaterThan(before);
    expect(useRefreshStore(pinia).intervalSeconds).toBe(15);
  });

  it("does not send the create-form scope and caps refresh ids at 20", async () => {
    const bodies: Array<Record<string, unknown>> = [];
    const items = Array.from({ length: 21 }, (_, index) =>
      resource({
        id: `00000000-0000-4000-8000-${index.toString(16).padStart(12, "0")}`,
        name: `node-${index}`,
      }),
    );
    const { wrapper } = await mountResources(
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        if (method === "POST") {
          bodies.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return json({ items: [], failures: [] });
        }
        return json(page(items));
      }),
    );
    await wrapper.get("[data-field=scope-id]").setValue(SCOPE);
    await wrapper.get("[data-action=global-refresh]").trigger("click");
    await flushPromises();
    expect(bodies).toHaveLength(1);
    expect(bodies[0]?.scope_id).toBeUndefined();
    expect(bodies[0]?.resource_ids).toHaveLength(20);
  });

  it("stops the auto refresh timer after logout", async () => {
    const calls: string[] = [];
    const { wrapper, pinia, session } = await mountResources(
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        calls.push(`${init?.method ?? "GET"} ${String(_input)}`);
        return json(page());
      }),
    );
    vi.useFakeTimers();
    await wrapper.get("[data-field=refresh-interval]").setValue("15");
    const tick = useRefreshStore(pinia).tick;
    session.clear();
    await flushPromises();
    await vi.advanceTimersByTimeAsync(15_000);
    expect(useRefreshStore(pinia).tick).toBe(tick);
    expect(calls.filter((item) => item.includes("/resources/refresh"))).toHaveLength(0);
  });
});
