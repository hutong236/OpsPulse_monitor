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
const loaded = ref(false);
const failure = ref<ApiError | null>(null);

async function load(): Promise<void> {
  if (!api) return;
  try {
    const page = await api.request<AuditPage>("/api/v1/admin/audit-logs");
    rows.value = [...page.items];
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section>
    <h1>操作审计</h1>
    <p>审计记录只读，不能在这里修改。</p>
    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <EmptyState
      v-else-if="loaded && rows.length === 0"
      title="没有审计记录"
      description="当前授权范围没有可显示的记录"
    />
    <table v-else-if="rows.length > 0">
      <thead>
        <tr>
          <th>时间</th>
          <th>动作</th>
          <th>结果</th>
          <th>操作者</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="row.id"
        >
          <td>{{ row.occurred_at }}</td>
          <td>{{ row.action }}</td>
          <td>{{ row.result }}</td>
          <td>{{ row.actor_display ?? row.actor_type }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
