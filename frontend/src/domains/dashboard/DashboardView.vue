<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import HealthGuidance from "./HealthGuidance.vue";
import LatestAlerts from "./LatestAlerts.vue";
import RiskList from "./RiskList.vue";
import SummaryCards from "./SummaryCards.vue";
import TrendChart from "./TrendChart.vue";
import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";
import { useQueryWriteback } from "../../composables/useListQuery";
import { formatDateTime } from "../../lib/format";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type Summary = components["schemas"]["DashboardSummary"];

const api = inject(apiClientKey, null);
const route = useRoute();
const session = useSessionStore();
const refresh = useRefreshStore();
const summary = ref<Summary | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const scopeId = ref("");
let controller: AbortController | null = null;

const scopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(
    session.snapshot.grants,
    session.snapshot.businessScopes,
    ["dashboard.read"],
  );
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () =>
    session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

// 范围变更回写 URL，刷新/分享后可还原
useQueryWriteback({ scope_id: scopeId });

onMounted(() => {
  const requested = route.query.scope_id;
  const candidates = scopeChoices.value.map((choice) => choice.id);
  if (typeof requested === "string" && candidates.includes(requested)) scopeId.value = requested;
  else if (candidates.length > 0) scopeId.value = candidates[0] ?? "";
  else loaded.value = true;
});

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous || !scopeId.value) return;
    void load();
  },
);

watch(scopeId, (value, previous) => {
  if (value && value !== previous) {
    // 切换范围先清空上一范围摘要，避免卡片短暂显示旧范围数据
    summary.value = null;
    void load();
  }
  if (!value) loaded.value = true;
});

async function load(): Promise<void> {
  if (!api || !scopeId.value) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = true;
  refresh.error = null;
  try {
    const params = new URLSearchParams({ scope_id: scopeId.value });
    const body = await api.request<Summary>(`/api/v1/dashboard/summary?${params.toString()}`, {
      signal,
    });
    if (signal.aborted) return;
    summary.value = body;
    loaded.value = true;
    failure.value = null;
    refresh.recordSuccess(body.as_of, body.business_timezone);
  } catch (error) {
    // 本请求已被新请求取消：静默让位，避免覆盖新请求的状态
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "工作台加载失败";
  } finally {
    // 仅当仍是当前请求时才熄灭 loading，避免被取消的旧请求提前复位
    if (controller?.signal === signal) refresh.inflight = false;
  }
}
</script>

<template>
  <section data-page="dashboard">
    <h1>工作台</h1>
    <label>
      业务范围
      <select
        v-model="scopeId"
        data-field="scope-id"
        name="scope-id"
      >
        <option
          v-for="choice in scopeChoices"
          :key="choice.id"
          :value="choice.id"
        >
          {{ choice.label }}
        </option>
      </select>
    </label>
    <p
      v-if="directoryMissing"
      role="alert"
      data-field="scope-directory-missing"
    >
      {{ SCOPE_DIRECTORY_MISSING_HINT }}
    </p>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <p
      v-else-if="loaded && !scopeId"
      data-field="no-scope"
    >
      当前账号没有可显示的工作台范围
    </p>
    <EmptyState
      v-else-if="loaded && !summary"
      title="暂无工作台数据"
      description="当前范围还没有可显示的摘要"
    />
    <template v-if="summary">
      <HealthGuidance
        :summary="summary"
        :scope-id="scopeId"
      />
      <SummaryCards
        :summary="summary"
        :scope-id="scopeId"
      />
      <TrendChart :days="summary.trend_7d" />
      <RiskList
        :items="summary.risk_objects"
        :scope-id="scopeId"
      />
      <LatestAlerts :items="summary.latest_alerts" />
      <p data-field="as-of">
        快照时间 {{ formatDateTime(summary.as_of, summary.business_timezone) }}（{{
          summary.business_timezone
        }}）
      </p>
    </template>
  </section>
</template>
