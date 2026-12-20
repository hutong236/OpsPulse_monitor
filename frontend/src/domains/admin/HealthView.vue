<script setup lang="ts">
import { computed, inject, onMounted, ref } from "vue";
import { formatDateTime } from "../../lib/format";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useSessionStore } from "../../stores/session";

type AdminHealth = components["schemas"]["AdminHealth"];
type DeadLetterPage = components["schemas"]["DeadLetterPage"];
type LogEntryPage = components["schemas"]["LogEntryPage"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const health = ref<AdminHealth | null>(null);
const deadLetters = ref<DeadLetterPage | null>(null);
const logs = ref<LogEntryPage | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);

const canManageOps = computed(() => {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.globalPermissions?.includes("health.read") === true;
});

const canReplay = computed(() => {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.globalPermissions?.includes("job.replay") === true;
});

async function load(): Promise<void> {
  if (!api) return;
  try {
    const healthBody = await api.request<AdminHealth>("/api/v1/admin/health");
    health.value = healthBody;
    if (canReplay.value) {
      const dl = await api.request<DeadLetterPage>(
        `/api/v1/admin/dead-letters?limit=${String(20)}`,
      );
      deadLetters.value = dl;
    }
    if (canManageOps.value) {
      const lg = await api.request<LogEntryPage>("/api/v1/admin/logs?limit=50");
      logs.value = lg;
    }
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

onMounted(() => {
  if (canManageOps.value || canReplay.value) void load();
  else loaded.value = true;
});
</script>

<template>
  <section data-page="ops-health">
    <h1>运行状态</h1>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <EmptyState
      v-else-if="loaded && !health && !deadLetters && !logs"
      title="暂无运维数据"
      description="当前账号没有可显示的运行状态"
    />
    <template v-if="health">
      <section
        class="card"
        data-section="health-cards"
      >
        <h2>健康摘要</h2>
        <ul
          class="metrics"
          data-list="health-cards"
        >
          <li
            class="metric"
            data-card="queue_lag"
          >
            <span>队列延迟（秒）</span>
            <strong>{{ health.queue_lag_seconds ?? "暂无数据" }}</strong>
          </li>
          <li
            class="metric"
            data-card="dead_letters"
          >
            <span>死信数量</span>
            <strong>{{ health.dead_letters }}</strong>
          </li>
          <li
            class="metric"
            data-card="notification_failed"
          >
            <span>发送失败</span>
            <strong>{{ health.notification_failures.failed }}</strong>
          </li>
          <li
            class="metric"
            data-card="notification_unknown"
          >
            <span>发送未知</span>
            <strong>{{ health.notification_failures.unknown }}</strong>
          </li>
          <li
            class="metric"
            data-card="drift"
          >
            <span>未生效目标</span>
            <strong>{{ health.drift.targets_not_applied }}</strong>
          </li>
        </ul>
        <p data-field="worker-heartbeat">
          Worker 心跳：{{ health.worker_heartbeat ? formatDateTime(health.worker_heartbeat) : "暂无" }}
        </p>
        <p data-field="integrations">
          集成：Prom {{ health.integrations.prom_total }} / AM
          {{ health.integrations.am_total }}（未就绪 {{ health.integrations.not_ready }}）
        </p>
      </section>
    </template>
    <section
      v-if="deadLetters"
      class="card"
      data-section="dead-letters"
    >
      <h2>死信列表</h2>
      <p
        v-if="deadLetters.items.length === 0"
        data-field="no-dead-letters"
      >
        没有死信
      </p>
      <div
        v-else
        class="tablewrap"
      >
        <table>
          <thead>
            <tr>
              <th>接收时间</th>
              <th>来源</th>
              <th>级别</th>
              <th>尝试次数</th>
              <th>错误码</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in deadLetters.items"
              :key="item.id"
              :data-dead-letter="item.id"
            >
              <td>{{ formatDateTime(item.received_at) }}</td>
              <td>{{ item.source_key }}</td>
              <td>{{ item.severity }}</td>
              <td>{{ item.attempts }}</td>
              <td>{{ item.error_code ?? "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <section
      v-if="logs"
      data-section="run-logs"
    >
      <h2>运行日志</h2>
      <p
        v-if="logs.items.length === 0"
        data-field="no-logs"
      >
        没有运行日志
      </p>
      <ul
        v-else
        data-list="run-logs"
      >
        <li
          v-for="entry in logs.items"
          :key="`${entry.component}-${entry.occurred_at}`"
          :data-log="entry.component"
        >
          {{ formatDateTime(entry.occurred_at) }} ·
          {{ entry.component }} · {{ entry.level }} · {{ entry.message }}
        </li>
      </ul>
    </section>
  </section>
</template>
