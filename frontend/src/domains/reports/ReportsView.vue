<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import { formatDateTime } from "../../lib/format";

import RawDeliveries from "./RawDeliveries.vue";
import ReportCards from "./ReportCards.vue";
import ReportDrilldown from "./ReportDrilldown.vue";
import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type Report = components["schemas"]["AlertReport"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const refresh = useRefreshStore();
const report = ref<Report | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const scopeId = ref("");
const groupBy = ref("day,severity");

const dimensionByCombo: Record<string, string[]> = {
  "day,severity": ["day", "severity"],
  day: ["day"],
  severity: ["severity"],
  resource: ["resource"],
  group: ["group"],
  "group,severity": ["group", "severity"],
};

const dimensionLabels: Record<string, string> = {
  day: "日期",
  severity: "级别",
  resource: "资源",
  group: "分组",
};

const breakdownColumns = computed(() => {
  const dims = dimensionByCombo[groupBy.value] ?? ["day"];
  return dims.map((dim) => ({ key: dim, label: dimensionLabels[dim] ?? dim }));
});

function cellValue(key: Record<string, unknown>, column: string): string {
  const value = key[column];
  if (value == null) return "—";
  return String(value);
}
const day = ref("");
let controller: AbortController | null = null;

// 范围/口径变更回写 URL，刷新/分享后可还原
useQueryWriteback({ scope_id: scopeId, day, group_by: groupBy });

const scopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(session.snapshot.grants, session.snapshot.businessScopes, [
    "report.read",
  ]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () =>
    session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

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
  const candidates = scopeChoices.value.map((choice) => choice.id);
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
    if (groupBy.value.trim()) params.set("group_by", groupBy.value.trim());
    const body = await api.request<Report>(`/api/v1/reports/alerts?${params.toString()}`, {
      signal,
    });
    if (signal.aborted) return;
    report.value = body;
    loaded.value = true;
    failure.value = null;
    refresh.recordSuccess(body.as_of, body.business_timezone);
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
    <label>
      日期（Asia/Shanghai 自然日）
      <input
        v-model="day"
        data-field="report-day"
        name="report-day"
        type="date"
      >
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
      <section
        class="card"
        data-section="breakdown"
      >
        <h3>多维下钻</h3>
        <label>
          聚合维度
          <select
            v-model="groupBy"
            data-field="group-by"
            name="group-by"
            @change="load()"
          >
            <option value="day,severity">时间 + 级别</option>
            <option value="day">时间</option>
            <option value="severity">级别</option>
            <option value="resource">资源</option>
            <option value="group">资源分组</option>
            <option value="group,severity">分组 + 级别</option>
          </select>
        </label>
        <div
          v-if="report && (report.breakdown?.length ?? 0) > 0"
          class="tablewrap"
        >
          <table
            data-table="breakdown"
          >
            <thead>
              <tr>
                <th
                  v-for="column in breakdownColumns"
                  :key="column.key"
                >
                  {{ column.label }}
                </th>
                <th>创建数</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in report.breakdown ?? []"
                :key="JSON.stringify(row.key)"
                :data-breakdown="`${row.key.day ?? row.key.severity ?? row.key.group_name ?? row.key.resource_name ?? ''}`"
              >
                <td
                  v-for="column in breakdownColumns"
                  :key="column.key"
                  :data-dimension="column.key"
                >
                  {{ cellValue(row.key, column.key) }}
                </td>
                <td class="tnum">
                  {{ row.created }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p
          v-else
          data-field="no-breakdown"
        >
          当前维度没有样本。
        </p>
      </section>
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
        快照时间 {{ formatDateTime(report.as_of) }}（{{
          report.business_timezone
        }}）
      </p>
    </template>
  </section>
</template>
