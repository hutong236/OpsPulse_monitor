<script setup lang="ts">
import { computed, inject, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useSessionStore } from "../../stores/session";
import { formatDateTime } from "../../lib/format";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type MaintenanceWindow = components["schemas"]["MaintenanceWindow"];
type MaintenancePreview = components["schemas"]["MaintenancePreview"];

const api = inject(apiClientKey, null);
const route = useRoute();
const session = useSessionStore();
const confirm = useConfirm();

// 维护窗口按 maintenance.manage 授权；候选按名称展示
const maintenanceScopeChoices = computed(() => {
  const snapshot = session.snapshot;
  if (snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(snapshot.grants, snapshot.businessScopes, ["maintenance.manage"]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () => session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

function defaultMaintenanceScope(): string {
  const requested = route.query.scope_id;
  const candidates = maintenanceScopeChoices.value.map((choice) => choice.id);
  // 合法深链按 UUID 回显；非法/越权参数不注入选项，回落到首个授权范围
  if (typeof requested === "string" && candidates.includes(requested)) return requested;
  return candidates[0] ?? "";
}

const scopeId = ref(defaultMaintenanceScope());
useQueryWriteback({ scope_id: scopeId });
const windows = ref<MaintenanceWindow[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const notice = ref("");

const form = ref({ starts_at: "", ends_at: "", resource_ids: "" });
const preview = ref<MaintenancePreview | null>(null);
const creating = ref(false);

const detail = ref<MaintenanceWindow | null>(null);
const detailFailure = ref("");
const actionBusy = ref(false);

// 幂等键按「一次提交意图」生成：网络失败后重试复用同键，服务端按键重放而非重复执行。
const createKey = ref("");
const retryKey = ref("");
const endKey = ref("");

const stateLabel: Record<string, string> = {
  PENDING: "待生效",
  ACTIVE: "生效中",
  PARTIAL: "部分生效",
  FAILED: "失败",
  ENDING: "结束中",
  ENDED: "已结束",
};
const targetLabel: Record<string, string> = {
  PENDING: "待执行",
  ACTIVE: "已静默",
  FAILED: "失败",
  EXPIRED: "已解除",
};

function defaultRange(): { start: string; end: string } {
  const now = new Date();
  const pad = (value: number): string => String(value).padStart(2, "0");
  const fmt = (date: Date): string =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  const start = new Date(now.getTime() + 5 * 60_000);
  const end = new Date(now.getTime() + 2 * 60 * 60_000);
  return { start: fmt(start), end: fmt(end) };
}

form.value.starts_at = defaultRange().start;
form.value.ends_at = defaultRange().end;

async function load(): Promise<void> {
  if (!api || !scopeId.value.trim()) return;
  try {
    const params = new URLSearchParams({ scope_id: scopeId.value.trim() });
    const body = await api.request<{ items: MaintenanceWindow[]; total: number }>(
      `/api/v1/maintenance-windows?${params.toString()}`,
    );
    windows.value = [...body.items];
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function runPreview(): Promise<void> {
  if (!api) return;
  notice.value = "";
  preview.value = null;
  const ids = form.value.resource_ids
    .split(/[,\s]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
  try {
    preview.value = await api.request<MaintenancePreview>(
      "/api/v1/maintenance-windows/preview",
      {
        method: "POST",
        body: {
          scope_id: scopeId.value.trim(),
          starts_at: new Date(form.value.starts_at).toISOString(),
          ends_at: new Date(form.value.ends_at).toISOString(),
          resource_ids: ids,
        },
      },
    );
    createKey.value = crypto.randomUUID();
  } catch (error) {
    notice.value = error instanceof ApiError ? `预览失败：${error.message}` : "预览失败";
  }
}

async function confirmCreate(): Promise<void> {
  if (!api || !preview.value) return;
  creating.value = true;
  try {
    const range = preview.value;
    await api.request("/api/v1/maintenance-windows", {
      method: "POST",
      idempotencyKey: createKey.value,
      body: {
        preview_hash: range.preview_hash,
        scope_id: scopeId.value.trim(),
        starts_at: new Date(form.value.starts_at).toISOString(),
        ends_at: new Date(form.value.ends_at).toISOString(),
        matcher: [...range.matcher],
        am_ids: [...range.am_ids],
      },
    });
    notice.value = "维护窗口已提交，逐目标静默已执行。";
    preview.value = null;
    await load();
  } catch (error) {
    notice.value = error instanceof ApiError ? `创建失败：${error.message}` : "创建失败";
  } finally {
    creating.value = false;
  }
}

async function loadDetail(windowId: string): Promise<void> {
  if (!api) return;
  detailFailure.value = "";
  try {
    detail.value = await api.request<MaintenanceWindow>(
      `/api/v1/maintenance-windows/${windowId}`,
    );
    retryKey.value = crypto.randomUUID();
    endKey.value = crypto.randomUUID();
  } catch (error) {
    detailFailure.value = error instanceof ApiError ? error.message : "查询失败";
  }
}

function openDetail(row: MaintenanceWindow): void {
  void loadDetail(row.id);
}

async function retryWindow(): Promise<void> {
  if (!api || !detail.value || actionBusy.value) return;
  actionBusy.value = true;
  const windowId = detail.value.id;
  detailFailure.value = "";
  try {
    const accepted = await api.request<{ state: string }>(
      `/api/v1/maintenance-windows/${windowId}/retry`,
      {
        method: "POST",
        idempotencyKey: retryKey.value,
        headers: { "If-Match": String(detail.value.version) },
        body: { am_ids: [], reason: "运维重试失败目标" },
      },
    );
    notice.value = `重试完成，当前状态：${accepted.state}`;
    await loadDetail(windowId);
  } catch (error) {
    detailFailure.value = error instanceof ApiError ? error.message : "重试失败";
  } finally {
    actionBusy.value = false;
  }
}

async function endWindow(): Promise<void> {
  if (!api || !detail.value || actionBusy.value) return;
  const values = await confirm.ask({
    title: "结束维护窗口",
    message: "将提前结束本次维护并删除对应 Silence；在途告警不会被自动恢复。",
    confirmLabel: "结束维护",
    danger: true,
  });
  if (!values) return;
  actionBusy.value = true;
  const windowId = detail.value.id;
  detailFailure.value = "";
  try {
    const accepted = await api.request<{ state: string }>(
      `/api/v1/maintenance-windows/${windowId}/end`,
      {
        method: "POST",
        idempotencyKey: endKey.value,
        headers: { "If-Match": String(detail.value.version) },
        body: { reason: "运维提前结束维护" },
      },
    );
    notice.value = `结束完成，当前状态：${accepted.state}`;
    await loadDetail(windowId);
  } catch (error) {
    detailFailure.value = error instanceof ApiError ? error.message : "结束失败";
  } finally {
    actionBusy.value = false;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section data-page="maintenance">
    <h1>维护窗口</h1>
    <p>
      通过 Alertmanager Silence 从源头静默指定资源，逐目标展示实际生效状态。
    </p>
    <form
      data-form="maintenance-scope"
      @submit.prevent="load()"
    >
      <label>
        业务范围
        <select
          v-model="scopeId"
          data-field="scope-id"
          name="scope-id"
          @change="load()"
        >
          <option
            v-for="choice in maintenanceScopeChoices"
            :key="choice.id"
            :value="choice.id"
          >
            {{ choice.label }}
          </option>
        </select>
      </label>
      <button
        type="submit"
        data-action="load-windows"
      >
        加载
      </button>
      <p
        v-if="directoryMissing"
        role="alert"
        data-field="scope-directory-missing"
      >
        {{ SCOPE_DIRECTORY_MISSING_HINT }}
      </p>
    </form>

    <form
      data-form="maintenance-create"
      @submit.prevent="runPreview()"
    >
      <h2>新建维护窗口</h2>
      <label>
        开始时间
        <input
          v-model="form.starts_at"
          data-field="input-starts-at"
          name="input-starts-at"
          type="datetime-local"
        >
      </label>
      <label>
        结束时间
        <input
          v-model="form.ends_at"
          data-field="input-ends-at"
          name="input-ends-at"
          type="datetime-local"
        >
      </label>
      <label>
        资源 ID 列表
        <textarea
          v-model="form.resource_ids"
          data-field="input-resource-ids"
          name="input-resource-ids"
          placeholder="逗号或空格分隔的资源 uuid…"
        />
      </label>
      <button
        type="submit"
        data-action="preview"
      >
        预览影响
      </button>
    </form>

    <div
      v-if="preview"
      class="card"
      data-section="preview"
    >
      <h3>预览结果</h3>
      <ul>
        <li>资源数：{{ preview.resource_count }}</li>
        <li>AM 目标：{{ preview.am_ids.length }} 个</li>
        <li>matcher 条数：{{ preview.matcher.length }}</li>
        <li
          v-for="warning in preview.warnings"
          :key="warning"
          data-field="preview-warning"
        >
          提示：{{ warning }}
        </li>
      </ul>
      <button
        type="button"
        data-action="create"
        :disabled="creating"
        @click="confirmCreate()"
      >
        确认创建
      </button>
    </div>

    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <p
      v-else-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <p
      v-if="notice"
      role="status"
      data-field="notice"
    >
      {{ notice }}
    </p>
    <EmptyState
      v-else-if="loaded && windows.length === 0"
      title="没有维护窗口"
      description="当前业务域没有已创建的维护窗口"
    />
    <table
      v-if="windows.length > 0"
      data-table="maintenance"
    >
      <thead>
        <tr>
          <th>创建时间</th>
          <th>起止</th>
          <th>状态</th>
          <th>目标</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in windows"
          :key="row.id"
          :data-window="row.id"
        >
          <td>{{ formatDateTime(row.created_at) }}</td>
          <td>
            {{ formatDateTime(row.starts_at) }} ~
            {{ formatDateTime(row.ends_at) }}
          </td>
          <td>
            <span
              data-badge="window-state"
              :data-state="row.state"
            >{{ stateLabel[row.state] ?? row.state }}</span>
          </td>
          <td>{{ row.targets.length }} 个</td>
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

    <div
      v-if="detail"
      class="card"
      data-section="window-detail"
    >
      <h3>窗口详情</h3>
      <p>状态：{{ stateLabel[detail.state] ?? detail.state }} · 版本 {{ detail.version }}</p>
      <p
        v-if="detailFailure"
        role="alert"
        data-field="detail-error"
      >
        {{ detailFailure }}
      </p>
      <table data-table="targets">
        <thead>
          <tr>
            <th>AM 实例</th>
            <th>Silence</th>
            <th>期望</th>
            <th>实际</th>
            <th>错误</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="target in detail.targets"
            :key="target.id"
            :data-target="target.id"
          >
            <td>{{ target.am_id }}</td>
            <td>{{ target.silence_id ?? "—" }}</td>
            <td>{{ targetLabel[target.desired_state] ?? target.desired_state }}</td>
            <td>
              <span
                data-badge="target-state"
                :data-state="target.applied_state"
              >{{ targetLabel[target.applied_state] ?? target.applied_state }}</span>
            </td>
            <td>{{ target.error_code ?? "—" }}</td>
          </tr>
        </tbody>
      </table>
      <button
        v-if="detail.state === 'PARTIAL' || detail.state === 'FAILED'"
        type="button"
        data-action="retry"
        :disabled="actionBusy"
        @click="retryWindow()"
      >
        重试失败目标
      </button>
      <button
        v-if="detail.state === 'ACTIVE' || detail.state === 'PARTIAL'"
        type="button"
        data-action="end"
        :disabled="actionBusy"
        @click="endWindow()"
      >
        结束维护
      </button>
      <button
        type="button"
        data-action="close-detail"
        @click="detail = null"
      >
        关闭
      </button>
    </div>
  </section>
  <ConfirmDialog />
</template>
