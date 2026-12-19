<script setup lang="ts">
import { inject, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";

type DrillPage = components["schemas"]["ReportDrillPage"];
type DrillItem = components["schemas"]["ReportDrillItem"];

const METRIC_LABEL: Record<string, string> = {
  created: "按创建时间",
  closed: "按关闭时间",
  cohort_closed: "当日创建且已关闭",
};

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
const groupFilter = ref("");
const resourceFilter = ref("");
const page = ref(1);
const items = ref<DrillItem[]>([]);
const total = ref(0);
const loaded = ref(false);
const failure = ref<string | null>(null);
let controller: AbortController | null = null;

onMounted(() => {
  const metricQuery = route.query.metric;
  if (typeof metricQuery === "string" && metricQuery in METRIC_LABEL) metric.value = metricQuery;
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

watch([() => props.scopeId, () => props.window.start, () => props.window.end], () => {
  page.value = 1;
  void load();
});

watch([metric, severity, groupFilter, resourceFilter], () => {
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
  <section data-section="report-drilldown">
    <h2>事件下钻</h2>
    <label>
      口径
      <select
        v-model="metric"
        data-field="metric"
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
    <label>
      资源分组 ID
      <input
        v-model="groupFilter"
        data-field="drill-group"
        placeholder="分组 uuid"
      >
    </label>
    <label>
      资源 ID
      <input
        v-model="resourceFilter"
        data-field="drill-resource"
        placeholder="资源 uuid"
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
    <table v-if="items.length > 0">
      <thead>
        <tr>
          <th>标题</th>
          <th>级别</th>
          <th>创建级别</th>
          <th>状态</th>
          <th>创建时间</th>
          <th>关闭时间</th>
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
          <td>{{ new Date(item.created_at).toLocaleString() }}</td>
          <td>
            {{ item.closed_at ? new Date(item.closed_at).toLocaleString() : "—" }}
          </td>
        </tr>
      </tbody>
    </table>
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
