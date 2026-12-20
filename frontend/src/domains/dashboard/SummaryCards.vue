<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";

type Summary = components["schemas"]["DashboardSummary"];

const props = defineProps<{ summary: Summary; scopeId: string }>();

const healthRateText = computed(() => {
  const rate = props.summary.health_rate;
  if (rate == null) return "暂无数据";
  return `${Math.round(rate * 10000) / 100}%`;
});

// 设计 02 §4：工作台跳告警/资源页使用相同 scope、筛选参数，保证卡片与列表 count 一致。
const avgResponseText = computed(() => {
  const seconds = props.summary.avg_response_seconds;
  if (seconds == null) return "暂无样本";
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)} 分钟`;
  return `${(minutes / 60).toFixed(1)} 小时`;
});

const cards = computed(() => [
  {
    key: "resource_total",
    label: "接入资源",
    value: String(props.summary.resource_total),
    sub: "资源监控",
    tone: "",
    to: { path: "/resources", query: { scope_id: props.scopeId } },
  },
  {
    key: "health_rate",
    label: "健康率",
    value: healthRateText.value,
    sub: "未知计入非健康",
    tone: "ok",
    to: { path: "/resources", query: { scope_id: props.scopeId, status: "NORMAL" } },
  },
  {
    key: "avg_response_seconds",
    label: "平均响应",
    value: avgResponseText.value,
    sub: "报表复盘",
    tone: "",
    to: {
      path: "/reports",
      query: { scope_id: props.scopeId },
    },
  },
  {
    key: "active_total",
    label: "未恢复",
    value: String(props.summary.active_total),
    sub: "含通知静默",
    tone: "danger",
    to: {
      path: "/alerts",
      query: { scope_id: props.scopeId, lifecycle: "FIRING,PROCESSING" },
    },
  },
  {
    key: "muted_active",
    label: "静默中",
    value: String(props.summary.muted_active),
    sub: "故障仍然存在",
    tone: "",
    to: {
      path: "/alerts",
      query: {
        scope_id: props.scopeId,
        lifecycle: "FIRING,PROCESSING",
        muted: "true",
      },
    },
  },
  {
    key: "actionable_active",
    label: "需响应",
    value: String(props.summary.actionable_active),
    sub: "活动且非静默",
    tone: "warn",
    to: {
      path: "/alerts",
      query: {
        scope_id: props.scopeId,
        lifecycle: "FIRING,PROCESSING",
        muted: "false",
      },
    },
  },
  {
    key: "pending_archive",
    label: "待归档",
    value: String(props.summary.pending_archive),
    sub: "已恢复未关闭",
    tone: "",
    to: {
      path: "/alerts",
      query: { scope_id: props.scopeId, lifecycle: "RECOVERED" },
    },
  },
  {
    key: "closed_source_active",
    label: "源残留",
    value: String(props.summary.closed_source_active),
    sub: "源仍活动风险",
    tone: "danger",
    to: { path: "/alerts", query: { scope_id: props.scopeId, residual: "true" } },
  },
]);
</script>

<template>
  <section data-section="summary-cards">
    <h2>健康摘要</h2>
    <ul
      class="metrics"
      data-list="cards"
    >
      <li
        v-for="card in cards"
        :key="card.key"
        :data-card="card.key"
        class="metric-item"
      >
        <router-link
          class="metric"
          :class="card.tone"
          :to="card.to"
        >
          <span
            data-field="card-label"
          >{{ card.label }}</span>
          <strong
            data-field="card-value"
          >{{ card.value }}</strong>
          <small>{{ card.sub }}</small>
        </router-link>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.metric-item {
  min-width: 0;
}

.metric strong {
  font-variant-numeric: tabular-nums;
}
</style>
