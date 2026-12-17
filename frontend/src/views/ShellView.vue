<script setup lang="ts">
import { onUnmounted, ref } from "vue";

import { createApiClient } from "../api/client";
import { ApiError } from "../api/errors";
import ConflictState from "../components/ConflictState.vue";
import EmptyState from "../components/EmptyState.vue";
import ErrorState from "../components/ErrorState.vue";
import ForbiddenState from "../components/ForbiddenState.vue";
import UnauthenticatedState from "../components/UnauthenticatedState.vue";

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
    <p>这是 Vue 工程骨架。业务页面尚未交付，当前生产会话固定为未认证。</p>
    <button
      type="button"
      data-action="health-live"
      :disabled="loading"
      @click="checkLive"
    >
      检查进程存活
    </button>
    <p v-if="liveStatus">
      进程状态：{{ liveStatus }}
    </p>
    <ErrorState
      v-if="failure"
      title="探针失败"
      :message="failure.message"
      :request-id="failure.requestId"
      @retry="checkLive"
    />
  </section>
  <section aria-label="状态组件预览">
    <h2>状态组件预览</h2>
    <p>示例数据，不是当前会话，也不是角色开关。</p>
    <EmptyState
      title="没有数据"
      description="当前范围没有可显示的记录"
    />
    <ErrorState
      title="请求失败"
      message="网络不可达"
      request-id="11111111-1111-4111-8111-111111111111"
    />
    <UnauthenticatedState :return-to="null" />
    <ForbiddenState />
    <ConflictState
      message="事件已更新，请刷新后重试"
      code="VERSION_CONFLICT"
      request-id="11111111-1111-4111-8111-111111111111"
      :current-version="4"
    />
  </section>
</template>
