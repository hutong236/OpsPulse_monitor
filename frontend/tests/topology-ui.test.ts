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
const GRAPH = "00000000-0000-4000-8000-0000000000b1";
const NODE_A = "00000000-0000-4000-8000-0000000000c1";
const NODE_B = "00000000-0000-4000-8000-0000000000c2";
const EDGE = "00000000-0000-4000-8000-0000000000d1";
const RESOURCE = "00000000-0000-4000-8000-0000000000e1";

function topology(manageNode = false) {
  return {
    id: GRAPH,
    scope_id: SCOPE,
    name: "核心链路",
    version: 1,
    as_of: "2026-12-19T02:10:00Z",
    nodes: [
      {
        id: NODE_A,
        name: "数据库",
        type: "database",
        health: manageNode ? "CRITICAL" : "UNKNOWN",
        layout: { x: 120, y: 90 },
        resource_ids: [RESOURCE],
        resource_names: ["db-01"],
        version: 3,
      },
      {
        id: NODE_B,
        name: "网关",
        type: "gateway",
        health: "UNKNOWN",
        layout: { x: 420, y: 90 },
        resource_ids: [],
        resource_names: [],
        version: 1,
      },
    ],
    edges: [
        {
          id: EDGE,
          from_node_id: NODE_A,
          to_node_id: NODE_B,
          version: 1,
          affected: true,
        },
      ],
  } as const;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountTopology(
  fetchImpl: typeof fetch,
  permissions: string[] = ["topology.read", "alert.read"],
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "值班甲",
    grants: permissions.map((permission) => ({ permission, scope: SCOPE })),
    businessScopes: [{ id: SCOPE, name: "订单系统", code: "order-prod" }],
    globalPermissions: [],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/topology");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("topology ui", () => {
  it("renders nodes with health labels, directed edges and opens the node drawer", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json(topology());
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology()], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch);

    const summaryCall = fetchMock.mock.calls
      .map(([input]) => String(input))
      .find((url) => url.includes("/api/v1/topologies?"));
    expect(summaryCall).toContain(`scope_id=${SCOPE}`);

    const nodeA = wrapper.find(`[data-node="${NODE_A}"]`);
    expect(nodeA.exists()).toBe(true);
    expect(nodeA.attributes("data-health")).toBe("UNKNOWN");
    expect(nodeA.text()).toContain("未知");
    const edgePath = wrapper.find(`[data-from="${NODE_A}"]`);
    expect(edgePath.exists()).toBe(true);
    expect(edgePath.attributes("data-affected")).toBe("true");
    expect(edgePath.attributes("stroke-dasharray")).toBe("6 4");
    expect(wrapper.find('[data-action="add-node"]').exists()).toBe(false);

    await nodeA.trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-section="node-drawer"]').exists()).toBe(true);
    expect(wrapper.find('[data-section="node-drawer"]').text()).toContain("db-01");
    expect(wrapper.find('[data-field="suggestion"]').text()).toContain("不代表根因");
    // FR-NODE-02：抽屉下游清单内容断言（NODE_A → NODE_B 边）
    const downstream = wrapper.find('[data-list="downstream"]');
    expect(downstream.exists()).toBe(true);
    expect(downstream.text()).toContain("网关");
    expect(wrapper.find('[data-list="upstream"]').exists()).toBe(false);
    const alertsLink = wrapper.find('a[data-action="open-node-alerts"]');
    expect(alertsLink.attributes("href")).toContain(`node_id=${NODE_A}`);
    expect(alertsLink.attributes("href")).toContain(`scope_id=${SCOPE}`);
    expect(alertsLink.attributes("href")).toContain("lifecycle=FIRING");

    await wrapper.find('[data-action="close-drawer"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-section="node-drawer"]').exists()).toBe(false);
  });

  it("shows the editor with topology.manage and issues node create calls", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`) && (init?.method ?? "GET") === "POST") {
        return json({ ...topology(true), nodes: [] });
      }
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json(topology(true));
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology(true)], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch, [
      "topology.read",
      "topology.manage",
      "alert.read",
    ]);

    expect(wrapper.find('[data-section="graph-editor"]').exists()).toBe(true);
    await wrapper.find('[data-field="node-name"]').setValue("缓存");
    await wrapper.find('[data-form="add-node"]').trigger("submit");
    await flushPromises();
    const createCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).endsWith(`/api/v1/topologies/${GRAPH}/nodes`) &&
        (init?.method ?? "GET") === "POST",
    );
    expect(createCall).toBeTruthy();
    expect(String(createCall?.[1]?.body)).toContain("缓存");
  });

  it("hides graph, shows placeholder and creates a graph with manage permission", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/api/v1/topologies")) {
        return json({ ...topology(true), nodes: [], edges: [] }, 201);
      }
      if (url.includes("/api/v1/topologies?")) {
        return json({ items: method === "POST" ? [topology(true)] : [], total: method === "POST" ? 1 : 0, page: 1, page_size: 100 });
      }
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json({ ...topology(true), nodes: [], edges: [] });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch, [
      "topology.read",
      "topology.manage",
    ]);
    expect(wrapper.find('[data-field="graph"]').exists()).toBe(false);
    expect(wrapper.text()).toContain("暂无拓扑图");
    await wrapper.find('[data-field="graph-name"]').setValue("新链路");
    await wrapper.find('[data-form="create-graph"]').trigger("submit");
    await flushPromises();
    const createCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).endsWith("/api/v1/topologies") && (init?.method ?? "GET") === "POST",
    );
    expect(createCall).toBeTruthy();
    expect(String(createCall?.[1]?.body)).toContain("新链路");
  });

  it("issues edge delete and graph delete calls from the editor", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "DELETE" && url.includes("/edges/")) return new Response(null, { status: 204 });
      if (method === "DELETE" && url.endsWith(`/api/v1/topologies/${GRAPH}`)) {
        return new Response(null, { status: 204 });
      }
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) {
        return json({ ...topology(true), nodes: [], edges: [{ id: EDGE, from_node_id: NODE_A, to_node_id: NODE_B, version: 1 }] });
      }
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology(true)], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch, [
      "topology.read",
      "topology.manage",
      "alert.read",
    ]);
    await wrapper.find(`[data-action="remove-edge-${EDGE}"]`).trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    const edgeDelete = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes(`/edges/${EDGE}`) && (init?.method ?? "GET") === "DELETE",
    );
    expect(edgeDelete).toBeTruthy();
    expect(new Headers(edgeDelete?.[1]?.headers as HeadersInit).get("If-Match")).toBe("1");
    await wrapper.find('[data-action="delete-graph"]').trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    const graphDelete = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).endsWith(`/api/v1/topologies/${GRAPH}`) &&
        (init?.method ?? "GET") === "DELETE",
    );
    expect(graphDelete).toBeTruthy();
  });

  it("applies zoom transformation to the viewBox", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json(topology());
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology()], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch);
    const svg = wrapper.find("svg");
    const before = svg.attributes("viewBox");
    await wrapper.find('[data-action="zoom-in"]').trigger("click");
    const after = wrapper.find("svg").attributes("viewBox") ?? "";
    expect(after).not.toBe(before);
    const [, , w1] = (before ?? "").split(" ");
    const [, , w2] = after.split(" ");
    expect(Number(w2)).toBeLessThan(Number(w1));
  });

  it("pans the canvas with arrow keys as a keyboard alternative to dragging", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json(topology());
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology()], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch);
    const before = wrapper.find("svg").attributes("viewBox") ?? "";
    await wrapper.find("svg").trigger("keydown", { key: "ArrowLeft" });
    const after = wrapper.find("svg").attributes("viewBox") ?? "";
    expect(after).not.toBe(before);
    // ArrowLeft：视图向左平移，viewBox x 增大
    expect(Number(after.split(" ")[0])).toBeGreaterThan(Number(before.split(" ")[0]));
  });

  it("moves a node with arrow keys in manage mode and issues a layout patch", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "PATCH" && url.endsWith(`/api/v1/topologies/${GRAPH}/nodes/${NODE_A}`)) {
        return json({ ...topology(true).nodes[0], layout: { x: 130, y: 90 } });
      }
      if (url.endsWith(`/api/v1/topologies/${GRAPH}`)) return json(topology(true));
      if (url.includes("/api/v1/topologies?")) return json({ items: [topology(true)], total: 1, page: 1, page_size: 100 });
      return json({}, 404);
    });
    const { wrapper } = await mountTopology(fetchMock as unknown as typeof fetch, [
      "topology.read",
      "topology.manage",
      "alert.read",
    ]);

    await wrapper.find(`[data-node="${NODE_A}"]`).trigger("keydown", { key: "ArrowRight" });
    await flushPromises();
    const patch = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).endsWith(`/api/v1/topologies/${GRAPH}/nodes/${NODE_A}`) &&
        (init?.method ?? "GET") === "PATCH",
    );
    expect(patch).toBeTruthy();
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ layout: { x: 130, y: 90 } });
    expect(new Headers(patch?.[1]?.headers as HeadersInit).get("If-Match")).toBe("3");
  });
});
