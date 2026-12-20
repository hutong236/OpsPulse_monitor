<script setup lang="ts">
import { computed, inject, ref } from "vue";

import { ApiError } from "../../api/errors";
import type { Method } from "../../api/client";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useSessionStore } from "../../stores/session";

type Topology = components["schemas"]["Topology"];
type TopologyNode = components["schemas"]["TopologyNode"];

const props = defineProps<{
  snapshot: Topology;
  graphId: string;
  scopeId: string;
}>();
const emit = defineEmits<{ changed: [] }>();

const api = inject(apiClientKey, null);
const session = useSessionStore();
const confirm = useConfirm();
const nodeName = ref("");
const nodeType = ref("service");
const edgeFrom = ref("");
const edgeTo = ref("");
const resourceOptions = ref<{ id: string; name: string }[]>([]);
const bindingDraft = ref<string[]>([]);
const editingNodeId = ref("");
const message = ref("");
const busy = ref(false);

const nodeList = computed<readonly TopologyNode[]>(() => props.snapshot.nodes);

function nodeDisplayName(id: string): string {
  return props.snapshot.nodes.find((node) => node.id === id)?.name ?? id;
}

async function call(
  path: string,
  method: Method,
  body: unknown,
  version?: number,
): Promise<boolean> {
  if (!api || busy.value) return false;
  busy.value = true;
  try {
    await api.request(path, {
      method,
      body,
      csrfToken: session.csrfToken(),
      headers: version !== undefined ? { "If-Match": String(version) } : undefined,
    });
    message.value = "";
    emit("changed");
    return true;
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : "操作失败";
    return false;
  } finally {
    busy.value = false;
  }
}

async function addNode(): Promise<void> {
  if (!nodeName.value.trim()) return;
  const ok = await call(`/api/v1/topologies/${props.graphId}/nodes`, "POST", {
    name: nodeName.value.trim(),
    type: nodeType.value.trim() || "service",
    layout: { x: 160, y: 120 },
  });
  if (ok) nodeName.value = "";
}

async function addEdge(): Promise<void> {
  if (!edgeFrom.value || !edgeTo.value || edgeFrom.value === edgeTo.value) return;
  const ok = await call(`/api/v1/topologies/${props.graphId}/edges`, "POST", {
    from_node_id: edgeFrom.value,
    to_node_id: edgeTo.value,
  });
  if (ok) {
    edgeFrom.value = "";
    edgeTo.value = "";
  }
}

async function removeNode(node: TopologyNode): Promise<void> {
  const values = await confirm.ask({
    title: "删除节点",
    message: `将删除节点「${node.name}」及其关联依赖边。`,
    confirmLabel: "删除",
    danger: true,
  });
  if (!values) return;
  await call(`/api/v1/topologies/${props.graphId}/nodes/${node.id}`, "DELETE", null, node.version);
}

async function removeEdge(edge: { id: string; version: number }): Promise<void> {
  const values = await confirm.ask({
    title: "删除依赖边",
    message: "将删除这条依赖方向，受影响分析将不再经过该边。",
    confirmLabel: "删除",
    danger: true,
  });
  if (!values) return;
  await call(`/api/v1/topologies/${props.graphId}/edges/${edge.id}`, "DELETE", null, edge.version);
}

async function removeGraph(): Promise<void> {
  const values = await confirm.ask({
    title: "删除拓扑图",
    message: "将删除整张拓扑图及全部节点与依赖边，删除后不可恢复。",
    confirmLabel: "删除",
    danger: true,
  });
  if (!values) return;
  const ok = await call(
    `/api/v1/topologies/${props.graphId}`,
    "DELETE",
    null,
    props.snapshot.version,
  );
  if (ok) emit("changed");
}

async function loadResources(): Promise<void> {
  if (!api) return;
  try {
    const params = new URLSearchParams({ scope_id: props.scopeId, page_size: "100" });
    const body = await api.request<{
      items: { id: string; name: string }[];
    }>(`/api/v1/resources?${params.toString()}`);
    resourceOptions.value = body.items.map((item) => ({ id: item.id, name: item.name }));
  } catch {
    resourceOptions.value = [];
  }
}

function beginBinding(node: TopologyNode): void {
  editingNodeId.value = node.id;
  bindingDraft.value = [...node.resource_ids];
  void loadResources();
}

async function saveBinding(): Promise<void> {
  const node = nodeList.value.find((item) => item.id === editingNodeId.value);
  if (!node) return;
  const ok = await call(
    `/api/v1/topologies/${props.graphId}/nodes/${node.id}/resources`,
    "PUT",
    { resource_ids: bindingDraft.value },
    node.version,
  );
  if (ok) editingNodeId.value = "";
}
</script>

<template>
  <section
    class="card"
    data-section="graph-editor"
  >
    <h2>拓扑编辑（需拓扑管理权限）</h2>
    <p
      v-if="message"
      role="alert"
      data-field="editor-error"
    >
      {{ message }}
    </p>
    <form
      data-form="add-node"
      @submit.prevent="addNode"
    >
      <label>
        节点名称
        <input
          v-model="nodeName"
          data-field="node-name"
          name="node-name"
          maxlength="256"
        >
      </label>
      <label>
        类型
        <input
          v-model="nodeType"
          data-field="node-type"
          name="node-type"
          maxlength="64"
        >
      </label>
      <button
        type="submit"
        data-action="add-node"
        :disabled="busy"
      >
        新增节点
      </button>
    </form>
    <form
      data-form="add-edge"
      @submit.prevent="addEdge"
    >
      <label>
        起点
        <select
          v-model="edgeFrom"
          data-field="edge-from"
          name="edge-from"
        >
          <option value="">
            选择节点
          </option>
          <option
            v-for="node in nodeList"
            :key="node.id"
            :value="node.id"
          >
            {{ node.name }}
          </option>
        </select>
      </label>
      <label>
        终点
        <select
          v-model="edgeTo"
          data-field="edge-to"
          name="edge-to"
        >
          <option value="">
            选择节点
          </option>
          <option
            v-for="node in nodeList"
            :key="node.id"
            :value="node.id"
          >
            {{ node.name }}
          </option>
        </select>
      </label>
      <button
        type="submit"
        data-action="add-edge"
        :disabled="busy"
      >
        新增依赖（起点 → 终点）
      </button>
    </form>
    <ul data-list="manage-edges">
      <li
        v-for="edge in props.snapshot.edges"
        :key="edge.id"
        :data-manage-edge="edge.id"
      >
        依赖边 {{ nodeDisplayName(edge.from_node_id) }} → {{ nodeDisplayName(edge.to_node_id) }}
        <button
          type="button"
          :data-action="`remove-edge-${edge.id}`"
          @click="removeEdge(edge)"
        >
          删除边
        </button>
      </li>
    </ul>
    <button
      type="button"
      data-action="delete-graph"
      :disabled="busy"
      @click="removeGraph"
    >
      删除本拓扑图
    </button>
    <ul data-list="manage-nodes">
      <li
        v-for="node in nodeList"
        :key="node.id"
        :data-manage-node="node.id"
      >
        {{ node.name }}（{{ node.type }}）
        <button
          type="button"
          :data-action="`bind-${node.id}`"
          @click="beginBinding(node)"
        >
          绑定资源
        </button>
        <button
          type="button"
          :data-action="`remove-${node.id}`"
          @click="removeNode(node)"
        >
          删除节点
        </button>
        <div
          v-if="editingNodeId === node.id"
          data-field="binding-form"
        >
          <select
            v-model="bindingDraft"
            data-field="binding-select"
            name="binding-select"
            aria-label="选择要绑定的资源"
            multiple
          >
            <option
              v-for="option in resourceOptions"
              :key="option.id"
              :value="option.id"
            >
              {{ option.name }}
            </option>
          </select>
          <button
            type="button"
            data-action="save-binding"
            :disabled="busy"
            @click="saveBinding"
          >
            保存绑定
          </button>
        </div>
      </li>
    </ul>
  </section>
  <ConfirmDialog />
</template>
