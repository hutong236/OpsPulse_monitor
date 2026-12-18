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

function eventItem(overrides: Record<string, unknown> = {}) {
  return {
    id: EVENT,
    scope_id: SCOPE,
    source_type: "AUTO",
    title: "CpuHigh",
    alertname: "CpuHigh",
    resource_id: null,
    resource_name: null,
    severity: "P1",
    created_severity: "P1",
    lifecycle_status: "FIRING",
    notification_muted: false,
    source_residual: false,
    owner_id: null,
    assignee_id: null,
    created_at: "2026-12-18T00:00:00Z",
    claimed_at: null,
    resolved_at: null,
    closed_at: null,
    last_firing_at: "2026-12-18T00:00:01Z",
    repeat_count: 2,
    version: 1,
    mapping_state: "PENDING_BIND",
    severity_anomaly: false,
    fingerprint: "fp-cpu",
    identity_key: "fp-cpu",
    source_key: "lab.prom",
    ...overrides,
  };
}

function detail() {
  return {
    ...eventItem(),
    description: null,
    labels: { alertname: "CpuHigh", severity: "P1" },
    annotations: { summary: "cpu high" },
    expr_status: "UNAVAILABLE",
    expr: null,
    rule_snapshot: {
      status: "UNAVAILABLE",
      reason: "HISTORICAL_EXPR_UNVERIFIED",
      version_id: null,
      expr: null,
      for_seconds: null,
      labels: null,
    },
  };
}

function page(items = [eventItem()]) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    as_of: "2026-12-18T00:02:00Z",
    business_timezone: "Asia/Shanghai",
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountAlerts(fetchImpl: typeof fetch, path = "/alerts") {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: [{ permission: "alert.read", scope: SCOPE }],
    globalPermissions: ["raw.unbound.read"],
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
  await router.push(path);
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("alert center", () => {
  it("lists severity, status, pending-bind and quarantine from the API", async () => {
    const calls: string[] = [];
    const { wrapper } = await mountAlerts(
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        calls.push(url);
        if (url.includes("/alerts/quarantine")) {
          return json({
            items: [
              {
                id: "00000000-0000-4000-8000-0000000000d1",
                isolation_reason: "severity_conflict",
                severity: "P3",
                original_severity: "P3",
                source_key: "lab.prom",
                alertname: "Level",
                received_at: "2026-12-18T00:03:00Z",
              },
            ],
            as_of: "2026-12-18T00:03:00Z",
          });
        }
        return json(page());
      }),
    );
    expect(wrapper.get("[data-badge=severity]").text()).toContain("P1 紧急");
    expect(wrapper.get("[data-badge=status]").text()).toContain("触发中");
    expect(wrapper.get("[data-badge=mapping]").attributes("data-mapping")).toBe("PENDING_BIND");
    expect(wrapper.get("[data-badge=mapping]").text()).toContain("待绑定");
    expect(wrapper.get("[data-section=quarantine]").text()).toContain("severity_conflict");
    expect(wrapper.text()).toContain("未绑定");
    expect(calls.some((url) => url.includes("/api/v1/alerts?"))).toBe(true);

    await wrapper.get("[data-field=severity]").setValue("P1");
    await flushPromises();
    expect(calls.some((url) => url.includes("severity=P1"))).toBe(true);
    await wrapper.get("[data-field=lifecycle]").setValue("FIRING");
    await flushPromises();
    expect(calls.some((url) => url.includes("lifecycle=FIRING"))).toBe(true);
    await wrapper.get("[data-field=source]").setValue("lab.prom");
    await flushPromises();
    expect(calls.some((url) => url.includes("source=lab.prom"))).toBe(true);
  });

  it("opens detail with annotations, members, timeline and unavailable expr", async () => {
    const { wrapper } = await mountAlerts(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/annotations")) {
        return json({
          event_id: EVENT,
          annotations: { summary: "cpu high" },
          expr_status: "UNAVAILABLE",
          expr: null,
          rule_snapshot: detail().rule_snapshot,
        });
      }
      if (url.includes("/members")) {
        return json({
          items: [
            {
              id: "00000000-0000-4000-8000-0000000000e1",
              source_key: "lab.prom",
              identity_key: "fp-cpu",
              starts_at: "2026-12-18T00:00:00Z",
              starts_at_exact: "2026-12-18T00:00:00Z",
              severity: "P1",
              severity_anomaly: false,
              original_severity: "P1",
              source_state: "ACTIVE",
              resource_id: null,
              last_received_at: "2026-12-18T00:00:01Z",
              resolved_at: null,
              labels: { alertname: "CpuHigh" },
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T00:02:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      if (url.includes("/timeline")) {
        return json({
          items: [
            {
              id: "00000000-0000-4000-8000-0000000000f1",
              seq: 1,
              action: "NEW_EVENT",
              actor_type: "SYSTEM",
              actor_id: null,
              occurred_at: "2026-12-18T00:00:01Z",
              metadata: { raw_id: "raw-1" },
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T00:02:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      if (url.includes("/quarantine")) {
        return json({ items: [], as_of: "2026-12-18T00:02:00Z" });
      }
      if (url.includes(`/alerts/${EVENT}`)) return json(detail());
      return json(page());
    });
    await wrapper.get(`[data-action=open-${EVENT}]`).trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-page=alert-detail]").text()).toContain("CpuHigh");
    expect(wrapper.get("[data-field=repeat-count]").text()).toContain("2");
    expect(wrapper.get("[data-field=fingerprint]").text()).toContain("fp-cpu");
    expect(wrapper.get("[data-field=annotations]").text()).toContain("cpu high");
    expect(wrapper.get("[data-field=expr-status]").attributes("data-expr")).toBe("UNAVAILABLE");
    expect(wrapper.get("[data-field=expr-status]").text()).toContain("不可用");
    expect(wrapper.get("[data-field=member]").text()).toContain("ACTIVE");
    expect(wrapper.get("[data-field=timeline]").text()).toContain("NEW_EVENT");
    expect(wrapper.get("[data-badge=mapping]").text()).toContain("待绑定");
  });

  it("shows the frozen rule expr from the historical snapshot", async () => {
    const frozen = {
      ...detail(),
      expr_status: "VERIFIED",
      expr: "cpu_expr > 90",
      rule_snapshot: {
        status: "VERIFIED",
        reason: "PUBLISHED_VERSION",
        rule_id: "00000000-0000-4000-8000-0000000000d1",
        version_id: "00000000-0000-4000-8000-0000000000d2",
        release_id: "00000000-0000-4000-8000-0000000000d3",
        expr: "cpu_expr > 90",
        severity: "P1",
        for_seconds: 60,
        labels: { severity: "P1" },
      },
    };
    const { wrapper } = await mountAlerts(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/annotations")) {
        return json({
          event_id: EVENT,
          annotations: { summary: "cpu high" },
          expr_status: "VERIFIED",
          expr: "cpu_expr > 90",
          rule_snapshot: frozen.rule_snapshot,
        });
      }
      if (url.includes("/members")) {
        return json({
          items: [],
          total: 0,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T00:02:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      if (url.includes("/timeline") || url.includes("/quarantine")) {
        return json({
          items: [],
          total: 0,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T00:02:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      if (url.includes(`/alerts/${EVENT}`)) return json(frozen);
      return json(page());
    });
    await wrapper.get(`[data-action=open-${EVENT}]`).trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field=expr-status]").attributes("data-expr")).toBe("VERIFIED");
    expect(wrapper.get("[data-field=expr-status]").text()).toContain("cpu_expr > 90");
    expect(wrapper.get("[data-field=rule-severity]").text()).toContain("P1");
    expect(wrapper.get("[data-field=rule-for]").text()).toContain("60");
  });
});
