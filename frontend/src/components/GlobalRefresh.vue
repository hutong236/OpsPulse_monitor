<script setup lang="ts">
import { computed, onUnmounted, watch } from "vue";

import { formatDateTime } from "../lib/format";
import { useRefreshStore } from "../stores/refresh";
import { useSessionStore } from "../stores/session";

const session = useSessionStore();
const refresh = useRefreshStore();
const authenticated = computed(() => session.snapshot.status === "authenticated");
let timer: ReturnType<typeof setInterval> | null = null;

function arm(seconds: number): void {
  if (timer !== null) {
    clearInterval(timer);
    timer = null;
  }
  if (seconds > 0) {
    timer = setInterval(() => {
      refresh.request();
    }, seconds * 1000);
  }
}

watch(
  () => (authenticated.value ? refresh.intervalSeconds : 0),
  (seconds) => {
    arm(seconds);
  },
);

onUnmounted(() => {
  if (timer !== null) clearInterval(timer);
});

function onInterval(event: Event): void {
  const target = event.target;
  if (!(target instanceof HTMLSelectElement)) return;
  const seconds = Number(target.value);
  refresh.intervalSeconds = seconds === 15 || seconds === 30 || seconds === 60 ? seconds : 0;
}
</script>

<template>
  <div
    v-if="authenticated"
    class="global-refresh"
  >
    <button
      type="button"
      class="btn"
      data-action="global-refresh"
      :disabled="refresh.inflight"
      @click="refresh.request()"
    >
      {{ refresh.inflight ? "刷新中…" : "刷新数据" }}
    </button>
    <label>
      自动刷新
      <select
        data-field="refresh-interval"
        name="refresh-interval"
        :value="String(refresh.intervalSeconds)"
        @change="onInterval"
      >
        <option value="0">
          关闭
        </option>
        <option value="15">
          15 秒
        </option>
        <option value="30">
          30 秒
        </option>
        <option value="60">
          60 秒
        </option>
      </select>
    </label>
    <p
      v-if="refresh.lastSuccessAt"
      data-field="last-success"
    >
      最近刷新 {{ formatDateTime(refresh.lastSuccessAt, refresh.lastTimezone) }}
    </p>
    <p
      v-if="refresh.error"
      role="alert"
      data-field="refresh-error"
    >
      {{ refresh.error }}
    </p>
  </div>
</template>
