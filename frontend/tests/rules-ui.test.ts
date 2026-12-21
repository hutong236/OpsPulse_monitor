import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { useSessionStore } from "../src/stores/session";

const SCOPE = "00000000-0000-4000-8000-0000000000a1";
const RULE = "00000000-0000-4000-8000-0000000000c1";
const VERSION_1 = "00000000-0000-4000-8000-0000000000d1";
const VERSION_2 = "00000000-0000-4000-8000-0000000000d2";
const PROM = "00000000-0000-4000-8000-0000000000e1";
const RESOURCE = "00000000-0000-4000-8000-0000000000f1";

function rule(overrides: Record<string, unknown> = {}) {
  return {
    id: RULE,
    scope_id: SCOPE,
    name: "cpu-high",
    stable_alertname: "op_000000000000400080000000000000c1",
    enabled: true,
    latest_version: 2,
    draft_version_id: VERSION_2,
    version: 2,
    mode: "THRESHOLD",
    metric: "cpu",
    operator: ">",
    threshold: "90",
    expr: "cpu_expr > 90",
    for_seconds: 60,
    severity: "P1",
    labels: {},
    annotations: {},
    rendered_labels: { severity: "P1" },
    rendered_annotations: { platform_rule_version: "2" },
    aggregation_label: null,
    resource_ids: [RESOURCE],
    target_prom_ids: [PROM],
    preview_hash: "abc123",
    applied_versions: [{ prom_id: PROM, version_id: null, desired_version_id: null }],
    ...overrides,
  };
}

function page(items = [rule()]) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    as_of: "2026-12-18T00:00:00Z",
    business_timezone: "Asia/Shanghai",
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": "c869a915-e8e6-40a2-91ea-329e753da934" },
  });
}

async function mountRules(fetchImpl: typeof fetch, promql = true, extra: string[] = []) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  const grants = [{ permission: "rule.manage", scope: SCOPE }];
  if (promql) grants.push({ permission: "rule.promql", scope: SCOPE });
  for (const permission of extra) grants.push({ permission, scope: SCOPE });
  session.snapshot = {
    status: "authenticated",
    subject: "规则管理员",
    grants,
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/settings/rules");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return wrapper;
}

describe("rules page", () => {
  it("lists drafts and shows preview hash with an explicit no-data state", async () => {
    const calls: string[] = [];
    const wrapper = await mountRules(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.includes("/preview")) {
          return json({
            canonical_expr: "cpu_expr > 90",
            matched_resource_count: 1,
            matched_target_count: 1,
            samples: [],
            sample_state: "NO_DATA",
            normalized_diff: [],
            warnings: [{ code: "NO_DATA", message: "Prometheus 没有返回样本，这不是正常值" }],
            preview_hash: "hash-no-data",
            expires_at: "2026-12-18T00:15:00Z",
            config_revisions: [],
            stable_alertname: null,
          });
        }
        return json(page());
      }),
    );
    expect(wrapper.text()).toContain("cpu-high");
    expect(wrapper.text()).toContain("op_000000000000400080000000000000c1");
    expect(wrapper.text()).toContain("P1");
    await wrapper.get("[data-action='open-00000000-0000-4000-8000-0000000000c1']").trigger("click");
    await flushPromises();
    // 编辑回显：范围选择锁定为规则所属范围且按名称显示，不得借编辑移动对象
    const editorSelect = wrapper.get("[data-field='scope-id']");
    expect(editorSelect.attributes("disabled")).toBeDefined();
    expect(editorSelect.text()).toContain("订单系统");
    await wrapper.get("[data-field='scope-id']").setValue(SCOPE);
    await wrapper.get("[data-field='name']").setValue("cpu-high");
    await wrapper.get("[data-field='prom-ids']").setValue(PROM);
    await wrapper.get("[data-field='resource-ids']").setValue(RESOURCE);
    await wrapper.get("[data-action='preview-rule']").trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field='sample-state']").text()).toBe("NO_DATA");
    expect(wrapper.get("[data-field='no-data']").text()).toContain("无样本");
    expect(wrapper.get("[data-field='preview-hash']").text()).toBe("hash-no-data");
    expect(calls.some((call) => call.includes("/api/v1/rules/preview"))).toBe(true);
  });

  it("compares two versions from the API", async () => {
    const wrapper = await mountRules(
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/versions")) {
          return json({
            items: [
              {
                id: VERSION_2,
                rule_id: RULE,
                scope_id: SCOPE,
                number: 2,
                name: "cpu-high",
                mode: "THRESHOLD",
                metric: "cpu",
                operator: ">",
                threshold: "80",
                expr: "cpu_expr > 80",
                for_seconds: 60,
                severity: "P1",
                labels: {},
                annotations: {},
                rendered_labels: {},
                rendered_annotations: {},
                aggregation_label: null,
                enabled: false,
                resource_ids: [RESOURCE],
                target_prom_ids: [PROM],
                content_hash: "b",
                author_id: SCOPE,
                created_at: "2026-12-18T00:01:00Z",
              },
              {
                id: VERSION_1,
                rule_id: RULE,
                scope_id: SCOPE,
                number: 1,
                name: "cpu-high",
                mode: "THRESHOLD",
                metric: "cpu",
                operator: ">",
                threshold: "90",
                expr: "cpu_expr > 90",
                for_seconds: 60,
                severity: "P1",
                labels: {},
                annotations: {},
                rendered_labels: {},
                rendered_annotations: {},
                aggregation_label: null,
                enabled: true,
                resource_ids: [RESOURCE],
                target_prom_ids: [PROM],
                content_hash: "a",
                author_id: SCOPE,
                created_at: "2026-12-18T00:00:00Z",
              },
            ],
            total: 2,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:02:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        if (url.includes("/diff")) {
          return json({
            left_version_id: VERSION_1,
            right_version_id: VERSION_2,
            changes: [{ field: "expr", left: "cpu_expr > 90", right: "cpu_expr > 80" }],
          });
        }
        return json(page());
      }),
    );
    await wrapper.get("[data-action='open-00000000-0000-4000-8000-0000000000c1']").trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field='versions']").text()).toContain("cpu_expr > 90");
    expect(wrapper.get("[data-field='versions']").text()).toContain("cpu_expr > 80");
    await wrapper.get("[data-field='diff-left']").setValue(VERSION_1);
    await wrapper.get("[data-field='diff-right']").setValue(VERSION_2);
    await wrapper.get("[data-action='compare-versions']").trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field='diff']").text()).toContain("expr: cpu_expr > 90 -> cpu_expr > 80");
  });

  it("patches an existing draft without scope_id and keeps custom labels", async () => {
    const patches: Record<string, unknown>[] = [];
    const existing = rule({
      labels: { team: "lab" },
      annotations: { summary: "CPU 高" },
    });
    const wrapper = await mountRules(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        if (method === "PATCH") {
          patches.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return json(existing);
        }
        if (url.includes("/versions")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:02:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json(page([existing]));
      }),
    );
    await wrapper.get(`[data-action='open-${RULE}']`).trigger("click");
    await flushPromises();
    await wrapper.get("[data-field='threshold']").setValue("80");
    await wrapper.get("[data-form='rule-editor']").trigger("submit");
    await flushPromises();
    expect(patches).toHaveLength(1);
    const body = patches[0] ?? {};
    expect(body).not.toHaveProperty("scope_id");
    expect(body).not.toHaveProperty("rule_id");
    expect(body.threshold).toBe("80");
    expect(body.labels).toEqual({ team: "lab" });
    expect(body.annotations).toEqual({ summary: "CPU 高" });
    expect(body.labels).not.toEqual({});
    expect(body.annotations).not.toEqual({});
  });

  it("keeps the saved version for the next edit", async () => {
    const matches: string[] = [];
    let listedVersion = 2;
    const wrapper = await mountRules(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "PATCH") {
        matches.push(String(new Headers(init?.headers).get("If-Match")));
        listedVersion = 3;
        return json(rule({ version: 3 }));
      }
      if (url.includes("/versions")) {
        return json({
          items: [],
          total: 0,
          page: 1,
          page_size: 20,
          as_of: "2026-12-18T00:02:00Z",
          business_timezone: "Asia/Shanghai",
        });
      }
      return json(page([rule({ version: listedVersion })]));
    });
    await wrapper.get(`[data-action='open-${RULE}']`).trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='rule-editor']").trigger("submit");
    await flushPromises();
    await wrapper.get("[data-form='rule-editor']").trigger("submit");
    await flushPromises();
    expect(matches).toEqual(["2", "3"]);
  });

  it("publishes, shows per-target status, rolls back and reconciles", async () => {
    const calls: string[] = [];
    const release = {
      id: "00000000-0000-4000-8000-0000000000aa",
      scope_id: SCOPE,
      rule_id: RULE,
      release_type: "publish",
      target_version_id: VERSION_2,
      previous_release_id: null,
      artifact_sha256: "a".repeat(64),
      status: "UNKNOWN",
      requested_by: SCOPE,
      created_at: "2026-12-18T00:03:00Z",
      rule_version: 3,
      targets: [
        {
          prom_id: PROM,
          status: "UNKNOWN",
          observed_hash: null,
          fence_token: 1,
          error_code: "UNCONFIRMED",
          error_message: "无法确认",
          started_at: "2026-12-18T00:03:00Z",
          finished_at: "2026-12-18T00:03:01Z",
          artifact_sha256: "b".repeat(64),
          marker: "c".repeat(64),
        },
      ],
    };
    const wrapper = await mountRules(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        calls.push(`${method} ${url}`);
        if (url.includes("/releases?") || url.endsWith("/releases")) {
          return json({
            items: [release],
            total: 1,
            page: 1,
            page_size: 5,
            as_of: "2026-12-18T00:03:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        if (method === "POST" && url.includes("/publish")) {
          return json(release);
        }
        if (method === "POST" && url.includes("/rollback")) {
          return json({ ...release, release_type: "rollback", status: "APPLIED" });
        }
        if (method === "POST" && url.includes("/reconcile")) {
          return json({
            ...release,
            status: "APPLIED",
            targets: [{ ...release.targets[0], status: "APPLIED", error_code: null }],
          });
        }
        if (url.includes("/versions")) {
          return json({
            items: [
              {
                id: VERSION_2,
                rule_id: RULE,
                scope_id: SCOPE,
                number: 2,
                name: "cpu-high",
                mode: "THRESHOLD",
                metric: "cpu",
                operator: ">",
                threshold: "80",
                expr: "cpu_expr > 80",
                for_seconds: 60,
                severity: "P1",
                labels: {},
                annotations: {},
                rendered_labels: {},
                rendered_annotations: {},
                aggregation_label: null,
                enabled: true,
                resource_ids: [RESOURCE],
                target_prom_ids: [PROM],
                content_hash: "b",
                author_id: SCOPE,
                created_at: "2026-12-18T00:01:00Z",
              },
              {
                id: VERSION_1,
                rule_id: RULE,
                scope_id: SCOPE,
                number: 1,
                name: "cpu-high",
                mode: "THRESHOLD",
                metric: "cpu",
                operator: ">",
                threshold: "90",
                expr: "cpu_expr > 90",
                for_seconds: 60,
                severity: "P1",
                labels: {},
                annotations: {},
                rendered_labels: {},
                rendered_annotations: {},
                aggregation_label: null,
                enabled: true,
                resource_ids: [RESOURCE],
                target_prom_ids: [PROM],
                content_hash: "a",
                author_id: SCOPE,
                created_at: "2026-12-18T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:02:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json(page());
      },
      true,
      ["release.manage"],
    );
    await wrapper.get(`[data-action='open-${RULE}']`).trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field='release-status']").text()).toContain("UNKNOWN");
    expect(wrapper.get("[data-field='release-target']").attributes("data-status")).toBe("UNKNOWN");
    await wrapper.get("[data-action='publish-rule']").trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='confirm']").trigger("submit");
    await flushPromises();
    await wrapper.get("[data-action='rollback-rule']").trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='confirm']").trigger("submit");
    await flushPromises();
    await wrapper.get("[data-action='reconcile-release']").trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='confirm']").trigger("submit");
    await flushPromises();
    expect(calls.some((call) => call.includes("/publish"))).toBe(true);
    expect(calls.some((call) => call.includes("/rollback"))).toBe(true);
    expect(calls.some((call) => call.includes("/reconcile"))).toBe(true);
    expect(wrapper.get("[data-field='release-status']").text()).toContain("APPLIED");
  });

  it("refreshes If-Match after a failed publish bumps the rule version", async () => {
    const matches: string[] = [];
    let listedVersion = 2;
    const wrapper = await mountRules(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        if (method === "POST" && url.includes("/publish")) {
          matches.push(String(new Headers(init?.headers).get("If-Match")));
          if (matches.length === 1) {
            listedVersion = 3;
            return json(
              {
                code: "VERIFY_FAILED",
                message: "核验失败",
                request_id: "c869a915-e8e6-40a2-91ea-329e753da934",
                details: {},
              },
              409,
            );
          }
          return json({
            id: "00000000-0000-4000-8000-0000000000aa",
            scope_id: SCOPE,
            rule_id: RULE,
            release_type: "publish",
            target_version_id: VERSION_2,
            previous_release_id: null,
            artifact_sha256: "a".repeat(64),
            status: "APPLIED",
            requested_by: SCOPE,
            created_at: "2026-12-18T00:03:00Z",
            rule_version: 4,
            targets: [],
          });
        }
        if (url.includes("/versions") || url.includes("/releases")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:02:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json(page([rule({ version: listedVersion })]));
      },
      true,
      ["release.manage"],
    );
    await wrapper.get(`[data-action='open-${RULE}']`).trigger("click");
    await flushPromises();
    await wrapper.get("[data-action='publish-rule']").trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='confirm']").trigger("submit");
    await flushPromises();
    await wrapper.get("[data-action='publish-rule']").trigger("click");
    await flushPromises();
    await wrapper.get("[data-form='confirm']").trigger("submit");
    await flushPromises();
    expect(matches).toEqual(["2", "3"]);
  });

  it("keeps advanced PromQL closed without the separate permission", async () => {
    const wrapper = await mountRules(vi.fn(async () => json(page([]))), false);
    const option = wrapper.get("[data-field='mode'] option[value='PROMQL']");
    expect(option.attributes("disabled")).toBeDefined();
    expect(wrapper.get("[data-field='promql-gate']").text()).toContain("单独授权");
  });
});
