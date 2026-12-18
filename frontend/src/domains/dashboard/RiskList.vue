<script setup lang="ts">
import type { components } from "../../api/generated/openapi";

type RiskObject = components["schemas"]["RiskObject"];

defineProps<{ items: readonly RiskObject[]; scopeId: string }>();

const STATUS_LABEL: Record<RiskObject["effective_status"], string> = {
  CRITICAL: "严重",
  WARNING: "预警",
  NORMAL: "正常",
  UNKNOWN: "未知",
};
</script>

<template>
  <section data-section="risk-objects">
    <h2>重点风险对象</h2>
    <p
      v-if="items.length === 0"
      data-field="risk-empty"
    >
      暂无风险对象
    </p>
    <ul
      v-else
      data-list="risk"
    >
      <li
        v-for="item in items"
        :key="item.resource_id"
        :data-risk="item.resource_id"
      >
        <router-link
          :to="{
            path: '/resources',
            query: { scope_id: scopeId, search: item.name },
          }"
          data-action="open-risk"
        >
          <span
            data-badge="risk-status"
            :data-status="item.effective_status"
          >{{ STATUS_LABEL[item.effective_status] }}</span>
          {{ item.name }}
        </router-link>
        <span data-field="risk-alerts">活动告警 {{ item.active_alerts }}</span>
      </li>
    </ul>
  </section>
</template>
