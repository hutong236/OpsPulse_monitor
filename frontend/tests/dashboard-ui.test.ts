import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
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
const EVENT = "00000000-0000-4000-8000-0000000000c1";

function summary(lowHealth: { threshold: number; triggered: boolean } | null = null) {
  return {
    as_of: "2026-12-18T02:10:00Z",
    business_timezone: "Asia/Shanghai",
    resource_total: 4,
    health_rate: null,
    low_health: lowHealth,
    active_total: 2,
    muted_active: 1,
    actionable_active: 1,
    pending_archive: 0,
    closed_source_active: 0,
    trend_7d: Array.from({ length: 7 }, (_, index) => ({
      date: `2026-12-${12 + index}`,
      created: 0,
    })),
    risk_objects: [
      {
        resource_id: RESOURCE,
        name: "web-node-a",
        effective_status: "CRITICAL",
        active_alerts: 1,
      },
    ],
    latest_alerts: [
      {
        id: EVENT,
        title: "CpuHigh",
        severity: "P1",
        created_severity: "P1",
        lifecycle_status: "FIRING",
        resource_id: RESOURCE,
        resource_name: "web-node-a",
        created_at: "2026-12-18T02:00:00Z",
      },
    ],
  } as const;
}

function eventItem() {
  return {
    id: EVENT,
    scope_id: SCOPE,
    source_type: "MANUAL",
    title: "CpuHigh",
    alertname: null,
    resource_id: RESOURCE,
    resource_name: "web-node-a",
    severity: "P1",
    created_severity: "P1",
    lifecycle_status: "FIRING",
    notification_muted: true,
    source_still_firing: false,
    source_residual: false,
    owner_id: null,
    assignee_id: null,
    created_at: "2026-12-18T00:00:00Z",
    claimed_at: null,
    resolved_at: null,
    closed_at: null,
    last_firing_at: null,
    repeat_count: 0,
    close_reason: null,
    close_description: null,
    aggregation_key: null,
    version: 1,
    mapping_state: "BOUND",
    severity_anomaly: false,
    fingerprint: null,
    identity_key: "manual-cpu",
    source_key: "MANUAL",
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountDashboard(fetchImpl: typeof fetch, path = "/dashboard") {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: [
      { permission: "dashboard.read", scope: SCOPE },
      { permission: "alert.read", scope: SCOPE },
    ],
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    globalPermissions: [],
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

describe("dashboard ui", () => {
  it("renders granted scope names as option labels bound to scope ids", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).includes("/api/v1/dashboard/summary")) return json(summary());
      return json({}, 404);
    });
    const { wrapper } = await mountDashboard(fetchMock as unknown as typeof fetch);

    const select = wrapper.find("select[data-field='scope-id']");
    expect(select.exists()).toBe(true);
    const option = select.find("option");
    expect(option.attributes("value")).toBe(SCOPE);
    expect(option.text()).toBe("订单系统");
    // 请求仍以 scope_id 为准，展示层不改变授权键
    expect(
      fetchMock.mock.calls.some(([input]) => String(input).includes(`scope_id=${SCOPE}`)),
    ).toBe(true);
  });

  it("warns to refresh instead of falling back to raw uuids when the directory is missing", async () => {
    const fetchMock = vi.fn(async () => json({}, 404));
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "值班甲",
      grants: [{ permission: "dashboard.read", scope: SCOPE }],
      // 模拟旧后端响应：无 business_scopes 目录
      globalPermissions: [],
      csrfToken: "csrf-token",
    };
    const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl: fetchMock as unknown as typeof fetch });
    const router = createAppRouter({ history: createMemoryHistory(), getSession: () => session.snapshot });
    await router.push("/dashboard");
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();

    const warning = wrapper.find("[data-field='scope-directory-missing']");
    expect(warning.exists()).toBe(true);
    expect(warning.text()).toContain("范围信息不可用");
    // 不回退裸 UUID：下拉无选项
    expect(wrapper.findAll("select[data-field='scope-id'] option").length).toBe(0);
  });

  it("renders cards, keeps null health rate as no-data, and drills down with shared predicates", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard/summary")) return json(summary());
      if (url.includes("/api/v1/alerts?")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-18T02:11:00Z", business_timezone: "Asia/Shanghai" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountDashboard(fetchMock as unknown as typeof fetch);

    expect(fetchMock.mock.calls.some(([input]) => String(input).includes(`scope_id=${SCOPE}`))).toBe(
      true,
    );
    expect(wrapper.find('[data-card="health_rate"]').text()).toContain("暂无数据");
    expect(wrapper.find('[data-card="muted_active"]').text()).toContain("1");
    expect(wrapper.find('[data-field="trend-empty"]').exists()).toBe(true);
    expect(wrapper.find('[data-field="risk-empty"]').exists()).toBe(false);
    const riskLink = wrapper.find('a[data-action="open-risk"]');
    expect(riskLink.attributes("href")).toContain("/resources");
    expect(riskLink.attributes("href")).toContain(`scope_id=${SCOPE}`);
    expect(riskLink.attributes("href")).toContain("search=web-node-a");

    await wrapper.find('[data-card="muted_active"] a').trigger("click");
    await flushPromises();
    const alertCall = fetchMock.mock.calls
      .map(([input]) => String(input))
      .find((url) => url.includes("/api/v1/alerts?"));
    expect(alertCall).toBeTruthy();
    expect(alertCall).toContain(`scope_id=${SCOPE}`);
    expect(alertCall).toContain("lifecycle=FIRING%2CPROCESSING");
    expect(alertCall).toContain("muted=true");
  });

  it("aborts the previous request on refresh and keeps the latest as_of", async () => {
    const signals: AbortSignal[] = [];
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      signals.push(init?.signal ?? new AbortController().signal);
      await new Promise((resolve) => setTimeout(resolve, 20));
      return json({ ...summary(), as_of: `2026-12-18T02:${10 + signals.length}:00Z` });
    });
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "值班甲",
      grants: [
        { permission: "dashboard.read", scope: SCOPE },
        { permission: "alert.read", scope: SCOPE },
      ],
      businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
      globalPermissions: [],
      csrfToken: "csrf-token",
    };
    const api = createApiClient({
      csrfToken: () => "csrf-token",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    await router.push("/dashboard");
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    const refresh = useRefreshStore();
    const firstAsOf = refresh.lastSuccessAt;
    refresh.tick += 1;
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect(signals.length).toBe(2);
    expect(signals[0]?.aborted).toBe(true);
    expect(refresh.lastSuccessAt).not.toBe(firstAsOf);
    expect(wrapper.find('[data-card="active_total"]').text()).toContain("2");
  });

  it("opens the latest alert in the detail drawer route", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard/summary")) return json(summary());
      if (url.includes(`/api/v1/alerts/${EVENT}`)) {
        return json({
          ...eventItem(),
          description: null,
          labels: {},
          annotations: {},
          node_ids: [],
          node_names: [],
          expr_status: "UNAVAILABLE",
          expr: null,
          rule_snapshot: {
            status: "UNAVAILABLE",
            reason: "HISTORICAL_EXPR_UNVERIFIED",
            rule_id: null,
            version_id: null,
            release_id: null,
            expr: null,
            severity: null,
            for_seconds: null,
            labels: null,
          },
          suggestions: [],
          suggestion_disclaimer: "",
        });
      }
      return json({}, 404);
    });
    const { wrapper, router } = await mountDashboard(fetchMock as unknown as typeof fetch);

    await wrapper.find(`[data-action="open-${EVENT}"]`).trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("alert-detail");
    expect(router.currentRoute.value.params.eventId).toBe(EVENT);
  });

  it("shows low-health guidance with consistent drill links when triggered", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard/summary")) {
        return json(summary({ threshold: 0.8, triggered: true }));
      }
      return json({}, 404);
    });
    const { wrapper } = await mountDashboard(fetchMock as unknown as typeof fetch);

    const guidance = wrapper.find('[data-section="health-guidance"]');
    expect(guidance.exists()).toBe(true);
    expect(guidance.find('[data-field="guidance-text"]').text()).toContain("80%");
    const critical = guidance.find('a[data-action="guidance-critical"]');
    expect(critical.attributes("href")).toContain("/resources");
    expect(critical.attributes("href")).toContain(`scope_id=${SCOPE}`);
    expect(critical.attributes("href")).toContain("status=CRITICAL");
    const unresolved = guidance.find('a[data-action="guidance-unresolved"]');
    expect(unresolved.attributes("href")).toContain("/alerts");
    expect(unresolved.attributes("href")).toContain("lifecycle=FIRING,PROCESSING");
  });

  it("hides the guidance when the threshold is not triggered or health is unknown", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard/summary")) {
        return json(summary({ threshold: 0.8, triggered: false }));
      }
      return json({}, 404);
    });
    const { wrapper } = await mountDashboard(fetchMock as unknown as typeof fetch);
    expect(wrapper.find('[data-section="health-guidance"]').exists()).toBe(false);

    const nullFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard/summary")) return json(summary(null));
      return json({}, 404);
    });
    const rerendered = await mountDashboard(nullFetch as unknown as typeof fetch);
    expect(rerendered.wrapper.find('[data-section="health-guidance"]').exists()).toBe(false);
  });
});
