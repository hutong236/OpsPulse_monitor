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

function duration(seconds: number | null | undefined): string {
  if (seconds == null) return "暂无样本";
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)} 分钟`;
  if (minutes < 60 * 48) return `${(minutes / 60).toFixed(1)} 小时`;
  return `${(minutes / 60 / 24).toFixed(1)} 天`;
}

// FR-RPT-06：原因未知（UNKNOWN）对应后端 close_reason IS NULL 的关闭事件。
const REASON_LABEL: Record<string, string> = {
  RESOLVED_CONFIRMED: "恢复确认",
  FALSE_POSITIVE: "误报",
  DUPLICATE: "重复",
  KNOWN_ISSUE: "已知问题",
  OTHER: "其他",
  UNKNOWN: "原因未知",
};

const settledText = computed(() =>
  props.report.settled ? "已结算" : "含待处理/死信，比例暂定",
);

const recoveryHint = computed(() => {
  const recovery = props.report.recovery;
  if (recovery == null) return "";
  return `窗口内首次恢复 ${recovery.sample_count} 例`;
});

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
  {
    key: "avg_recovery_seconds",
    label: "平均恢复时长",
    hint: recoveryHint.value,
    value: duration(props.report.recovery?.avg_seconds),
    metric: "",
  },
]);
</script>

<template>
  <section
    class="card"
    data-section="report-cards"
  >
    <h2>统计卡片</h2>
    <p data-field="settled">
      结算状态：{{ settledText }}
    </p>
    <ul
      class="metrics"
      data-list="report-cards"
    >
      <li
        v-for="card in cards"
        :key="card.key"
        class="metric"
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
    <section
      class="card"
      data-section="bucket-reconciliation"
    >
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
    <section
      class="card"
      data-section="close-reasons"
    >
      <h3>关闭原因分布（按关闭日）</h3>
      <p
        v-if="(props.report.close_reasons?.length ?? 0) === 0"
        data-field="no-close-reasons"
      >
        当前窗口没有关闭事件
      </p>
      <ul
        v-else
        data-list="close-reasons"
      >
        <li
          v-for="item in props.report.close_reasons"
          :key="item.reason"
          :data-reason="item.reason"
        >
          <router-link
            data-action="reason-drill"
            :to="{
              path: '/reports',
              query: {
                scope_id: props.scopeId,
                start: props.window.start,
                end: props.window.end,
                metric: 'close_reason',
                reason: item.reason,
              },
            }"
          >{{ REASON_LABEL[item.reason] ?? item.reason }}</router-link>
          : {{ item.count }}
        </li>
      </ul>
    </section>
  </section>
</template>
