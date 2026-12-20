<script setup lang="ts">
import { onUnmounted, ref } from "vue";

import { createApiClient } from "../api/client";
import { ApiError } from "../api/errors";
import ErrorState from "../components/ErrorState.vue";

const client = createApiClient();
const liveStatus = ref<string | null>(null);
const failure = ref<ApiError | null>(null);
const loading = ref(false);
let controller: AbortController | null = null;

onUnmounted(() => {
  controller?.abort();
});

async function checkLive(): Promise<void> {
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  loading.value = true;
  failure.value = null;
  try {
    const body = await client.getHealthLive(signal);
    if (signal.aborted) return;
    liveStatus.value = body.status;
  } catch (caught) {
    if (signal.aborted) return;
    liveStatus.value = null;
    failure.value =
      caught instanceof ApiError
        ? caught
        : new ApiError({
            kind: "network",
            message: "网络不可达",
            status: null,
            code: null,
            requestId: null,
          });
  } finally {
    if (!signal.aborted) loading.value = false;
  }
}
</script>

<template>
  <section>
    <h1>OpsPulse Monitor</h1>
    <p>当前会话没有可显示的业务页面。可以用下面的探活检查确认服务进程状态。</p>
    <button
      type="button"
      class="btn"
      data-action="health-live"
      :disabled="loading"
      @click="checkLive"
    >
      {{ loading ? "检查中…" : "检查进程存活" }}
    </button>
    <p
      v-if="liveStatus"
      role="status"
    >
      进程状态：{{ liveStatus }}
    </p>
    <ErrorState
      v-if="failure"
      title="探活失败"
      :message="failure.message"
      :request-id="failure.requestId"
      @retry="checkLive"
    />
  </section>
</template>
