<script setup lang="ts">
import { computed, onUnmounted, ref } from "vue";

import { createApiClient } from "../api/client";
import { ApiError } from "../api/errors";
import { visibleModuleRoutes } from "../app/navigation";
import { useSessionStore } from "../stores/session";

const session = useSessionStore();
const routes = computed(() => visibleModuleRoutes(session.snapshot));
const shortcuts = computed(() => routes.value.filter(route => Object.hasOwn(descriptions, route.name)));
const descriptions: Record<string, string> = {
  dashboard: "查看健康概况与风险摘要",
  resources: "查看资源状态与监控指标",
  alerts: "查看告警与处理进度",
};
const client = createApiClient();
const liveStatus = ref<string | null>(null);
const failure = ref<ApiError | null>(null);
const loading = ref(false);
let controller: AbortController | null = null;

onUnmounted(() => {
  controller?.abort();
});

async function checkLive(): Promise<void> {
  if (loading.value) return;
  controller = new AbortController();
  const signal = controller.signal;
  loading.value = true;
  liveStatus.value = null;
  failure.value = null;
  try {
    const body = await client.getHealthLive(signal);
    if (signal.aborted) return;
    liveStatus.value = body.status;
  } catch (caught) {
    if (signal.aborted) return;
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
  <section class="card welcome">
    <div>
      <h1>运维工作空间</h1>
      <template v-if="session.snapshot.status !== 'authenticated'">
        <p>登录后查看资源状态、跟踪和处理告警。</p>
        <RouterLink
          class="btn primary"
          to="/login"
        >登录<span aria-hidden="true">→</span></RouterLink>
      </template>
      <p v-else>
        {{ routes.length ? "欢迎回来，" + session.snapshot.subject : "暂无可访问的模块，请联系管理员。" }}
      </p>
    </div>
    <svg
      viewBox="0 0 320 120"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M0 67H78L95 45L118 90L149 12L181 108L208 48L222 67H320"
        stroke="currentColor"
        stroke-width="3"
        stroke-linejoin="round"
      />
      <circle
        cx="256"
        cy="67"
        r="6"
        fill="currentColor"
        stroke="white"
        stroke-width="3"
      />
    </svg>
  </section>
  <nav
    v-if="shortcuts.length"
    aria-label="快捷入口"
  >
    <h2>快捷入口</h2>
    <div class="shortcuts">
      <RouterLink
        v-for="item in shortcuts"
        :key="item.name"
        :to="item.path"
        class="card shortcut"
      >
        <strong>{{ item.title }}</strong>
        <span aria-hidden="true">↗</span>
        <p>{{ descriptions[item.name] }}</p>
      </RouterLink>
    </div>
  </nav>
  <section class="card probe">
    <div class="probe-row">
      <div>
        <h2>API 服务状态</h2>
        <p role="status">
          {{ loading ? "正在检查…" : failure ? "" : liveStatus ? "服务响应：" + liveStatus : "尚未检查" }}
        </p>
      </div>
      <button
        type="button"
        class="btn"
        data-action="health-live"
        :aria-disabled="loading"
        @click="checkLive"
      >
        {{ loading ? "检查中…" : failure ? "重试" : "检查服务状态" }}
      </button>
    </div>
    <p
      v-if="failure"
      role="alert"
    >
      服务状态检查失败：{{ failure.message }}
      <span v-if="failure.requestId">请求编号：{{ failure.requestId }}</span>
    </p>
  </section>
</template>

<style scoped>
.welcome,
.probe-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.welcome {
  padding: clamp(22px, 3vw, 44px);
  background: linear-gradient(110deg, white 30%, var(--pill-blue-bg));
  border-color: var(--info-border);
  margin-bottom: 26px;
}

h1 {
  font-size: clamp(23px, 2.2vw, 32px);
  color: var(--nav);
}

p:not([role="alert"]) {
  margin: 6px 0 0;
  color: var(--muted);
}

.primary {
  margin-top: 22px;
  padding: 10px 22px;
  gap: 16px;
}

svg {
  width: 36%;
  color: var(--blue);
  mask-image: linear-gradient(90deg, transparent, black 40% 78%, transparent);
}

h2 {
  margin: 0 0 12px;
}

.shortcuts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr));
  gap: 16px;
}

.shortcut {
  margin: 0;
  display: grid;
  grid-template-columns: 1fr auto;
  color: var(--nav);
  font-size: 16px;
  text-decoration: none;
}

.shortcut span {
  color: var(--blue);
}

.shortcut p {
  font-size: 14px;
  grid-column: 1 / -1;
}

.shortcut:hover {
  border-color: var(--blue);
  color: var(--blue);
}

.probe {
  margin-top: 20px;
}

.probe-row {
  flex-wrap: wrap;
}

.probe button[aria-disabled="true"] {
  cursor: progress;
}

.probe h2 {
  margin: 0;
}

@media (max-width: 800px) {
  svg { display: none; }
}
</style>
