<script setup lang="ts">
import { inject, onMounted, ref, watch } from "vue";
import { formatDateTime } from "../../lib/format";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useQueryWriteback } from "../../composables/useListQuery";

type DrillPage = components["schemas"]["ReportDrillPage"];
type DrillItem = components["schemas"]["ReportDrillItem"];

const METRIC_LABEL: Record<string, string> = {
  created: "按创建时间",
  closed: "按关闭时间",
  cohort_closed: "当日创建且已关闭",
  close_reason: "按关闭原因",
};

// FR-RPT-06：原因下钻；UNKNOWN 表示后端 close_reason IS NULL（原因未知单列）。
const REASONS: Array<{ value: string; label: string }> = [
  { value: "RESOLVED_CONFIRMED", label: "恢复确认" },
  { value: "FALSE_POSITIVE", label: "误报" },
  { value: "DUPLICATE", label: "重复" },
  { value: "KNOWN_ISSUE", label: "已知问题" },
  { value: "OTHER", label: "其他" },
  { value: "UNKNOWN", label: "原因未知" },
];

const CLOSE_REASON_LABEL: Record<string, string> = Object.fromEntries(
  REASONS.map((reason) => [reason.value, reason.label]),
);

const STATUS_LABEL: Record<DrillItem["lifecycle_status"], string> = {
  FIRING: "触发中",
  PROCESSING: "处理中",
  RECOVERED: "已恢复",
  CLOSED: "已关闭",
};

const api = inject(apiClientKey, null);
const route = useRoute();
const props = defineProps<{
  scopeId: string;
  window: { start: string; end: string };
}>();
const metric = ref("created");
const severity = ref("");
const reason = ref("");
const groupFilter = ref("");
const resourceFilter = ref("");
const page = ref(1);
const items = ref<DrillItem[]>([]);
const total = ref(0);
const loaded = ref(false);
const failure = ref<string | null>(null);
let controller: AbortController | null = null;

// 筛选与分页回写 URL，刷新/分享后可还原
useQueryWriteback({ metric, severity, reason, group: groupFilter, resource: resourceFilter, page });

onMounted(() => {
  const metricQuery = route.query.metric;
  if (typeof metricQuery === "string" && metricQuery in METRIC_LABEL) metric.value = metricQuery;
  const reasonQuery = route.query.reason;
  if (typeof reasonQuery === "string" && REASONS.some((item) => item.value === reasonQuery)) {
    reason.value = reasonQuery;
  }
  const severityQuery = route.query.severity;
  if (typeof severityQuery === "string") severity.value = severityQuery;
  const groupQuery = route.query.group;
  if (typeof groupQuery === "string") groupFilter.value = groupQuery;
  const resourceQuery = route.query.resource;
  if (typeof resourceQuery === "string") resourceFilter.value = resourceQuery;
  const requestedPage = Number(route.query.page);
  if (Number.isInteger(requestedPage) && requestedPage > 1) page.value = requestedPage;
  void load();
});

watch(
  () => route.query.metric,
  (value) => {
    if (typeof value === "string" && value in METRIC_LABEL && value !== metric.value) {
      metric.value = value;
    }
  },
);

watch(
  () => route.query.reason,
  (value) => {
    if (typeof value === "string" && value !== reason.value) reason.value = value;
  },
);

watch([() => props.scopeId, () => props.window.start, () => props.window.end], () => {
  page.value = 1;
  void load();
});

watch([metric, severity, reason, groupFilter, resourceFilter], () => {
  page.value = 1;
  void load();
});

function nextPage(): void {
  page.value += 1;
  void load();
}

async function load(): Promise<void> {
  if (!api || !props.scopeId || !props.window.start) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  try {
    const params = new URLSearchParams({
      scope_id: props.scopeId,
      start: props.window.start,
      end: props.window.end,
      metric: metric.value,
      page: String(page.value),
      page_size: "20",
    });
    if (severity.value) params.set("severity", severity.value);
    if (metric.value === "close_reason" && reason.value) params.set("reason", reason.value);
    if (groupFilter.value.trim()) params.set("group_id", groupFilter.value.trim());
    if (resourceFilter.value.trim()) params.set("resource_id", resourceFilter.value.trim());
    const body = await api.request<DrillPage>(`/api/v1/reports/alerts/drilldown?${params}`, {
      signal,
    });
    if (signal.aborted) return;
    items.value = [...body.items];
    total.value = body.total;
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error.message : "下钻加载失败";
  }
}
</script>

<template>
  <section
    class="card"
    data-section="report-drilldown"
  >
    <h2>事件下钻</h2>
    <label>
      口径
      <select
        v-model="metric"
        data-field="metric"
        name="metric"
      >
        <option
          v-for="(label, key) in METRIC_LABEL"
          :key="key"
          :value="key"
        >
          {{ label }}
        </option>
      </select>
    </label>
    <label>
      创建级别
      <select
        v-model="severity"
        data-field="severity"
        name="severity"
      >
        <option value="">
          全部
        </option>
        <option
          v-for="level in ['P1', 'P2', 'P3', 'P4']"
          :key="level"
          :value="level"
        >
          {{ level }}
        </option>
      </select>
    </label>
    <label
      v-if="metric === 'close_reason'"
    >
      关闭原因
      <select
        v-model="reason"
        data-field="reason"
        name="reason"
      >
        <option
          v-for="item in REASONS"
          :key="item.value"
          :value="item.value"
        >
          {{ item.label }}
        </option>
      </select>
    </label>
    <label>
      资源分组 ID
      <input
        v-model="groupFilter"
        data-field="drill-group"
        name="drill-group"
        placeholder="分组 uuid…"
        autocomplete="off"
        spellcheck="false"
      >
    </label>
    <label>
      资源 ID
      <input
        v-model="resourceFilter"
        data-field="drill-resource"
        name="drill-resource"
        placeholder="资源 uuid…"
        autocomplete="off"
        spellcheck="false"
      >
    </label>
    <p
      v-if="failure"
      role="alert"
      data-field="drill-error"
    >
      {{ failure }}
    </p>
    <EmptyState
      v-else-if="loaded && items.length === 0"
      title="没有事件"
      description="当前口径与筛选没有可显示的事件"
    />
    <div class="tablewrap">
      <table v-if="items.length > 0">
        <thead>
          <tr>
            <th>标题</th>
            <th>级别</th>
            <th>创建级别</th>
            <th>状态</th>
            <th>创建时间</th>
            <th>关闭时间</th>
            <th>关闭原因</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in items"
            :key="item.id"
            :data-event="item.id"
          >
            <td>{{ item.title }}</td>
            <td>
              <span
                data-badge="severity"
                :data-severity="item.severity"
              >{{ item.severity }}</span>
            </td>
            <td>{{ item.created_severity }}</td>
            <td>{{ STATUS_LABEL[item.lifecycle_status] }}</td>
            <td>{{ formatDateTime(item.created_at) }}</td>
            <td>
              {{ item.closed_at ? formatDateTime(item.closed_at) : "—" }}
            </td>
            <td data-field="close-reason">
              {{ item.close_reason == null ? "原因未知" : (CLOSE_REASON_LABEL[item.close_reason] ?? item.close_reason) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p data-field="drill-total">
      共 {{ total }} 条，第 {{ page }} 页
    </p>
    <button
      v-if="page * 20 < total"
      type="button"
      data-action="drill-next"
      @click="nextPage"
    >
      下一页
    </button>
  </section>
</template>
