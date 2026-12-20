<script setup lang="ts">
import { useRouter } from "vue-router";
import { formatDateTime } from "../../lib/format";

import type { components } from "../../api/generated/openapi";

type LatestAlertItem = components["schemas"]["LatestAlertItem"];

const props = defineProps<{ items: readonly LatestAlertItem[] }>();
const router = useRouter();

const SEVERITY_LABEL: Record<LatestAlertItem["severity"], string> = {
  P1: "P1 紧急",
  P2: "P2 严重",
  P3: "P3 警告",
  P4: "P4 提示",
};

const STATUS_LABEL: Record<LatestAlertItem["lifecycle_status"], string> = {
  FIRING: "触发中",
  PROCESSING: "处理中",
  RECOVERED: "已恢复",
  CLOSED: "已关闭",
};

function open(id: string): void {
  void router.push({ name: "alert-detail", params: { eventId: id } });
}
</script>

<template>
  <section data-section="latest-alerts">
    <h2>最新告警</h2>
    <p
      v-if="props.items.length === 0"
      data-field="latest-empty"
    >
      暂无告警
    </p>
    <ul
      v-else
      data-list="latest"
    >
      <li
        v-for="item in props.items"
        :key="item.id"
        :data-alert="item.id"
      >
        <button
          type="button"
          :data-action="`open-${item.id}`"
          @click="open(item.id)"
        >
          <span
            data-badge="severity"
            :data-severity="item.severity"
          >{{ SEVERITY_LABEL[item.severity] }}</span>
          {{ item.title }}
        </button>
        <span data-field="latest-meta">
          {{ STATUS_LABEL[item.lifecycle_status] }} ·
          {{ item.resource_name ?? "未绑定" }} ·
          {{ formatDateTime(item.created_at) }}
        </span>
      </li>
    </ul>
  </section>
</template>
