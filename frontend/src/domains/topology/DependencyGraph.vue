<script setup lang="ts">
import { computed, ref } from "vue";

import type { components } from "../../api/generated/openapi";

type Topology = components["schemas"]["Topology"];
type TopologyNode = components["schemas"]["TopologyNode"];

const props = defineProps<{ snapshot: Topology; manage: boolean }>();
const emit = defineEmits<{
  select: [nodeId: string];
  layout: [nodeId: string, layout: { x: number; y: number }];
}>();

const HEALTH_LABEL: Record<TopologyNode["health"], string> = {
  CRITICAL: "严重",
  WARNING: "预警",
  UNKNOWN: "未知",
  NORMAL: "正常",
};

const HEALTH_COLOR: Record<TopologyNode["health"], string> = {
  CRITICAL: "#b23239",
  WARNING: "#9c5e0a",
  UNKNOWN: "#617181",
  NORMAL: "#137b61",
};

const view = ref({ x: 0, y: 0, w: 900, h: 460 });
const dragging = ref(false);
const dragNode = ref<{ id: string; startX: number; startY: number; baseX: number; baseY: number } | null>(
  null,
);
const panning = ref<{ startX: number; startY: number; baseX: number; baseY: number } | null>(null);

const positions = computed<Record<string, { x: number; y: number }>>(() => {
  const map: Record<string, { x: number; y: number }> = {};
  const nodes = props.snapshot.nodes;
  nodes.forEach((node, index) => {
    const layout = node.layout as { x?: number; y?: number } | null;
    if (layout && typeof layout.x === "number" && typeof layout.y === "number") {
      map[node.id] = { x: layout.x, y: layout.y };
    } else {
      const column = index % 4;
      const row = Math.floor(index / 4);
      map[node.id] = { x: 160 + column * 190, y: 110 + row * 150 };
    }
  });
  return map;
});

function posOf(id: string): { x: number; y: number } {
  return positions.value[id] ?? { x: 0, y: 0 };
}

function edgePath(fromId: string, toId: string): string {
  const from = posOf(fromId);
  const to = posOf(toId);
  return `M${from.x} ${from.y + 32} L${to.x} ${to.y - 32}`;
}

function zoom(factor: number): void {
  const next = Math.min(4, Math.max(0.5, (900 / view.value.w) * factor));
  const width = 900 / next;
  const height = 460 / next;
  const centerX = view.value.x + view.value.w / 2;
  const centerY = view.value.y + view.value.h / 2;
  view.value = {
    x: centerX - width / 2,
    y: centerY - height / 2,
    w: width,
    h: height,
  };
}

function onWheel(event: WheelEvent): void {
  event.preventDefault();
  zoom(event.deltaY > 0 ? 0.9 : 1.1);
}

function onPointerDown(event: PointerEvent, nodeId?: string): void {
  if (nodeId && props.manage) {
    const base = positions.value[nodeId];
    if (base) {
      dragNode.value = {
        id: nodeId,
        startX: event.clientX,
        startY: event.clientY,
        baseX: base.x,
        baseY: base.y,
      };
      return;
    }
  }
  panning.value = {
    startX: event.clientX,
    startY: event.clientY,
    baseX: view.value.x,
    baseY: view.value.y,
  };
  dragging.value = true;
}

function onPointerMove(event: PointerEvent): void {
  const scale = 900 / view.value.w;
  if (dragNode.value) {
    const dx = (event.clientX - dragNode.value.startX) * scale;
    const dy = (event.clientY - dragNode.value.startY) * scale;
    positions.value[dragNode.value.id] = {
      x: dragNode.value.baseX + dx,
      y: dragNode.value.baseY + dy,
    };
  } else if (panning.value) {
    view.value = {
      ...view.value,
      x: panning.value.baseX - (event.clientX - panning.value.startX) * scale,
      y: panning.value.baseY - (event.clientY - panning.value.startY) * scale,
    };
  }
}

function onPointerUp(): void {
  if (dragNode.value) {
    const moved = posOf(dragNode.value.id);
    emit("layout", dragNode.value.id, { x: moved.x, y: moved.y });
    dragNode.value = null;
  }
  panning.value = null;
  dragging.value = false;
}
</script>

<template>
  <section data-section="dependency-graph">
    <h2>服务依赖图</h2>
    <p class="legend-hint">
      箭头表示故障可传播方向；节点状态为绑定资源与直接告警的最高严重度。
    </p>
    <div class="graph-tools">
      <button
        type="button"
        data-action="zoom-in"
        @click="zoom(1.25)"
      >
        放大
      </button>
      <button
        type="button"
        data-action="zoom-out"
        @click="zoom(0.8)"
      >
        缩小
      </button>
      <span
        class="legend"
        data-field="legend"
      >
        <span :style="{ color: HEALTH_COLOR.CRITICAL }">严重</span>
        <span :style="{ color: HEALTH_COLOR.WARNING }">预警</span>
        <span :style="{ color: HEALTH_COLOR.UNKNOWN }">未知</span>
        <span :style="{ color: HEALTH_COLOR.NORMAL }">正常</span>
        <span class="affected-hint">虚线：可能受影响</span>
      </span>
    </div>
    <div
      class="topograph"
      data-field="graph"
      @wheel="onWheel"
    >
      <svg
        :viewBox="`${view.x} ${view.y} ${view.w} ${view.h}`"
        role="img"
        aria-label="应用拓扑依赖图"
        @pointerdown="onPointerDown($event)"
        @pointermove="onPointerMove"
        @pointerup="onPointerUp"
        @pointerleave="onPointerUp"
      >
        <defs>
          <marker
            id="topo-arrow"
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path
              d="M0 0L10 5L0 10Z"
              fill="#8193a9"
            />
          </marker>
        </defs>
        <g
          v-for="edge in props.snapshot.edges"
          :key="edge.id"
          data-edge
        >
          <path
            :data-from="edge.from_node_id"
            :data-to="edge.to_node_id"
            :data-affected="edge.affected"
            :d="edgePath(edge.from_node_id, edge.to_node_id)"
            :stroke="edge.affected ? '#d09028' : '#8193a9'"
            :stroke-dasharray="edge.affected ? '6 4' : '0'"
            stroke-width="2"
            marker-end="url(#topo-arrow)"
            fill="none"
          />
        </g>
        <g
          v-for="node in props.snapshot.nodes"
          :key="node.id"
          role="button"
          tabindex="0"
          :data-node="node.id"
          :data-health="node.health"
          :aria-label="`${node.name} ${HEALTH_LABEL[node.health]}`"
          class="topo-node"
          @click="emit('select', node.id)"
          @keydown.enter="emit('select', node.id)"
          @pointerdown.stop="onPointerDown($event, node.id)"
        >
          <rect
            :x="posOf(node.id).x - 65"
            :y="posOf(node.id).y - 32"
            width="130"
            height="64"
            rx="10"
            fill="#fff"
            :stroke="HEALTH_COLOR[node.health]"
            stroke-width="1.8"
          />
          <text
            :x="posOf(node.id).x"
            :y="posOf(node.id).y - 6"
            text-anchor="middle"
            font-size="14"
            font-weight="600"
            fill="#24364b"
          >
            {{ node.name }}
          </text>
          <text
            :x="posOf(node.id).x"
            :y="posOf(node.id).y + 14"
            text-anchor="middle"
            font-size="12"
            :fill="HEALTH_COLOR[node.health]"
          >
            {{ HEALTH_LABEL[node.health] }} · {{ node.type }}
          </text>
        </g>
      </svg>
    </div>
  </section>
</template>

<style scoped>
.graph-tools {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 8px 0;
}

.legend {
  display: flex;
  gap: 12px;
  font-size: 12px;
}

.affected-hint {
  color: #d09028;
}

.legend-hint {
  font-size: 12px;
  color: #617181;
  margin: 4px 0;
}

.topograph {
  background: #f6f8fb;
  border: 1px solid #e5ecf3;
  border-radius: 9px;
  overflow: hidden;
  touch-action: none;
}

.topograph svg {
  width: 100%;
  display: block;
  cursor: grab;
}

.topo-node {
  cursor: pointer;
}
</style>
