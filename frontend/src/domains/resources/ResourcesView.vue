<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useListQuery } from "../../composables/useListQuery";
import { formatDateTime } from "../../lib/format";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";

type ResourcePage = components["schemas"]["ResourcePage"];
type Resource = components["schemas"]["ResourceModel"];
type HealthStatus = components["schemas"]["HealthModel"]["status"];

const STATUS_LABEL: Record<HealthStatus, string> = {
  NORMAL: "正常",
  WARNING: "预警",
  CRITICAL: "严重",
  UNKNOWN: "未知",
};

const api = inject(apiClientKey, null);
const session = useSessionStore();
const refresh = useRefreshStore();
const items = ref<Resource[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const search = ref("");
const status = ref("");
const environment = ref("");
const groupFilter = ref("");
const name = ref("");
const resourceType = ref("node");
const ip = ref("");
const scopeId = ref("");
const listScope = ref("");
const timezone = ref<string | undefined>(undefined);
let searchTimer: ReturnType<typeof setTimeout> | null = null;
let controller: AbortController | null = null;

const query = useListQuery(
  {
    scope_id: listScope,
    search,
    status,
    environment,
    group_id: groupFilter,
    page,
  },
  { numberKeys: ["page"] },
);

const canManage = computed(() => {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.grants.some((grant) => grant.permission === "resource.manage");
});

// 登记表单的业务范围候选：resource.manage 授权范围，按名称展示
const manageScopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(session.snapshot.grants, session.snapshot.businessScopes, [
    "resource.manage",
  ]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () =>
    session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

onMounted(() => {
  query.syncFromQuery();
  void load(false);
});

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous) return;
    void load(true);
  },
);

function scheduleSearch(): void {
  if (searchTimer !== null) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    page.value = 1;
    void load(false);
  }, 300);
}

function onStatus(): void {
  page.value = 1;
  void load(false);
}

function changePage(delta: number): void {
  page.value = Math.max(1, page.value + delta);
  void load(false);
}

async function load(refreshProjection: boolean): Promise<void> {
  if (!api) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = refreshProjection;
  if (refreshProjection) refresh.error = null;
  try {
    if (refreshProjection) {
      const ids = items.value.slice(0, 20).map((item) => item.id);
      await api.request("/api/v1/resources/refresh", {
        method: "POST",
        body: { resource_ids: ids },
        signal,
        csrfToken: session.csrfToken(),
      });
    }
    const params = new URLSearchParams();
    if (listScope.value.trim()) params.set("scope_id", listScope.value.trim());
    if (search.value.trim()) params.set("search", search.value.trim());
    if (status.value) params.set("status", status.value);
    if (environment.value.trim()) params.set("environment", environment.value.trim());
    if (groupFilter.value.trim()) params.set("group_id", groupFilter.value.trim());
    params.set("page", String(page.value));
    params.set("page_size", String(pageSize.value));
    params.set("sort", "status");
    const body = await api.request<ResourcePage>(`/api/v1/resources?${params.toString()}`, { signal });
    if (signal.aborted) return;
    items.value = [...body.items];
    total.value = body.total;
    timezone.value = body.business_timezone;
    loaded.value = true;
    failure.value = null;
    if (refreshProjection) refresh.recordSuccess(body.as_of, body.business_timezone);
    await query.syncToQuery();
  } catch (error) {
    if (signal.aborted) return;
    const apiError = error instanceof ApiError ? error : null;
    failure.value = apiError;
    if (refreshProjection) {
      refresh.error = apiError?.message ?? "刷新失败，保留上次成功结果";
    }
  } finally {
    if (!signal.aborted) refresh.inflight = false;
  }
}

async function createResource(): Promise<void> {
  if (!api) return;
  try {
    await api.request("/api/v1/resources", {
      method: "POST",
      csrfToken: session.csrfToken(),
      body: {
        scope_id: scopeId.value,
        name: name.value,
        type: resourceType.value,
        ip: ip.value || null,
        environment: "lab",
        enabled: true,
      },
    });
    name.value = "";
    ip.value = "";
    failure.value = null;
    await load(false);
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

function metricCell(resource: Resource, key: "cpu" | "memory"): string {
  const current = resource.health.metrics[key];
  const last = resource.health.last_good_metrics[key];
  if (current?.fresh) return `${current.value}（新鲜）`;
  if (current) return `${current.value}（陈旧 ${formatDateTime(current.observed_at, timezone.value)}）`;
  if (last) return `${last.value}（最后成功值 ${formatDateTime(last.observed_at, timezone.value)}）`;
  return "暂无数据";
}

function rowHint(resource: Resource): string {
  if (resource.health.refresh_error_code && resource.health.last_good_metrics.cpu) {
    return "刷新失败，展示最后成功值";
  }
  if (resource.health.freshness === "STALE") return "数据已陈旧";
  if (resource.health.status === "UNKNOWN") return "未知";
  return "";
}
</script>

<template>
  <section>
    <h1>资源监控</h1>
    <p>名称、IP、类型、负责人之间为或匹配；状态和环境与搜索同时生效。</p>
    <form @submit.prevent="scheduleSearch">
      <label>
        搜索
        <input
          v-model="search"
          data-field="search"
          name="search"
          type="search"
          @input="scheduleSearch"
        >
      </label>
      <label>
        状态
        <select
          v-model="status"
          data-field="status"
          name="status"
          @change="onStatus"
        >
          <option value="">
            全部
          </option>
          <option value="NORMAL">
            正常
          </option>
          <option value="WARNING">
            预警
          </option>
          <option value="CRITICAL">
            严重
          </option>
          <option value="UNKNOWN">
            未知
          </option>
        </select>
      </label>
      <label>
        环境
        <input
          v-model="environment"
          data-field="environment"
          name="environment"
          @change="onStatus"
        >
      </label>
      <label>
        资源分组 ID
        <input
          v-model="groupFilter"
          data-field="group-filter"
          name="group-filter"
          placeholder="分组 uuid…"
          @change="onStatus"
        >
      </label>
    </form>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <EmptyState
      v-if="loaded && items.length === 0"
      title="没有资源"
      description="当前范围没有可显示的资源"
    />
    <div
      v-if="items.length > 0"
      class="tablewrap"
    >
      <table>
        <thead>
          <tr>
            <th>名称</th>
            <th>IP</th>
            <th>类型</th>
            <th>负责人</th>
            <th>状态</th>
            <th>CPU</th>
            <th>内存</th>
            <th>采集时间</th>
            <th>提示</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="resource in items"
            :key="resource.id"
            :data-resource="resource.id"
          >
            <td>{{ resource.name }}</td>
            <td>{{ resource.ip ?? "暂无数据" }}</td>
            <td>{{ resource.type }}</td>
            <td>{{ resource.owner_display_name ?? "未指定" }}</td>
            <td>{{ STATUS_LABEL[resource.health.status] }}</td>
            <td>{{ metricCell(resource, "cpu") }}</td>
            <td>{{ metricCell(resource, "memory") }}</td>
            <td>{{ formatDateTime(resource.health.metrics_observed_at ?? resource.health.observed_at, timezone) }}</td>
            <td>{{ rowHint(resource) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <PaginationBar
      :page="page"
      :page-size="pageSize"
      :total="total"
      name-prefix="resources"
      @prev="changePage(-1)"
      @next="changePage(1)"
    >
      <span data-field="page-total">共 {{ total }} 条，第 {{ page }} 页</span>
    </PaginationBar>
    <form
      v-if="canManage"
      data-form="create-resource"
      @submit.prevent="createResource"
    >
      <h2>登记资源</h2>
      <label>
        业务范围
        <select
          v-model="scopeId"
          data-field="scope-id"
          name="scope-id"
        >
          <option
            value=""
            disabled
          >
            请选择业务范围
          </option>
          <option
            v-for="choice in manageScopeChoices"
            :key="choice.id"
            :value="choice.id"
          >
            {{ choice.label }}
          </option>
        </select>
      </label>
      <label>
        名称
        <input
          v-model="name"
          data-field="name"
          name="name"
        >
      </label>
      <label>
        类型
        <input
          v-model="resourceType"
          data-field="type"
          name="type"
        >
      </label>
      <label>
        IP
        <input
          v-model="ip"
          data-field="ip"
          name="ip"
        >
      </label>
      <button
        type="submit"
        data-action="create-resource"
      >
        保存
      </button>
      <p
        v-if="directoryMissing"
        role="alert"
        data-field="scope-directory-missing"
      >
        {{ SCOPE_DIRECTORY_MISSING_HINT }}
      </p>
    </form>
  </section>
</template>
