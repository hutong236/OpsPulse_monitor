<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";

import DependencyGraph from "./DependencyGraph.vue";
import GraphEditor from "./GraphEditor.vue";
import NodeDrawer from "./NodeDrawer.vue";
import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";
import { useQueryWriteback } from "../../composables/useListQuery";
import { formatDateTime } from "../../lib/format";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type Topology = components["schemas"]["Topology"];
type TopologySummary = components["schemas"]["TopologySummary"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const refresh = useRefreshStore();
const graphs = ref<TopologySummary[]>([]);
const scopeId = ref("");
const graphId = ref("");
const snapshot = ref<Topology | null>(null);
const selected = ref<string | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const newGraphName = ref("");
const createError = ref("");
let controller: AbortController | null = null;

// 范围与所选拓扑图回写 URL，刷新/分享后可还原
useQueryWriteback({ scope_id: scopeId, graph_id: graphId });

async function createGraph(): Promise<void> {
  if (!api || !scopeId.value || !newGraphName.value.trim()) return;
  try {
    createError.value = "";
    await api.request("/api/v1/topologies", {
      method: "POST",
      body: { scope_id: scopeId.value, name: newGraphName.value.trim() },
      csrfToken: session.csrfToken(),
    });
    newGraphName.value = "";
    await loadGraphs();
  } catch (error) {
    createError.value = error instanceof ApiError ? error.message : "创建失败";
  }
}

const scopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(session.snapshot.grants, session.snapshot.businessScopes, [
    "topology.read",
  ]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () =>
    session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

const canManage = computed(() => {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.grants.some((grant) => grant.permission === "topology.manage");
});

const selectedNode = computed(() => {
  if (!snapshot.value || !selected.value) return null;
  return snapshot.value.nodes.find((node) => node.id === selected.value) ?? null;
});

onMounted(() => {
  const candidates = scopeChoices.value.map((choice) => choice.id);
  const requested = new URLSearchParams(globalThis.location?.search ?? "").get("scope_id");
  if (requested && candidates.includes(requested)) scopeId.value = requested;
  else if (candidates.length > 0) scopeId.value = candidates[0] ?? "";
  else loaded.value = true;
  if (scopeId.value) void loadGraphs();
});

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous || !scopeId.value) return;
    void loadGraphs();
  },
);

watch(scopeId, (value, previous) => {
  if (value && value !== previous) void loadGraphs();
});

watch(graphId, (value, previous) => {
  if (value && value !== previous) void loadSnapshot();
});

async function loadGraphs(): Promise<void> {
  if (!api || !scopeId.value) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = true;
  refresh.error = null;
  try {
    const params = new URLSearchParams({ scope_id: scopeId.value, page_size: "100" });
    const body = await api.request<{ items: TopologySummary[] }>(
      `/api/v1/topologies?${params.toString()}`,
      { signal },
    );
    if (signal.aborted) return;
    graphs.value = [...body.items];
    graphId.value = graphs.value[0]?.id ?? "";
    if (!graphId.value) {
      snapshot.value = null;
      loaded.value = true;
      failure.value = null;
    }
  } catch (error) {
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "拓扑加载失败";
  } finally {
    if (controller?.signal === signal) refresh.inflight = false;
  }
}

async function loadSnapshot(): Promise<void> {
  if (!api || !graphId.value) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = true;
  refresh.error = null;
  try {
    const body = await api.request<Topology>(`/api/v1/topologies/${graphId.value}`, { signal });
    if (signal.aborted) return;
    snapshot.value = body;
    selected.value = null;
    loaded.value = true;
    failure.value = null;
    refresh.recordSuccess(body.as_of);
  } catch (error) {
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "拓扑加载失败";
  } finally {
    if (controller?.signal === signal) refresh.inflight = false;
  }
}

async function applyPatch(
  method: "PATCH" | "PUT" | "POST" | "DELETE",
  path: string,
  body: unknown,
  version: number,
): Promise<boolean> {
  if (!api) return false;
  try {
    await api.request(path, {
      method,
      body,
      csrfToken: session.csrfToken(),
      headers: { "If-Match": String(version) },
    });
    await loadSnapshot();
    return true;
  } catch (error) {
    refresh.error = error instanceof ApiError ? error.message : "拓扑操作失败";
    return false;
  }
}

function onLayoutChange(nodeId: string, layout: { x: number; y: number }): void {
  const node = snapshot.value?.nodes.find((item) => item.id === nodeId);
  if (!node) return;
  void applyPatch(
    "PATCH",
    `/api/v1/topologies/${graphId.value}/nodes/${nodeId}`,
    { layout },
    node.version,
  );
}
</script>

<template>
  <section data-page="topology">
    <h1>应用拓扑</h1>
    <label>
      业务范围
      <select
        v-model="scopeId"
        data-field="scope-id"
        name="scope-id"
      >
        <option
          v-for="choice in scopeChoices"
          :key="choice.id"
          :value="choice.id"
        >
          {{ choice.label }}
        </option>
      </select>
    </label>
    <label
      v-if="graphs.length > 0"
      data-field="graph-picker"
    >
      拓扑图
      <select
        v-model="graphId"
        data-field="graph-id"
        name="graph-id"
      >
        <option
          v-for="graph in graphs"
          :key="graph.id"
          :value="graph.id"
        >
          {{ graph.name }}
        </option>
      </select>
    </label>
    <p
      v-if="directoryMissing"
      role="alert"
      data-field="scope-directory-missing"
    >
      {{ SCOPE_DIRECTORY_MISSING_HINT }}
    </p>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <p
      v-else-if="loaded && !scopeId"
      data-field="no-scope"
    >
      当前账号没有可显示的拓扑范围
    </p>
    <EmptyState
      v-else-if="loaded && !snapshot"
      title="暂无拓扑图"
      description="当前范围还没有拓扑图。"
    />
    <form
      v-if="loaded && canManage && (!snapshot || graphs.length === 0)"
      data-form="create-graph"
      @submit.prevent="createGraph"
    >
      <label>
        图名称
        <input
          v-model="newGraphName"
          data-field="graph-name"
          name="graph-name"
          maxlength="128"
        >
      </label>
      <button
        type="submit"
        data-action="create-graph"
      >
        创建拓扑图
      </button>
      <p
        v-if="createError"
        role="alert"
        data-field="create-error"
      >
        {{ createError }}
      </p>
    </form>
    <template v-if="snapshot">
      <DependencyGraph
        :snapshot="snapshot"
        :manage="canManage"
        @select="selected = $event"
        @layout="onLayoutChange"
      />
      <GraphEditor
        v-if="canManage"
        :snapshot="snapshot"
        :graph-id="graphId"
        :scope-id="scopeId"
        @changed="loadSnapshot"
        @layout="onLayoutChange"
      />
      <NodeDrawer
        v-if="selectedNode"
        :node="selectedNode"
        :scope-id="scopeId"
        :edges="snapshot.edges"
        :nodes="snapshot.nodes"
        @close="selected = null"
      />
      <p data-field="as-of">
        快照时间 {{ formatDateTime(snapshot.as_of) }} · 图版本
        {{ snapshot.version }}
      </p>
    </template>
  </section>
</template>
