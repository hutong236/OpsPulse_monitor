<script setup lang="ts">
import { computed } from "vue";

import type { components } from "../../api/generated/openapi";
import { formatMonthDay } from "../../lib/format";

type TrendDay = components["schemas"]["TrendDay"];

const props = defineProps<{ days: readonly TrendDay[] }>();

const maxValue = computed(() => Math.max(...props.days.map((day) => day.created), 0));
const hasSample = computed(() => maxValue.value > 0);

function barHeight(day: TrendDay): number {
  if (maxValue.value === 0 || day.created === 0) return 0;
  return Math.max(4, Math.round((day.created / maxValue.value) * 96));
}
</script>

<template>
  <section data-section="trend">
    <h2>近 7 日告警趋势</h2>
    <p
      v-if="!hasSample"
      data-field="trend-empty"
    >
      暂无样本
    </p>
    <div
      v-else
      data-field="trend-chart"
      role="img"
      :aria-label="`近 7 日每日新增告警数，最高 ${maxValue} 条`"
    >
      <div
        v-for="day in days"
        :key="day.date"
        class="trend-day"
        :data-day="day.date"
      >
        <div
          class="trend-bar"
          :style="{ height: `${barHeight(day)}px` }"
          :data-count="day.created"
        />
        <span class="trend-count tnum">{{ day.created }}</span>
        <span class="trend-date">{{ formatMonthDay(day.date) }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
[data-field="trend-chart"] {
  display: flex;
  align-items: flex-end;
  gap: 12px;
}

.trend-day {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  min-width: 40px;
}

.trend-bar {
  width: 24px;
  min-height: 1px;
  background: #2563eb;
  border-radius: 2px 2px 0 0;
}

.trend-count,
.trend-date {
  font-size: 12px;
}
</style>
