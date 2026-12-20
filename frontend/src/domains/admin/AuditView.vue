<script setup lang="ts">
import { inject, onMounted, ref, toRef } from "vue";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useListQuery } from "../../composables/useListQuery";
import { formatDateTime } from "../../lib/format";

type AuditPage = components["schemas"]["AuditPage"];
type Audit = components["schemas"]["AuditModel"];

const api = inject(apiClientKey, null);
const rows = ref<Audit[]>([]);
const total = ref(0);
const page = ref(1);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const timezone = ref<string | undefined>(undefined);
const filters = ref({
  actor: "",
  action: "",
  object: "",
  object_id: "",
  action_prefix: "",
  request_id: "",
  result: "",
  scope_id: "",
  start: "",
  end: "",
});
const detail = ref<Audit | null>(null);

const query = useListQuery(
  {
    actor: toRef(filters.value, "actor"),
    action: toRef(filters.value, "action"),
    object: toRef(filters.value, "object"),
    object_id: toRef(filters.value, "object_id"),
    action_prefix: toRef(filters.value, "action_prefix"),
    request_id: toRef(filters.value, "request_id"),
    result: toRef(filters.value, "result"),
    scope_id: toRef(filters.value, "scope_id"),
    start: toRef(filters.value, "start"),
    end: toRef(filters.value, "end"),
    page,
  },
  { numberKeys: ["page"] },
);

function toIso(value: string): string {
  if (!value.trim()) return "";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? value.trim() : date.toISOString();
}

function onFilter(): void {
  page.value = 1;
  void load();
}

async function load(): Promise<void> {
  if (!api) return;
  try {
    const params = new URLSearchParams();
    for (const key of [
      "actor",
      "action",
      "object",
      "object_id",
      "action_prefix",
      "request_id",
      "result",
      "scope_id",
    ] as const) {
      if (filters.value[key].trim()) params.set(key, filters.value[key].trim());
    }
    const start = toIso(filters.value.start);
    const end = toIso(filters.value.end);
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    params.set("page", String(page.value));
    params.set("page_size", "20");
    const body = await api.request<AuditPage>(`/api/v1/admin/audit-logs?${params.toString()}`);
    rows.value = [...body.items];
    total.value = body.total;
    timezone.value = body.business_timezone;
    loaded.value = true;
    failure.value = null;
    void query.syncToQuery();
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

function openDetail(row: Audit): void {
  detail.value = row;
}

function changePage(delta: number): void {
  page.value = Math.max(1, page.value + delta);
  void load();
}

onMounted(() => {
  query.syncFromQuery();
  void load();
});
</script>

<template>
  <section data-page="audit">
    <h1>操作审计</h1>
    <p>审计记录只读，不能在这里修改。</p>
    <form
      data-form="audit-filters"
      @submit.prevent="onFilter"
    >
      <label>
        操作者
        <input
          v-model="filters.actor"
          data-field="filter-actor"
          name="filter-actor"
          @change="onFilter"
        >
      </label>
      <label>
        动作
        <input
          v-model="filters.action"
          data-field="filter-action"
          name="filter-action"
          @change="onFilter"
        >
      </label>
      <label>
        对象类型
        <input
          v-model="filters.object"
          data-field="filter-object"
          name="filter-object"
          @change="onFilter"
        >
      </label>
      <label>
        对象 ID
        <input
          v-model="filters.object_id"
          data-field="filter-object-id"
          name="filter-object-id"
          @change="onFilter"
        >
      </label>
      <label>
        动作前缀
        <input
          v-model="filters.action_prefix"
          data-field="filter-action-prefix"
          name="action_prefix"
          autocomplete="off"
          placeholder="如 rule."
          @change="onFilter"
        >
      </label>
      <label>
        请求 ID
        <input
          v-model="filters.request_id"
          data-field="filter-request-id"
          name="request_id"
          autocomplete="off"
          placeholder="uuid"
          @change="onFilter"
        >
      </label>
      <label>
        结果
        <select
          v-model="filters.result"
          data-field="filter-result"
          name="result"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="SUCCESS">
            成功
          </option>
          <option value="FAILURE">
            失败
          </option>
          <option value="DENIED">
            拒绝
          </option>
        </select>
      </label>
      <label>
        起始时间
        <input
          v-model="filters.start"
          data-field="filter-start"
          name="start"
          type="datetime-local"
          @change="onFilter"
        >
      </label>
      <label>
        截止时间
        <input
          v-model="filters.end"
          data-field="filter-end"
          name="end"
          type="datetime-local"
          @change="onFilter"
        >
      </label>
    </form>
    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <p
      v-else-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <EmptyState
      v-else-if="loaded && rows.length === 0"
      title="没有审计记录"
      description="当前筛选没有可显示的记录"
    />
    <template v-else>
      <div
        v-if="rows.length > 0"
        class="tablewrap"
      >
        <table data-table="audit">
          <thead>
            <tr>
              <th>时间</th>
              <th>动作</th>
              <th>对象类型</th>
              <th>结果</th>
              <th>操作者</th>
              <th>详情</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in rows"
              :key="row.id"
              :data-audit="row.id"
            >
              <td>{{ formatDateTime(row.occurred_at, timezone) }}</td>
              <td>{{ row.action }}</td>
              <td>{{ row.object_type }}</td>
              <td>
                <span
                  data-badge="result"
                  :data-result="row.result"
                >{{ row.result }}</span>
              </td>
              <td>{{ row.actor_display ?? row.actor_type }}</td>
              <td>
                <button
                  type="button"
                  :data-action="`detail-${row.id}`"
                  @click="openDetail(row)"
                >
                  查看
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginationBar
        :page="page"
        :page-size="20"
        :total="total"
        name-prefix="audit"
        @prev="changePage(-1)"
        @next="changePage(1)"
      >
        <span data-field="audit-total">共 {{ total }} 条，第 {{ page }} 页</span>
      </PaginationBar>
      <div
        v-if="detail"
        data-section="audit-detail"
      >
        <h2>审计明细</h2>
        <dl>
          <dt>动作</dt>
          <dd>{{ detail.action }}</dd>
          <dt>对象类型</dt>
          <dd>{{ detail.object_type }}</dd>
          <dt>对象 ID</dt>
          <dd>{{ detail.object_id ?? "—" }}</dd>
          <dt>范围</dt>
          <dd>{{ detail.scope_id ?? "平台级" }}</dd>
          <dt>request_id</dt>
          <dd>{{ detail.request_id }}</dd>
          <dt>结果</dt>
          <dd>{{ detail.result }}</dd>
          <dt>变更前</dt>
          <dd>
            <pre>{{ detail.before ? JSON.stringify(detail.before, null, 2) : "—" }}</pre>
          </dd>
          <dt>变更后</dt>
          <dd>
            <pre>{{ detail.after ? JSON.stringify(detail.after, null, 2) : "—" }}</pre>
          </dd>
        </dl>
        <button
          type="button"
          data-action="close-detail"
          @click="detail = null"
        >
          关闭明细
        </button>
      </div>
    </template>
  </section>
</template>
