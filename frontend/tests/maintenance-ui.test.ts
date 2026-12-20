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
const WINDOW_ID = "00000000-0000-4000-8000-0000000000b1";
const TARGET_ID = "00000000-0000-4000-8000-0000000000c1";
const AM_ID = "00000000-0000-4000-8000-0000000000d1";

function windowRow(overrides: Record<string, unknown> = {}) {
  return {
    id: WINDOW_ID,
    scope_id: SCOPE,
    starts_at: "2026-12-19T10:00:00Z",
    ends_at: "2026-12-19T12:00:00Z",
    matcher: [
      { name: "platform_resource_id", value: "db-1", isRegex: false, isEqual: true },
    ],
    state: "ACTIVE",
    preview_hash: "a".repeat(64),
    version: 2,
    created_at: "2026-12-19T09:00:00Z",
    targets: [
      {
        id: TARGET_ID,
        am_id: AM_ID,
        silence_id: "sil-1",
        desired_state: "SILENCED",
        applied_state: "ACTIVE",
        error_code: null,
        version: 1,
      },
    ],
    ...overrides,
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountMaintenance(fetchImpl: typeof fetch) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "维护操作员",
    grants: ["maintenance.manage", "resource.read"].map((permission) => ({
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
  await router.push("/settings/maintenance");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, fetchMock: fetchImpl as unknown as ReturnType<typeof vi.fn> };
}

describe("maintenance view", () => {
  it("renders window list with state badges", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/maintenance-windows") && !url.includes("preview")) {
        return json({ items: [windowRow()], total: 1, page: 1, page_size: 20, as_of: "2026-12-19T10:05:00Z" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountMaintenance(fetchMock as unknown as typeof fetch);
    expect(wrapper.find('[data-page="maintenance"]').exists()).toBe(true);
    expect(wrapper.find('[data-table="maintenance"]').exists()).toBe(true);
    const badge = wrapper.find('[data-badge="window-state"]');
    expect(badge.text()).toContain("生效中");
  });

  it("previews and creates a window with idempotency key", async () => {
    const previewBody = {
      matcher: [{ name: "platform_resource_id", value: "db-1", isRegex: false, isEqual: true }],
      am_ids: [AM_ID],
      resource_count: 1,
      warnings: [],
      preview_hash: "b".repeat(64),
      expires_at: "2026-12-19T10:20:00Z",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/maintenance-windows/preview")) {
        return json(previewBody);
      }
      if (url.endsWith("/api/v1/maintenance-windows") && init?.method === "POST") {
        const headers = new Headers(init.headers);
        expect(headers.get("Idempotency-Key")).toBeTruthy();
        const payload = JSON.parse(String(init.body));
        expect(payload.preview_hash).toBe(previewBody.preview_hash);
        expect(payload.am_ids).toEqual([AM_ID]);
        return json({ id: WINDOW_ID, state: "ACTIVE", version: 2 }, 202);
      }
      if (url.includes("/api/v1/maintenance-windows")) {
        return json({ items: [], total: 0, page: 1, page_size: 20, as_of: "2026-12-19T10:05:00Z" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountMaintenance(fetchMock as unknown as typeof fetch);
    await wrapper.find('[data-field="input-resource-ids"]').setValue(SCOPE);
    await wrapper.find('[data-form="maintenance-create"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-section="preview"]').exists()).toBe(true);
    await wrapper.find('[data-action="create"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("已提交");
  });

  it("shows per-target states and sends retry with If-Match", async () => {
    let version = 2;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/maintenance-windows/${WINDOW_ID}/retry`)) {
        const headers = new Headers(init?.headers);
        expect(headers.get("If-Match")).toBe("2");
        version += 1;
        return json({ id: WINDOW_ID, state: "ACTIVE", version }, 202);
      }
      if (url === `/api/v1/maintenance-windows/${WINDOW_ID}`) {
        return json(windowRow({ state: "PARTIAL", version, targets: [windowRow().targets[0]] }));
      }
      if (url.includes("/api/v1/maintenance-windows")) {
        return json({ items: [windowRow({ state: "PARTIAL" })], total: 1, page: 1, page_size: 20, as_of: "2026-12-19T10:05:00Z" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountMaintenance(fetchMock as unknown as typeof fetch);
    const detailBtn = wrapper.find(`[data-action="detail-${WINDOW_ID}"]`);
    expect(detailBtn.exists()).toBe(true);
    await detailBtn.trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-section="window-detail"]').exists()).toBe(true);
    expect(wrapper.find('[data-badge="target-state"]').text()).toContain("已静默");
    await wrapper.find('[data-action="retry"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("重试完成");
  });

  it("ends an active window with If-Match version", async () => {
    let ended = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/maintenance-windows/${WINDOW_ID}/end`)) {
        const headers = new Headers(init?.headers);
        expect(headers.get("If-Match")).toBe("2");
        ended = true;
        return json({ id: WINDOW_ID, state: "ENDED", version: 3 }, 202);
      }
      if (url === `/api/v1/maintenance-windows/${WINDOW_ID}`) {
        if (ended) {
          return json(windowRow({ state: "ENDED", version: 3, targets: [{ ...windowRow().targets[0], applied_state: "EXPIRED", desired_state: "EXPIRED" }] }));
        }
        return json(windowRow());
      }
      if (url.includes("/api/v1/maintenance-windows")) {
        return json({ items: [windowRow()], total: 1, page: 1, page_size: 20, as_of: "2026-12-19T10:05:00Z" });
      }
      return json({}, 404);
    });
    const { wrapper } = await mountMaintenance(fetchMock as unknown as typeof fetch);
    await wrapper.find(`[data-action="detail-${WINDOW_ID}"]`).trigger("click");
    await flushPromises();
    await wrapper.find('[data-action="end"]').trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-field="notice"]').text()).toContain("结束完成");
    expect(wrapper.find('[data-badge="target-state"]').text()).toContain("已解除");
  });
});
