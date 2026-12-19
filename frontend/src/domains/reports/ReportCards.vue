<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";

type Report = components["schemas"]["AlertReport"];

const props = defineProps<{
  report: Report;
  scopeId: string;
  window: { start: string; end: string };
}>();

function percent(rate: number | null | undefined): string {
  if (rate == null) return "暂无数据";
  return `${Math.round(rate * 10000) / 100}%`;
}

const settledText = computed(() =>
  props.report.settled ? "已结算" : "含待处理/死信，比例暂定",
);

const cards = computed(() => [
  {
    key: "created_count",
    label: "今日新增",
    hint: "含人工及已关闭",
    value: String(props.report.created_count),
    metric: "created",
  },
  {
    key: "closed_throughput",
    label: "关闭吞吐",
    hint: "包含历史事件",
    value: String(props.report.closed_throughput),
    metric: "closed",
  },
  {
    key: "completion_rate",
    label: "同批完成率",
    hint: `当日创建 ${props.report.cohort_closed} ÷ ${props.report.created_count}`,
    value: percent(props.report.completion_rate),
    metric: "cohort_closed",
  },
  {
    key: "compression_rate",
    label: "投递压缩率",
    hint: `${props.report.new_event_raw_count} 自动 ÷ ${props.report.raw_firing_count} firing`,
    value: percent(props.report.compression_rate),
    metric: "",
  },
  {
    key: "high_created_ratio",
    label: "P1/P2 占比",
    hint: `创建时高等级 ${props.report.high_created_count} ÷ ${props.report.created_count}`,
    value: percent(props.report.high_created_ratio),
    metric: "created",
  },
]);
</script>

<template>
  <section data-section="report-cards">
    <h2>统计卡片</h2>
    <p data-field="settled">
      结算状态：{{ settledText }}
    </p>
    <ul data-list="report-cards">
      <li
        v-for="card in cards"
        :key="card.key"
        :data-card="card.key"
      >
        <span
          data-field="card-label"
        >{{ card.label }}</span>
        <strong
          data-field="card-value"
        >{{ card.value }}</strong>
        <span
          data-field="card-hint"
        >{{ card.hint }}</span>
        <router-link
          v-if="card.metric"
          data-action="drill-link"
          :to="{
            path: '/reports',
            query: {
              scope_id: props.scopeId,
              start: props.window.start,
              end: props.window.end,
              metric: card.metric,
            },
          }"
        >下钻</router-link>
      </li>
    </ul>
    <section data-section="bucket-reconciliation">
      <h3>原始投递分桶对账（firing，按接收日）</h3>
      <ul data-list="buckets">
        <li
          v-for="(count, bucket) in props.report.buckets"
          :key="bucket"
          :data-bucket="bucket"
        >
          {{ bucket }}: {{ count }}
        </li>
      </ul>
    </section>
  </section>
</template>
