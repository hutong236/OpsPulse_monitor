import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";

import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import IntegrationsView from "../src/domains/integrations/IntegrationsView.vue";
import { useSessionStore } from "../src/stores/session";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";
const SCOPE = "00000000-0000-4000-8000-0000000000a1";
const CLUSTER = "00000000-0000-4000-8000-0000000000c1";

function cluster(status = "REGISTERED") {
  return {
    id: CLUSTER,
    logical_source_id: "lab.prom",
    name: "实验室集群",
    query_endpoint: "https://10.12.0.12:19090",
    credential_ref: null,
    adapter_type: "file",
    config_epoch: 3,
    ready_epoch: status === "READY" ? 3 : null,
    status,
    scrape_interval_seconds: 15,
    version: 4,
    scope_ids: [SCOPE],
    checks: [],
    config_state: {
      fence: 1,
      blocked: false,
      state: "IDLE",
      applied_revision: 0,
      desired_revision: 0,
    },
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

describe("prometheus integration page", () => {
  it("registers a cluster and shows epoch", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; match: string | null }> = [];
    const api = createApiClient({
      csrfToken: () => "csrf-token",
      fetchImpl: vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({
          url,
          method,
          body,
          match: new Headers(init?.headers).get("If-Match"),
        });
        if (method === "POST" && url.endsWith("/integrations/prometheus")) {
          return json(cluster(), 201);
        }
        return json({
          items: [cluster()],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-17T00:00:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }),
    });
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "接入管理员",
      grants: [{ permission: "integration.manage", scope: SCOPE }],
      businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
      csrfToken: "csrf-token",
    };
    const wrapper = mount(IntegrationsView, {
      global: { plugins: [pinia], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    expect(wrapper.text()).toContain("实验室集群");
    expect(wrapper.text()).toContain("epoch 3");
    expect(wrapper.text()).toContain("未就绪");

    await wrapper.get("select[name='scope_id']").setValue(SCOPE);
    await wrapper.get("input[name='logical_source_id']").setValue("lab.prom");
    await wrapper.get("input[name='cluster_name']").setValue("实验室集群");
    await wrapper.get("input[name='query_endpoint']").setValue("https://10.12.0.12:19090");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    const posted = calls.find((call) => call.method === "POST");
    expect(posted?.body).toMatchObject({
      scope_id: SCOPE,
      logical_source_id: "lab.prom",
      query_endpoint: "https://10.12.0.12:19090",
      scrape_interval_seconds: 15,
    });
  });

  it("shows mapping conflict and stale epoch, then publishes with the current epoch", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; match: string | null }> = [];
    const api = createApiClient({
      csrfToken: () => "csrf-token",
      fetchImpl: vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({
          url,
          method,
          body,
          match: new Headers(init?.headers).get("If-Match"),
        });
        if (url.endsWith("/mappings") && method === "POST") {
          return json(
            {
              code: "MAPPING_CONFLICT",
              message: "同源目标映射冲突",
              request_id: REQUEST_ID,
              details: { job: "node", instance: "10.12.0.12:19100" },
            },
            409,
          );
        }
        if (url.endsWith("/check") && method === "POST") {
          return json(
            {
              code: "STALE_EPOCH",
              message: "检查代次已过期",
              request_id: REQUEST_ID,
              details: { config_epoch: 4, expected_epoch: 3 },
            },
            409,
          );
        }
        if (url.endsWith("/publish") && method === "POST") {
          return json(cluster("READY"));
        }
        if (url.endsWith("/targets") && method === "POST") {
          return json(
            {
              id: "00000000-0000-4000-8000-0000000000d1",
              prom_id: CLUSTER,
              scope_id: SCOPE,
              job: "node",
              instance: "10.12.0.12:19100",
              enabled: true,
              version: 1,
              mapping: null,
            },
            201,
          );
        }
        if (url.includes("/targets")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-17T00:00:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json({
          items: [cluster()],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-17T00:00:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }),
    });
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    session.snapshot = {
      status: "authenticated",
      subject: "接入管理员",
      grants: [{ permission: "integration.manage", scope: SCOPE }],
      businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
      csrfToken: "csrf-token",
    };
    const wrapper = mount(IntegrationsView, {
      global: { plugins: [pinia], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    await wrapper.get("li button").trigger("click");
    await flushPromises();
    await wrapper.get("select[name='scope_id']").setValue(SCOPE);
    await wrapper.get("input[name='instance']").setValue("10.12.0.12:19100");
    const mappingForm = wrapper.findAll("form").at(2);
    expect(mappingForm).toBeTruthy();
    await mappingForm?.trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("MAPPING_CONFLICT");

    const check = wrapper.findAll("button").find((button) => button.text() === "核验 连通性");
    await check?.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("STALE_EPOCH");

    const publish = wrapper.findAll("button").find((button) => button.text() === "发布并核验");
    await publish?.trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    const posted = calls.find((call) => call.url.endsWith("/publish"));
    expect(posted?.body).toEqual({ expected_epoch: 3, expected_revision: 0 });
    expect(posted?.match).toBe("4");
  });
});

const AM = "00000000-0000-4000-8000-0000000000a2";

function alertmanager(status = "REGISTERED") {
  return {
    id: AM,
    name: "实验室 AM",
    api_endpoint: "https://10.14.0.14:19093",
    credential_ref: null,
    config_epoch: 2,
    ready_epoch: null,
    status,
    version: 5,
    scope_ids: [SCOPE],
    prom_ids: [CLUSTER],
  };
}

describe("alertmanager integration page", () => {
  it("shows token rotation once and the test receipt status", async () => {
    const calls: Array<{ url: string; method: string; body: unknown; match: string | null }> = [];
    const api = createApiClient({
      csrfToken: () => "csrf-token",
      fetchImpl: vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({
          url,
          method,
          body,
          match: new Headers(init?.headers).get("If-Match"),
        });
        if (url.includes("/integrations/alertmanager") && method === "GET" && !url.includes("/test-receipts")) {
          return json({
            items: [alertmanager()],
            total: 1,
            page: 1,
            page_size: 20,
            as_of: "2026-12-17T00:00:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        if (url.endsWith("/rotate-token") && method === "POST") {
          return json({
            token_once: "shown-once-token",
            expires_old_at: "2026-12-17T00:05:00Z",
            version: 6,
            config_epoch: 3,
          });
        }
        if (url.endsWith("/test-receipts") && method === "GET") {
          return json({
            items: [
              {
                id: "00000000-0000-4000-8000-0000000000e1",
                prom_id: CLUSTER,
                config_epoch: 2,
                status: "RECEIVED",
                created_at: "2026-12-17T00:00:00Z",
                received_at: "2026-12-17T00:00:02Z",
              },
            ],
          });
        }
        if (url.includes("/integrations/prometheus") && method === "GET" && !url.includes("/targets")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-17T00:00:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json({ items: [] });
      }),
    });
    const wrapper = mount(IntegrationsView, {
      global: { plugins: [createPinia()], provide: { [apiClientKey as symbol]: api } },
    });
    await flushPromises();
    expect(wrapper.text()).toContain("实验室 AM");
    expect(wrapper.text()).toContain("am epoch 2");
    const choose = wrapper.findAll("button").find((button) => button.text() === "实验室 AM");
    await choose?.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("RECEIVED");
    const rotate = wrapper.findAll("button").find((button) => button.text() === "轮换 token");
    await rotate?.trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-testid='token-once']").text()).toContain("shown-once-token");
    const posted = calls.find((call) => call.url.endsWith("/rotate-token"));
    expect(posted?.body).toEqual({ overlap_seconds: 300, reason: "页面轮换" });
    expect(posted?.match).toBe("5");
    const isolate = wrapper.findAll("button").find((button) => button.text() === "隔离");
    expect(isolate).toBeTruthy();
  });
});
