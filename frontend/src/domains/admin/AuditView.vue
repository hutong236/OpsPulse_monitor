<script setup lang="ts">
import { inject, onMounted, ref } from "vue";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";

type AuditPage = components["schemas"]["AuditPage"];
type Audit = components["schemas"]["AuditModel"];

const api = inject(apiClientKey, null);
const rows = ref<Audit[]>([]);
const total = ref(0);
const page = ref(1);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const filters = ref({
  actor: "",
  action: "",
  object: "",
  object_id: "",
  action_prefix: "",
  result: "",
  scope_id: "",
  start: "",
  end: "",
});
const detail = ref<Audit | null>(null);

function onFilter(): void {
  page.value = 1;
  void load();
}

async function load(): Promise<void> {
  if (!api) return;
  try {
    const params = new URLSearchParams();
    for (const key of ["actor", "action", "object", "result", "scope_id", "start", "end"] as const) {
      if (filters.value[key].trim()) params.set(key, filters.value[key].trim());
    }
    params.set("page", String(page.value));
    params.set("page_size", "20");
    const body = await api.request<AuditPage>(`/api/v1/admin/audit-logs?${params.toString()}`);
    rows.value = [...body.items];
    total.value = body.total;
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

function openDetail(row: Audit): void {
  detail.value = row;
}

function nextPage(): void {
  page.value += 1;
  void load();
}

onMounted(() => {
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
          @change="onFilter"
        >
      </label>
      <label>
        动作
        <input
          v-model="filters.action"
          data-field="filter-action"
          @change="onFilter"
        >
      </label>
      <label>
        对象类型
        <input
          v-model="filters.object"
          data-field="filter-object"
          @change="onFilter"
        >
      </label>
      <label>
        对象 ID
        <input
          v-model="filters.object_id"
          data-field="filter-object-id"
          @change="onFilter"
        >
      </label>
      <label>
        动作前缀
        <input
          v-model="filters.action_prefix"
          data-field="filter-action-prefix"
          placeholder="如 rule."
          @change="onFilter"
        >
      </label>
      <label>
        结果
        <select
          v-model="filters.result"
          data-field="filter-result"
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
          placeholder="ISO-8601"
          @change="onFilter"
        >
      </label>
      <label>
        截止时间
        <input
          v-model="filters.end"
          data-field="filter-end"
          placeholder="ISO-8601"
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
      <table
        v-if="rows.length > 0"
        data-table="audit"
      >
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
            <td>{{ new Date(row.occurred_at).toLocaleString() }}</td>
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
      <p data-field="audit-total">
        共 {{ total }} 条，第 {{ page }} 页
      </p>
      <button
        v-if="page * 20 < total"
        type="button"
        data-action="audit-next"
        @click="nextPage"
      >
        下一页
      </button>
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
