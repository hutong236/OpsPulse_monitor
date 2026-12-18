<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";

type Summary = components["schemas"]["DashboardSummary"];

const props = defineProps<{ summary: Summary }>();

const healthRateText = computed(() => {
  const rate = props.summary.health_rate;
  if (rate == null) return "暂无数据";
  return `${Math.round(rate * 10000) / 100}%`;
});

const cards = computed(() => [
  {
    key: "resource_total",
    label: "接入资源",
    value: String(props.summary.resource_total),
    to: { path: "/resources" },
  },
  {
    key: "health_rate",
    label: "健康率",
    value: healthRateText.value,
    to: { path: "/resources", query: { status: "NORMAL" } },
  },
  {
    key: "active_total",
    label: "未恢复",
    value: String(props.summary.active_total),
    to: { path: "/alerts", query: { lifecycle: "FIRING,PROCESSING" } },
  },
  {
    key: "muted_active",
    label: "静默中",
    value: String(props.summary.muted_active),
    to: {
      path: "/alerts",
      query: { lifecycle: "FIRING,PROCESSING", muted: "true" },
    },
  },
  {
    key: "actionable_active",
    label: "需响应",
    value: String(props.summary.actionable_active),
    to: {
      path: "/alerts",
      query: { lifecycle: "FIRING,PROCESSING", muted: "false" },
    },
  },
  {
    key: "pending_archive",
    label: "待归档",
    value: String(props.summary.pending_archive),
    to: { path: "/alerts", query: { lifecycle: "RECOVERED" } },
  },
  {
    key: "closed_source_active",
    label: "源残留",
    value: String(props.summary.closed_source_active),
    to: { path: "/alerts", query: { residual: "true" } },
  },
]);
</script>

<template>
  <section data-section="summary-cards">
    <h2>健康摘要</h2>
    <ul data-list="cards">
      <li
        v-for="card in cards"
        :key="card.key"
        :data-card="card.key"
      >
        <router-link :to="card.to">
          <span
            data-field="card-label"
          >{{ card.label }}</span>
          <strong
            data-field="card-value"
          >{{ card.value }}</strong>
        </router-link>
      </li>
    </ul>
  </section>
</template>
