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

function auditItem(overrides: Record<string, unknown> = {}) {
  return {
    id: "00000000-0000-4000-8000-0000000000f1",
    actor_display: "root.admin",
    actor_type: "USER",
    action: "scope.create",
    object_type: "scope",
    object_id: SCOPE,
    scope_id: SCOPE,
    result: "SUCCESS",
    request_id: REQUEST_ID,
    occurred_at: "2026-12-19T02:00:00Z",
    before: null,
    after: { name: "test" },
    ...overrides,
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountAudit(
  fetchImpl: typeof fetch,
  permissions: string[] = ["audit.read", "health.read"],
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "管理员",
    grants: permissions.map((permission) => ({ permission, scope: SCOPE })),
    globalPermissions: ["health.read", "job.replay"],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/settings/audit");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("audit ui", () => {
  it("renders audit rows with filters and pagination", async () => {
    const items = [
      auditItem(),
      auditItem({ id: "00000000-0000-4000-8000-0000000000f2", action: "rule.update", object_type: "rule" }),
    ];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/audit-logs") && !url.includes("audit_id")) {
        return json({ items, total: 25, page: 1, page_size: 20, as_of: "2026-12-19T02:10:00Z", business_timezone: "Asia/Shanghai" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountAudit(fetchMock as unknown as typeof fetch);

    expect(wrapper.find('[data-form="audit-filters"]').exists()).toBe(true);
    expect(wrapper.find('[data-table="audit"]').exists()).toBe(true);
    expect(wrapper.find('[data-field="audit-total"]').text()).toContain("共 25 条");
    expect(wrapper.find('[data-action="audit-next"]').exists()).toBe(true);
  });

  it("expands audit detail on button click", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/audit-logs") && !url.includes("audit_id")) {
        return json({ items: [auditItem()], total: 1, page: 1, page_size: 20, as_of: "2026-12-19T02:10:00Z", business_timezone: "Asia/Shanghai" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountAudit(fetchMock as unknown as typeof fetch);
    expect(wrapper.find('[data-section="audit-detail"]').exists()).toBe(false);
    const detailBtn = wrapper.find('[data-action^="detail-"]');
    expect(detailBtn.exists()).toBe(true);
    await detailBtn.trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-section="audit-detail"]').exists()).toBe(true);
    expect(wrapper.find('[data-section="audit-detail"]').text()).toContain("scope.create");
    await wrapper.find('[data-action="close-detail"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-section="audit-detail"]').exists()).toBe(false);
  });

  it("sends filter params in the request", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/audit-logs") && !url.includes("audit_id")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-19T02:10:00Z", business_timezone: "Asia/Shanghai" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountAudit(fetchMock as unknown as typeof fetch);
    await wrapper.find('[data-field="filter-actor"]').setValue("root.admin");
    await wrapper.find('[data-field="filter-action"]').setValue("scope.create");
    await wrapper.find('[data-form="audit-filters"]').trigger("submit");
    await flushPromises();
    const lastCall = fetchMock.mock.calls.at(-1);
    const url = String(lastCall?.[0]);
    expect(url).toContain("actor=root.admin");
    expect(url).toContain("action=scope.create");
    expect(url).toContain("page=1");
  });
});

describe("health view", () => {
  it("renders health cards, dead letters and run logs", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/health")) {
        return json({
          as_of: "2026-12-19T02:10:00Z",
          queue_lag_seconds: 30,
          dead_letters: 2,
          integrations: { prom_total: 1, am_total: 1, not_ready: 0 },
          notification_failures: { failed: 1, unknown: 0 },
          drift: { targets_not_applied: 0 },
          worker_heartbeat: "2026-12-19T02:09:00Z",
        });
      }
      if (url.includes("/api/v1/admin/dead-letters")) {
        return json({
          items: [
            {
              id: "00000000-0000-4000-8000-0000000000e1",
              received_at: "2026-12-19T01:00:00Z",
              scope_id: SCOPE,
              source_key: "ops.am",
              severity: "P2",
              bucket: "DEAD_LETTER",
              attempts: 3,
              error_code: "E_MAX_ATTEMPTS",
              processed_at: "2026-12-19T01:01:00Z",
            },
          ],
          cursor: null,
          as_of: "2026-12-19T02:10:00Z",
        });
      }
      if (url.includes("/api/v1/admin/logs")) {
        return json({
          items: [
            { component: "integration", level: "error", request_id: null, message: "E_PROM_QUERY", occurred_at: "2026-12-19T01:59:00Z" },
          ],
          cursor: null,
          as_of: "2026-12-19T02:10:00Z",
        });
      }
      return json({}, 404);
    });
    const fetcher = fetchMock as unknown as typeof fetch;
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "管理员",
      grants: ["audit.read", "health.read", "job.replay"].map((p) => ({ permission: p, scope: SCOPE })),
      globalPermissions: ["health.read", "job.replay"],
      csrfToken: "csrf-token",
    };
    const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl: fetcher });
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    await router.push("/settings/health");
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    expect(wrapper.find('[data-page="ops-health"]').exists()).toBe(true);
    expect(wrapper.find('[data-card="dead_letters"]').text()).toContain("2");
    expect(wrapper.find('[data-card="notification_failed"]').text()).toContain("1");
    expect(wrapper.find('[data-section="dead-letters"]').exists()).toBe(true);
    expect(wrapper.find('[data-section="run-logs"]').exists()).toBe(true);
  });
});
