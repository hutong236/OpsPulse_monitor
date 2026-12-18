<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";

type TopologyNode = components["schemas"]["TopologyNode"];

const props = defineProps<{ node: TopologyNode; scopeId: string }>();
const emit = defineEmits<{ close: [] }>();

const HEALTH_LABEL: Record<TopologyNode["health"], string> = {
  CRITICAL: "严重",
  WARNING: "预警",
  UNKNOWN: "未知",
  NORMAL: "正常",
};

const alertsHref = computed(
  () =>
    `/alerts?scope_id=${props.scopeId}&node_id=${props.node.id}&lifecycle=FIRING,PROCESSING`,
);
</script>

<template>
  <aside
    class="drawer"
    data-section="node-drawer"
    :data-health="props.node.health"
  >
    <header>
      <h2>{{ props.node.name }}</h2>
      <span>{{ HEALTH_LABEL[props.node.health] }} · {{ props.node.type }}</span>
      <button
        type="button"
        data-action="close-drawer"
        @click="emit('close')"
      >
        关闭
      </button>
    </header>
    <div class="body">
      <h3>绑定资源</h3>
      <p
        v-if="props.node.resource_names.length === 0"
        data-field="no-bindings"
      >
        未绑定资源
      </p>
      <ul
        v-else
        data-list="bindings"
      >
        <li
          v-for="(name, index) in props.node.resource_names"
          :key="String(props.node.resource_ids[index])"
        >
          <router-link
            data-action="open-resource"
            :to="{
              path: '/resources',
              query: { scope_id: props.scopeId, search: name },
            }"
          >
            {{ name }}
          </router-link>
        </li>
      </ul>
      <h3>关联告警</h3>
      <router-link
        data-action="open-node-alerts"
        :to="alertsHref"
      >
        查看本节点活动告警
      </router-link>
    </div>
  </aside>
</template>

<style scoped>
.drawer {
  border: 1px solid #e5ecf3;
  border-radius: 9px;
  background: #fff;
  margin-top: 16px;
}

header {
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid #e5ecf3;
  padding: 12px 16px;
}

header h2 {
  margin: 0;
  font-size: 16px;
}

header span {
  color: #617181;
  font-size: 12px;
}

.body {
  padding: 12px 16px 16px;
}

.body h3 {
  font-size: 13px;
  margin: 12px 0 6px;
}
</style>
