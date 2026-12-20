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
const EVENT = "00000000-0000-4000-8000-0000000000c1";

function reportBody() {
  return {
    as_of: "2026-12-18T02:10:00Z",
    scope_id: SCOPE,
    start: "2026-12-18T00:00:00+08:00",
    end: "2026-12-19T00:00:00+08:00",
    created_count: 3,
    closed_throughput: 5,
    cohort_closed: 2,
    completion_rate: 0.6667,
    raw_firing_count: 5,
    new_event_raw_count: 2,
    compression_rate: 0.6,
    settled: false,
    buckets: {
      pending: 1,
      dead_letter: 0,
      merged: 1,
      stale: 1,
      closed_active: 0,
      resolved: 0,
    },
  } as const;
}

function drillItem(overrides: Record<string, unknown> = {}) {
  return {
    id: EVENT,
    title: "Report P4",
    severity: "P4",
    created_severity: "P4",
    lifecycle_status: "CLOSED",
    resource_id: null,
    created_at: "2026-12-18T01:00:00Z",
    closed_at: "2026-12-18T02:00:00Z",
    ...overrides,
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountReports(
  fetchImpl: typeof fetch,
  permissions: string[] = ["report.read", "alert.read"],
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: permissions.map((permission) => ({ permission, scope: SCOPE })),
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    globalPermissions: permissions.includes("raw.read") ? ["raw.read"] : [],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/reports");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("reports ui", () => {
  it("renders metric cards with null placeholders, buckets and drilldown", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/reports/alerts?") && !url.includes("drilldown")) {
        return json(reportBody());
      }
      if (url.includes("/api/v1/reports/alerts/drilldown")) {
        return json({
          items: [drillItem()],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T02:11:00Z",
        });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountReports(fetchMock as unknown as typeof fetch);

    const summaryCall = fetchMock.mock.calls
      .map(([input]) => String(input))
      .find((url) => url.includes("/api/v1/reports/alerts?"));
    expect(summaryCall).toContain(`scope_id=${SCOPE}`);
    const startParam =
      new URL(summaryCall ?? "", "http://localhost").searchParams.get("start") ?? "";
    const endParam =
      new URL(summaryCall ?? "", "http://localhost").searchParams.get("end") ?? "";
    const today = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
    expect(startParam).toBe(`${today}T00:00:00+08:00`);
    expect(Date.parse(endParam) - Date.parse(startParam)).toBe(24 * 3600 * 1000);
    const dayInput = wrapper.find('[data-field="report-day"]');
    await dayInput.setValue("2026-12-31");
    await flushPromises();
    const monthEndCall = fetchMock.mock.calls
      .map(([input]) => String(input))
      .filter((url) => url.includes("/api/v1/reports/alerts?"))
      .at(-1);
    expect(monthEndCall).toContain("start=2026-12-31T00%3A00%3A00%2B08%3A00");
    expect(monthEndCall).toContain("end=2027-01-01T00%3A00%3A00%2B08%3A00");
    expect(wrapper.find('[data-card="completion_rate"]').text()).toContain("66.67%");
    expect(wrapper.find('[data-field="settled"]').text()).toContain("比例暂定");
    expect(wrapper.find('[data-bucket="pending"]').text()).toContain("1");
    const drillLink = wrapper.find('[data-card="completion_rate"] a[data-action="drill-link"]');
    expect(drillLink.attributes("href")).toContain("metric=cohort_closed");
    expect(drillLink.attributes("href")).toContain(`scope_id=${SCOPE}`);
    await flushPromises();
    expect(wrapper.find('[data-field="drill-total"]').text()).toContain("共 1 条");
    expect(wrapper.find('[data-action="drill-next"]').exists()).toBe(false);
  });

  it("loads the next drilldown page on demand", async () => {
    const drillCalls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/reports/alerts?") && !url.includes("drilldown")) {
        return json(reportBody());
      }
      if (url.includes("drilldown")) {
        drillCalls.push(url);
        const isSecond = url.includes("page=2");
        return json({
          items: [
            drillItem({
              id: isSecond
                ? "00000000-0000-4000-8000-0000000000e2"
                : "00000000-0000-4000-8000-0000000000e1",
              title: isSecond ? "Page Two" : "Page One",
            }),
          ],
          total: 21,
          page: isSecond ? 2 : 1,
          page_size: 20,
          as_of: "2026-12-18T02:11:00Z",
        });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountReports(fetchMock as unknown as typeof fetch);
    await flushPromises();
    expect(wrapper.find('[data-field="drill-total"]').text()).toContain("共 21 条");
    expect(wrapper.find('[data-action="drill-next"]').exists()).toBe(true);
    await wrapper.find('[data-action="drill-next"]').trigger("click");
    await flushPromises();
    expect(drillCalls.some((url) => url.includes("page=2"))).toBe(true);
    expect(wrapper.find('[data-field="drill-total"]').text()).toContain("共 21 条，第 2 页");
    expect(wrapper.text()).toContain("Page Two");
  });

  it("shows 暂无数据 for null rates and hides raw deliveries without raw.read", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("drilldown")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-18T02:11:00Z" });
      }
      if (url.includes("/api/v1/reports/alerts?")) {
        return json({
          ...reportBody(),
          created_count: 0,
          cohort_closed: 0,
          completion_rate: null,
          raw_firing_count: 0,
          new_event_raw_count: 0,
          compression_rate: null,
          settled: true,
          buckets: {
            pending: 0,
            dead_letter: 0,
            merged: 0,
            stale: 0,
            closed_active: 0,
            resolved: 0,
          },
        });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountReports(fetchMock as unknown as typeof fetch);

    expect(wrapper.find('[data-card="completion_rate"]').text()).toContain("暂无数据");
    expect(wrapper.find('[data-card="compression_rate"]').text()).toContain("暂无数据");
    expect(wrapper.find('[data-field="settled"]').text()).toContain("已结算");
    expect(wrapper.find('[data-section="raw-deliveries"]').exists()).toBe(false);
  });

  it("renders raw deliveries only with the global raw.read permission", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("raw-deliveries")) {
        return json({
          items: [
            {
              id: "00000000-0000-4000-8000-0000000000d1",
              received_at: "2026-12-18T01:00:00Z",
              source_key: "e2e.prom",
              identity_key: "raw-1",
              source_status: "FIRING",
              severity: "P2",
              bucket: "NEW_EVENT",
              event_id: null,
              processed_at: null,
            },
          ],
          cursor: null,
          as_of: "2026-12-18T02:11:00Z",
        });
      }
      if (url.includes("drilldown")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-18T02:11:00Z" });
      }
      return json(reportBody());
    });
    const { wrapper } = await mountReports(fetchMock as unknown as typeof fetch, [
      "report.read",
      "alert.read",
      "raw.read",
    ]);
    await flushPromises();

    const rawCall = fetchMock.mock.calls
      .map(([input]) => String(input))
      .find((url) => url.includes("raw-deliveries"));
    expect(rawCall).toContain(`scope_id=${SCOPE}`);
    expect(wrapper.find('[data-section="raw-deliveries"]').exists()).toBe(true);
    expect(wrapper.find('[data-badge="bucket"]').text()).toBe("NEW_EVENT");
  });

  it("renders recovery stats and close reason distribution with drill links", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/reports/alerts?") && !url.includes("drilldown")) {
        return json({
          ...reportBody(),
          recovery: { avg_seconds: 5400, sample_count: 2 },
          close_reasons: [
            { reason: "DUPLICATE", count: 2 },
            { reason: "FALSE_POSITIVE", count: 1 },
            { reason: "UNKNOWN", count: 1 },
          ],
        });
      }
      if (url.includes("drilldown")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-18T02:11:00Z" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountReports(fetchMock as unknown as typeof fetch);

    // 恢复时长：5400 秒 = 1.5 小时；无下钻口径
    const recoveryCard = wrapper.find('[data-card="avg_recovery_seconds"]');
    expect(recoveryCard.text()).toContain("平均恢复时长");
    expect(recoveryCard.text()).toContain("1.5 小时");
    expect(recoveryCard.text()).toContain("首次恢复 2 例");
    expect(recoveryCard.find("a").exists()).toBe(false);

    // 原因分布：UNKNOWN 显示为「原因未知」，链接带 metric=close_reason&reason=…
    const reasons = wrapper.findAll('[data-section="close-reasons"] li');
    expect(reasons.length).toBe(3);
    expect(reasons[0]?.text()).toContain("重复");
    expect(wrapper.find('[data-reason="UNKNOWN"]').text()).toContain("原因未知");
    const unknownLink = wrapper.find('[data-reason="UNKNOWN"] a[data-action="reason-drill"]');
    expect(unknownLink.attributes("href")).toContain("metric=close_reason");
    expect(unknownLink.attributes("href")).toContain("reason=UNKNOWN");
  });

  it("drills down by close reason and keeps UNKNOWN as a labelled column", async () => {
    const drillCalls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/reports/alerts?") && !url.includes("drilldown")) {
        return json(reportBody());
      }
      if (url.includes("drilldown")) {
        drillCalls.push(url);
        return json({
          items: [drillItem({ close_reason: null, resolved_at: "2026-12-18T01:30:00Z" })],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T02:11:00Z",
        });
      }
      return json({}, 404);
    });
    await mountReports(fetchMock as unknown as typeof fetch, [
      "report.read",
      "alert.read",
    ]);

    // 直接以带 query 的路由进入原因下钻（从原因分布链接点击进入的等价路径）
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "值班甲",
      grants: [
        { permission: "report.read", scope: SCOPE },
        { permission: "alert.read", scope: SCOPE },
      ],
      businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
      globalPermissions: [],
      csrfToken: "csrf-token",
    };
    const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl: fetchMock as unknown as typeof fetch });
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    await router.push(
      `/reports?scope_id=${SCOPE}&metric=close_reason&reason=UNKNOWN`,
    );
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();

    const reasonCall = drillCalls.find((url) => url.includes("metric=close_reason"));
    expect(reasonCall).toBeTruthy();
    expect(reasonCall).toContain("reason=UNKNOWN");
    expect(wrapper.find('[data-field="reason"]').exists()).toBe(true);
    expect(wrapper.find('[data-field="close-reason"]').text()).toContain("原因未知");
  });
});
