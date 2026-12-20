<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";
import { formatPercent } from "../../lib/format";

type Summary = components["schemas"]["DashboardSummary"];

const props = defineProps<{ summary: Summary; scopeId: string }>();

// FR-DASH-08：健康率低于配置阈值时引导「先查严重资源与未恢复告警」。
// 链接参数与卡片下钻一致（设计 02 §4：工作台跳列表共享筛选）。
const guidance = computed(() => props.summary.low_health);

const thresholdText = computed(() => {
  const threshold = guidance.value?.threshold;
  if (threshold == null) return "";
  return formatPercent(threshold);
});

const criticalLink = computed(() => ({
  path: "/resources",
  query: { scope_id: props.scopeId, status: "CRITICAL" },
}));

const unresolvedLink = computed(() => ({
  path: "/alerts",
  query: { scope_id: props.scopeId, lifecycle: "FIRING,PROCESSING" },
}));
</script>

<template>
  <section
    v-if="guidance?.triggered"
    data-section="health-guidance"
    role="status"
  >
    <p data-field="guidance-text">
      资源健康率低于阈值（{{ thresholdText }}），建议先处理严重资源与未恢复告警。
    </p>
    <router-link
      data-action="guidance-critical"
      :to="criticalLink"
    >查看严重资源</router-link>
    <router-link
      data-action="guidance-unresolved"
      :to="unresolvedLink"
    >查看未恢复告警</router-link>
  </section>
</template>

<style scoped>
section {
  border: 1px solid #b8860b;
  background: #fff8e6;
  padding: 0.75rem 1rem;
  border-radius: 4px;
  margin-bottom: 1rem;
}

p {
  margin: 0 0 0.5rem;
}

a {
  margin-right: 1rem;
}
</style>
