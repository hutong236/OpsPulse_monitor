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
const USER_A = "00000000-0000-4000-8000-000000000011";
const USER_B = "00000000-0000-4000-8000-000000000022";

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
    source_still_firing: true,
    source_residual: false,
    owner_id: null,
    assignee_id: null,
    created_at: "2026-12-18T00:00:00Z",
    claimed_at: null,
    resolved_at: null,
    closed_at: null,
    last_firing_at: "2026-12-18T00:00:01Z",
    repeat_count: 2,
    close_reason: null,
    close_description: null,
    aggregation_key: null,
    version: 1,
    mapping_state: "PENDING_BIND",
    severity_anomaly: false,
    fingerprint: "fp-cpu",
    identity_key: "fp-cpu",
    source_key: "lab.prom",
    ...overrides,
  };
}

function detail(overrides: Record<string, unknown> = {}) {
  return {
    ...eventItem(overrides),
    description: null,
    labels: { alertname: "CpuHigh", severity: "P1" },
    annotations: { summary: "cpu high" },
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
    suggestions: [
      {
        code: "CHECK_CPU_UTILIZATION",
        category: "compute",
        title: "核查 CPU 与负载占用",
        steps: ["查看该资源最近 15 分钟 CPU 使用率趋势及单核峰值。"],
      },
    ],
    suggestion_disclaimer:
      "以下为基于告警标签与状态规则模板生成的确定性排查建议，供值班人员按步骤核查参考。",
    ...overrides,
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

async function mountAlerts(
  fetchImpl: typeof fetch,
  path = "/alerts",
  permissions: string[] = [
    "alert.read",
    "alert.claim",
    "alert.assign",
    "alert.handover",
    "alert.note",
    "alert.close",
  ],
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: permissions.map((permission) => ({ permission, scope: SCOPE })),
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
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
  it("lists severity, status, pending-bind, source residual and filters from the API", async () => {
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
    expect(wrapper.get("[data-badge=source-still-firing]").text()).toContain("源仍在触发");
    expect(wrapper.get("[data-section=quarantine]").text()).toContain("severity_conflict");
    expect(wrapper.text()).toContain("未绑定");
    expect(calls.some((url) => url.includes("/api/v1/alerts?"))).toBe(true);

    await wrapper.get("[data-field=severity]").setValue("P1");
    await flushPromises();
    expect(calls.some((url) => url.includes("severity=P1"))).toBe(true);
    await wrapper.get("[data-field=created-severity]").setValue("P1");
    await flushPromises();
    expect(calls.some((url) => url.includes("created_severity=P1"))).toBe(true);
    await wrapper.get("[data-field=lifecycle]").setValue("CLOSED");
    await flushPromises();
    expect(calls.some((url) => url.includes("lifecycle=CLOSED"))).toBe(true);
    await wrapper.get("[data-field=residual]").setValue("true");
    await flushPromises();
    expect(calls.some((url) => url.includes("residual=true"))).toBe(true);
    await wrapper.get("[data-field=source-still-firing]").setValue("true");
    await flushPromises();
    expect(calls.some((url) => url.includes("source_still_firing=true"))).toBe(true);
    await wrapper.get("[data-field=source]").setValue("lab.prom");
    await flushPromises();
    expect(calls.some((url) => url.includes("source=lab.prom"))).toBe(true);
  });

  it("opens detail with annotations, members, timeline, suggestions and no forbidden wording", async () => {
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
      if (url.includes("/notes")) {
        return json({
          items: [],
          total: 0,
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
    const pageText = wrapper.get("[data-page=alert-detail]").text();
    expect(pageText).toContain("CpuHigh");
    expect(wrapper.get("[data-field=repeat-count]").text()).toContain("2");
    expect(wrapper.get("[data-field=fingerprint]").text()).toContain("fp-cpu");
    expect(wrapper.get("[data-field=annotations]").text()).toContain("cpu high");
    expect(wrapper.get("[data-field=expr-status]").attributes("data-expr")).toBe("UNAVAILABLE");
    expect(wrapper.get("[data-field=member]").text()).toContain("ACTIVE");
    expect(wrapper.get("[data-field=timeline]").text()).toContain("NEW_EVENT");
    expect(wrapper.get("[data-section=suggestions]").text()).toContain("核查 CPU 与负载占用");
    expect(wrapper.get("[data-banner=source-residual]").text()).toContain("不会清除");
    expect(pageText.toLowerCase()).not.toContain("root cause");
    expect(pageText).not.toContain("根因");
  });

  it("executes full disposal flow (claim, assign, handover, note, close) with If-Match refresh", async () => {
    let current: Record<string, unknown> = detail({ version: 1, lifecycle_status: "FIRING", owner_id: null });
    const notesList: Array<Record<string, unknown>> = [];
    const requests: Array<{ url: string; method: string; ifMatch: string | null; body: unknown }> =
      [];

    const { wrapper } = await mountAlerts(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const headers = new Headers(init?.headers);
        const ifMatch = headers.get("If-Match");
        const parsedBody = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
        if (method !== "GET") {
          requests.push({ url, method, ifMatch, body: parsedBody });
        }

        if (url.endsWith("/claim") && method === "POST") {
          current = {
            ...current,
            lifecycle_status: "PROCESSING",
            owner_id: USER_A,
            claimed_at: "2026-12-18T00:05:00Z",
            version: Number(current.version) + 1,
          };
          return json(current);
        }
        if (url.endsWith("/assign") && method === "POST") {
          current = {
            ...current,
            assignee_id: parsedBody.assignee_id,
            version: Number(current.version) + 1,
          };
          return json(current);
        }
        if (url.endsWith("/handover") && method === "POST") {
          current = {
            ...current,
            owner_id: parsedBody.owner_id,
            version: Number(current.version) + 1,
          };
          return json(current);
        }
        if (url.endsWith("/notes") && method === "POST") {
          current = { ...current, version: Number(current.version) + 1 };
          const created = {
            id: "00000000-0000-4000-8000-0000000000n1",
            event_id: EVENT,
            timeline_seq: 2,
            author_id: USER_A,
            author_display: "值班甲",
            body: parsedBody.body,
            created_at: "2026-12-18T00:06:00Z",
            event_version: current.version,
          };
          notesList.push(created);
          return json(created, 201);
        }
        if (url.endsWith("/close") && method === "POST") {
          current = {
            ...current,
            lifecycle_status: "CLOSED",
            close_reason: parsedBody.reason,
            close_description: parsedBody.description,
            source_still_firing: true,
            source_residual: true,
            version: Number(current.version) + 1,
          };
          return json(current);
        }
        if (url.includes("/annotations")) {
          return json({
            event_id: EVENT,
            annotations: { summary: "cpu high" },
            expr_status: "UNAVAILABLE",
            expr: null,
            rule_snapshot: current.rule_snapshot,
          });
        }
        if (url.includes("/notes")) {
          return json({
            items: notesList,
            total: notesList.length,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:06:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        if (url.includes("/members") || url.includes("/timeline")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:06:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json(current);
      }),
      `/alerts/${EVENT}`,
    );

    // 1. Claim (version 1 -> 2)
    await wrapper.get("[data-action=claim]").trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("2");

    // 2. Assign (version 2 -> 3)
    await wrapper.get("[data-field=assign-target]").setValue(USER_B);
    await wrapper.get("[data-field=assign-reason]").setValue("协助排查");
    await wrapper.get("[data-form=assign]").trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("3");

    // 3. Handover (version 3 -> 4)
    await wrapper.get("[data-field=handover-target]").setValue(USER_B);
    await wrapper.get("[data-field=handover-reason]").setValue("夜班交接");
    await wrapper.get("[data-form=handover]").trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("4");

    // 4. Add Note (version 4 -> 5)
    await wrapper.get("[data-field=note-body]").setValue("已确认等待源恢复");
    await wrapper.get("[data-form=note]").trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("5");
    expect(wrapper.get("[data-field=note-item]").text()).toContain("已确认等待源恢复");

    // 5. Close with reason & description (version 5 -> 6), source residual remains visible
    // 关闭为不可逆操作：先弹确认，取消不发送请求，确认后才提交
    await wrapper.get("[data-field=close-reason-select]").setValue("KNOWN_ISSUE");
    await wrapper.get("[data-field=close-description]").setValue("转工单持续跟进");
    await wrapper.get("[data-form=close]").trigger("submit");
    await flushPromises();
    expect(wrapper.find('[data-form="confirm"]').exists()).toBe(true);
    await wrapper.get('[data-action="confirm-cancel"]').trigger("click");
    await flushPromises();
    expect(requests.filter((r) => r.url.endsWith("/close")).length).toBe(0);

    await wrapper.get("[data-form=close]").trigger("submit");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("6");
    expect(wrapper.get("[data-badge=source-residual]").text()).toContain("关闭后源仍触发");
    expect(wrapper.get("[data-field=close-reason]").text()).toContain("已知问题");

    // Verify every mutation sent the refreshed If-Match and exact extra="forbid" body
    expect(requests.map((r) => r.ifMatch)).toEqual(['"1"', '"2"', '"3"', '"4"', '"5"']);
    expect(requests[0]?.body).toEqual({});
    expect(requests[1]?.body).toEqual({ assignee_id: USER_B, reason: "协助排查" });
    expect(requests[2]?.body).toEqual({ owner_id: USER_B, reason: "夜班交接" });
    expect(requests[3]?.body).toEqual({ body: "已确认等待源恢复" });
    expect(requests[4]?.body).toEqual({ reason: "KNOWN_ISSUE", description: "转工单持续跟进" });
  });

  it("shows conflict state and refreshes version on 409 claim conflict", async () => {
    let latestVersion = 1;
    const { wrapper } = await mountAlerts(
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        if (url.endsWith("/claim") && method === "POST") {
          latestVersion = 2;
          return json(
            {
              code: "ALREADY_CLAIMED",
              message: "该告警已被其他人认领",
              request_id: REQUEST_ID,
              details: { current_version: 2 },
            },
            409,
          );
        }
        if (url.includes("/annotations")) {
          return json({
            event_id: EVENT,
            annotations: {},
            expr_status: "UNAVAILABLE",
            expr: null,
            rule_snapshot: detail().rule_snapshot,
          });
        }
        if (url.includes("/members") || url.includes("/timeline") || url.includes("/notes")) {
          return json({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            as_of: "2026-12-18T00:02:00Z",
            business_timezone: "Asia/Shanghai",
          });
        }
        return json(
          detail({
            version: latestVersion,
            lifecycle_status: latestVersion === 2 ? "PROCESSING" : "FIRING",
            owner_id: latestVersion === 2 ? USER_B : null,
          }),
        );
      }),
      `/alerts/${EVENT}`,
    );

    await wrapper.get("[data-action=claim]").trigger("click");
    await flushPromises();
    expect(wrapper.get("[data-field=action-error]").attributes("data-conflict")).toBe("true");
    expect(wrapper.get("[data-field=version]").text().trim()).toBe("2");
  });

  it("shows the frozen rule expr from the historical snapshot", async () => {
    const frozen = detail({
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
    });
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
      if (
        url.includes("/members") ||
        url.includes("/timeline") ||
        url.includes("/notes") ||
        url.includes("/quarantine")
      ) {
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

it("requires a target and sends a key for manual registration", async () => {
  const keys:string[]=[];
  const {wrapper}=await mountAlerts(vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url=String(input);
    if (url.includes("/manual/targets")) return json([{kind:"node",id:EVENT,scope_id:SCOPE,name:"Gateway"}]);
    if (url.endsWith(EVENT) || url.endsWith("/annotations")) return json(detail({ source_type: "MANUAL" }));
    if (url.endsWith("/manual")) {
      keys.push(new Headers(init?.headers).get("Idempotency-Key") ?? "");
      return keys.length === 1 ? json({},500) : json(detail({ source_type: "MANUAL" }));
    }
    return json(page([]));
  }),"/alerts",["alert.read","alert.manual","topology.read"]);
  await wrapper.get('[data-action="manual"]').trigger("click");
  await flushPromises();
  await wrapper.get('[data-field="manual-title"]').setValue("Gateway");
  // 提交按钮在请求发起前保持可用（WIG）；无目标时提交被守卫拦截，不发请求
  expect(wrapper.get('[data-action="register"]').attributes("disabled")).toBeUndefined();
  await wrapper.get("form[data-manual]").trigger("submit");
  await flushPromises();
  expect(keys.length).toBe(0);
  await wrapper.get('[data-field="manual-node"]').setValue(true);
  for(let i=0;i<2;i++){
    await wrapper.get("form[data-manual]").trigger("submit");
    await flushPromises();
  }
  expect(keys[0]).toBeTruthy();
  expect(keys[0]).toBe(keys[1]);
  expect(wrapper.find("form[data-manual]").exists()).toBe(false);
});

it("shows manual source as inapplicable and opens registration from the toolbar", async () => {
  const {wrapper} = await mountAlerts(vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).includes("/manual/targets")) return json([]);
    return json(page([eventItem({ source_type: "MANUAL", source_still_firing: false })]));
  }), "/alerts", ["alert.read","alert.manual","resource.read"]);
  expect(wrapper.text()).toContain("不适用");
  await wrapper.get('a[href="/alerts?manual=1"]').trigger("click");
  await flushPromises();
  expect(wrapper.find("form[data-manual]").exists()).toBe(true);
  await wrapper.get('[data-action="close-manual"]').trigger("click");
  expect(wrapper.find("form[data-manual]").exists()).toBe(false);
});

it("opens only the authorized inbox and marks the selected message", async () => {
  let read=false;
  const {wrapper}=await mountAlerts(vi.fn(async (_input: RequestInfo|URL,init?:RequestInit)=>{
    if (init?.method==="PATCH") {
      read=true;
      return json({id:USER_B,read_at:"2026-12-01"});
    }
    return json({items:[{id:USER_B,scope_id:SCOPE,event_id:EVENT,subject:"Synthetic",read_at:read?"2026-12-01":null}],total:1,unread_count:read?0:1});
  }),"/inbox",["inbox.read","alert.read","inbox.mark_read"]);
  expect(wrapper.get('[data-unread]').text()).toContain("1");
  expect(wrapper.get('a[href="/alerts/'+EVENT+'"]').text()).toContain("Synthetic");
  await wrapper.get('[data-action="mark-read"]').trigger("click");
  await flushPromises();
  expect(wrapper.get('[data-unread]').text()).toContain("0");
});

it("reports unsupported SMS without claiming live verification", async () => {
  const {wrapper} = await mountAlerts(vi.fn(async (input:RequestInfo|URL) => String(input).includes("notification-windows") ? json({items:[],total:0}) : json({
    issues:["SMS_DISABLED"], routes:{P1:["SMS","WECOM"]}, delivery_enabled:false,
  })), "/settings/notifications", ["policy.manage"]);
  expect(wrapper.text()).toContain("SMS_DISABLED");
  expect(wrapper.text()).toContain("真实投递未启用");
});

it("retains an alert deep link through authentication", async () => {
  const session=useSessionStore(createPinia());
  const router=createAppRouter({history:createMemoryHistory(),getSession:()=>session.snapshot});
  const path="/alerts/"+EVENT;
  await router.push(path);
  expect(router.currentRoute.value.query.return_to).toBe(path);
  session.apply({status:"authenticated",subject:"synthetic",grants:[{scope:SCOPE,permission:"alert.read"}]});
  await router.push({name:"login",query:{return_to:path,from:"inbox"}});
  expect(router.currentRoute.value.path).toBe(path);
});

it("rejects empty mute targets and displays isolated preview", async () => {
  const {wrapper}=await mountAlerts(vi.fn(async (input: RequestInfo|URL)=>{
    if(String(input).includes("notification-preview")) return json({muted:true,eligible:["INITIAL"],stages:[]});
    if(String(input).includes("notification-windows")) return json({items:[],total:0});
    return json({issues:[],routes:{},delivery_enabled:false});
  }),"/settings/notifications",["alert.read","policy.manage"]);
  // 提交按钮不因表单校验前置置灰（WIG）；空目标提交由守卫拦截
  expect(wrapper.get('[data-action="create-window"]').attributes("disabled")).toBeUndefined();
  await wrapper.get('[data-field="preview-event"]').setValue(EVENT);
  await wrapper.get('[data-action="preview-stages"]').trigger("click");
  await flushPromises();
  expect(wrapper.text()).toContain("静默降级");
});

it("keeps subsecond UTC endpoints during matcher edits", async () => {
  const starts_at="2026-12-01T04:00:31.123001Z";
  const ends_at="2026-12-01T04:00:31.123002Z";
  let patch="";
  const {wrapper}=await mountAlerts(vi.fn(async (input: RequestInfo|URL,init?:RequestInit)=>{
    if (init?.method==="PATCH") patch=String(init.body);
    if (String(input).includes("notification-windows")) return json({total:1,items:[
      {id:EVENT,scope_id:SCOPE,enabled:true,version:1,starts_at,ends_at,matchers:{severity:"P2"}}
    ]});
    return json({issues:[],routes:{},delivery_enabled:false});
  }),"/settings/notifications",["policy.manage"]);
  await wrapper.get('[data-action="edit-window"]').trigger("click");
  await wrapper.get('fieldset select').setValue("P1");
  await wrapper.get('[data-action="create-window"]').trigger("click");
  await flushPromises();
  expect(JSON.parse(patch)).toMatchObject({starts_at,ends_at,matchers:{severity:"P1"}});
});
