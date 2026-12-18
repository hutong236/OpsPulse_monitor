<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";

import RawDeliveries from "./RawDeliveries.vue";
import ReportCards from "./ReportCards.vue";
import ReportDrilldown from "./ReportDrilldown.vue";
import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";

type Report = components["schemas"]["AlertReport"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const refresh = useRefreshStore();
const report = ref<Report | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const scopeId = ref("");
const day = ref("");
let controller: AbortController | null = null;

const scopes = computed<string[]>(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return session.snapshot.grants
    .filter((grant) => grant.permission === "report.read")
    .map((grant) => grant.scope);
});

// 业务日边界由服务端 business_timezone（默认 Asia/Shanghai）解释；
// 候选实现：前端按 +08:00 构造本地午夜，时区可配置化随 S7 增强。
function dayBounds(dateText: string): { start: string; end: string } {
  const start = `${dateText}T00:00:00+08:00`;
  const [year, month, day] = dateText.split("-").map(Number);
  const next = new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, (day ?? 1) + 1));
  const end = `${next.toISOString().slice(0, 10)}T00:00:00+08:00`;
  return { start, end };
}

const reportWindow = computed(() => (day.value ? dayBounds(day.value) : null));

function todayText(): string {
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  return formatter.format(new Date());
}

onMounted(() => {
  day.value = todayText();
  const candidates = scopes.value;
  const requested = new URLSearchParams(globalThis.location?.search ?? "").get("scope_id");
  if (requested && candidates.includes(requested)) scopeId.value = requested;
  else if (candidates.length > 0) scopeId.value = candidates[0] ?? "";
  else loaded.value = true;
});

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous || !scopeId.value || !reportWindow.value) return;
    void load();
  },
);

watch([scopeId, day], ([scope, date], [previousScope, previousDay]) => {
  if (scope && date && (scope !== previousScope || date !== previousDay)) void load();
});

async function load(): Promise<void> {
  if (!api || !scopeId.value || !reportWindow.value) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = true;
  refresh.error = null;
  try {
    const params = new URLSearchParams({
      scope_id: scopeId.value,
      start: reportWindow.value.start,
      end: reportWindow.value.end,
    });
    const body = await api.request<Report>(`/api/v1/reports/alerts?${params.toString()}`, {
      signal,
    });
    if (signal.aborted) return;
    report.value = body;
    loaded.value = true;
    failure.value = null;
    refresh.lastSuccessAt = body.as_of;
  } catch (error) {
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "报表加载失败";
  } finally {
    if (controller?.signal === signal) refresh.inflight = false;
  }
}
</script>

<template>
  <section data-page="reports">
    <h1>报表复盘</h1>
    <label>
      业务范围
      <select
        v-model="scopeId"
        data-field="scope-id"
      >
        <option
          v-for="scope in scopes"
          :key="scope"
          :value="scope"
        >
          {{ scope }}
        </option>
      </select>
    </label>
    <label>
      日期（Asia/Shanghai 自然日）
      <input
        v-model="day"
        data-field="report-day"
        type="date"
      >
    </label>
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
      当前账号没有可显示的报表范围
    </p>
    <EmptyState
      v-else-if="loaded && !report"
      title="暂无报表数据"
      description="当前范围还没有可显示的统计"
    />
    <template v-if="report">
      <ReportCards
        :report="report"
        :scope-id="scopeId"
        :window="reportWindow ?? { start: '', end: '' }"
      />
      <ReportDrilldown
        :scope-id="scopeId"
        :window="reportWindow ?? { start: '', end: '' }"
      />
      <RawDeliveries
        v-if="
          session.snapshot.status === 'authenticated' &&
            (session.snapshot.globalPermissions?.includes('raw.read') ?? false)
        "
        :scope-id="scopeId"
        :window="reportWindow ?? { start: '', end: '' }"
      />
      <p data-field="as-of">
        快照时间 {{ new Date(report.as_of).toLocaleString() }}（{{
          report.business_timezone
        }}）
      </p>
    </template>
  </section>
</template>
