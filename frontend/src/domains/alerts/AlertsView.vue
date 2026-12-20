<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import ManualAlert from "./ManualAlert.vue";
import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useListQuery } from "../../composables/useListQuery";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";

type AlertPage = components["schemas"]["AlertEventPage"];
type AlertItem = components["schemas"]["AlertEventModel"];
type QuarantinePage = components["schemas"]["QuarantineRawPage"];

const SEVERITY_LABEL: Record<AlertItem["severity"], string> = {
  P1: "P1 紧急",
  P2: "P2 严重",
  P3: "P3 警告",
  P4: "P4 提示",
};

const STATUS_LABEL: Record<AlertItem["lifecycle_status"], string> = {
  FIRING: "触发中",
  PROCESSING: "处理中",
  RECOVERED: "已恢复",
  CLOSED: "已关闭",
};

const MAPPING_LABEL: Record<AlertItem["mapping_state"], string> = {
  BOUND: "已绑定",
  PENDING_BIND: "待绑定",
  QUARANTINE: "隔离",
};

const CLOSE_REASON_LABEL: Record<NonNullable<AlertItem["close_reason"]>, string> = {
  RESOLVED_CONFIRMED: "已确认恢复",
  FALSE_POSITIVE: "误报",
  DUPLICATE: "重复告警",
  KNOWN_ISSUE: "已知问题",
  OTHER: "其他",
};

const api = inject(apiClientKey, null);
const router = useRouter();
const session = useSessionStore();
const refresh = useRefreshStore();
const items = ref<AlertItem[]>([]);
const quarantined = ref<QuarantinePage["items"]>([]);
const total = ref(0);
const page = ref(1);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const search = ref("");
const severity = ref("");
const createdSeverity = ref("");
const lifecycle = ref("");
const source = ref("");
const residual = ref("");
const muted = ref("");
const scopeFilter = ref("");
const nodeFilter = ref("");
const sourceStillFiring = ref("");
const ownerId = ref("");
const createdFrom = ref("");
const createdTo = ref("");
let searchTimer: ReturnType<typeof setTimeout> | null = null;
let controller: AbortController | null = null;

const query = useListQuery(
  {
    search,
    severity,
    created_severity: createdSeverity,
    lifecycle,
    source,
    residual,
    muted,
    scope_id: scopeFilter,
    node_id: nodeFilter,
    source_still_firing: sourceStillFiring,
    owner_id: ownerId,
    created_from: createdFrom,
    created_to: createdTo,
    page,
  },
  { numberKeys: ["page"] },
);

function toIso(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  const date = new Date(trimmed);
  return Number.isNaN(date.valueOf()) ? trimmed : date.toISOString();
}

const canSeeQuarantine = computed(() => {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.globalPermissions?.includes("raw.unbound.read") === true;
});

onMounted(() => {
  query.syncFromQuery();
  void load();
});

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous) return;
    void load();
  },
);

function scheduleSearch(): void {
  if (searchTimer !== null) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    page.value = 1;
    void load();
  }, 300);
}

function onFilter(): void {
  page.value = 1;
  void load();
}

function changePage(delta: number): void {
  page.value = Math.max(1, page.value + delta);
  void load();
}

async function load(): Promise<void> {
  if (!api) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  refresh.inflight = true;
  refresh.error = null;
  try {
    const params = new URLSearchParams();
    if (scopeFilter.value.trim()) params.set("scope_id", scopeFilter.value.trim());
    if (nodeFilter.value.trim()) params.set("node_id", nodeFilter.value.trim());
    if (search.value.trim()) params.set("search", search.value.trim());
    if (severity.value) params.set("severity", severity.value);
    if (createdSeverity.value) params.set("created_severity", createdSeverity.value);
    if (lifecycle.value) params.set("lifecycle", lifecycle.value);
    if (source.value.trim()) params.set("source", source.value.trim());
    if (residual.value) params.set("residual", residual.value);
    if (muted.value) params.set("muted", muted.value);
    if (sourceStillFiring.value) params.set("source_still_firing", sourceStillFiring.value);
    if (ownerId.value.trim()) params.set("owner_id", ownerId.value.trim());
    const createdFromIso = toIso(createdFrom.value);
    const createdToIso = toIso(createdTo.value);
    if (createdFromIso) params.set("created_from", createdFromIso);
    if (createdToIso) params.set("created_to", createdToIso);
    params.set("page", String(page.value));
    params.set("page_size", "20");
    const body = await api.request<AlertPage>(`/api/v1/alerts?${params.toString()}`, { signal });
    items.value = body.items.map((item) => item);
    total.value = body.total;
    void query.syncToQuery();
    if (canSeeQuarantine.value) {
      const isolated = await api.request<QuarantinePage>("/api/v1/alerts/quarantine", { signal });
      quarantined.value = isolated.items.map((item) => item);
    } else {
      quarantined.value = [];
    }
    loaded.value = true;
    failure.value = null;
    refresh.recordSuccess(body.as_of, body.business_timezone);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") return;
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "告警列表加载失败";
  } finally {
    refresh.inflight = false;
  }
}

function openDetail(id: string): void {
  void router.push({ name: "alert-detail", params: { eventId: id } });
}

// 预设状态视图（设计 06 AlertTabs）：映射到现有查询参数，页签不显示计数（后端无分组计数接口）。
const VIEWS: Array<{ key: string; label: string; params: Record<string, string> }> = [
  { key: "all", label: "全部", params: {} },
  { key: "active", label: "未恢复", params: { lifecycle: "FIRING,PROCESSING" } },
  {
    key: "actionable",
    label: "需响应",
    params: { lifecycle: "FIRING,PROCESSING", muted: "false" },
  },
  { key: "muted", label: "静默活动", params: { lifecycle: "FIRING,PROCESSING", muted: "true" } },
  { key: "pending", label: "待归档", params: { lifecycle: "RECOVERED" } },
  { key: "residual", label: "源残留", params: { residual: "true" } },
];

const activeView = computed(() => {
  for (const view of VIEWS) {
    const expected = Object.entries(view.params);
    const matches =
      expected.every(([key, value]) => {
        const refMap: Record<string, typeof lifecycle> = {
          lifecycle,
          muted,
          residual,
        };
        return refMap[key]?.value === value;
      }) &&
      Object.keys(view.params).length ===
        Object.entries({ lifecycle: lifecycle.value, muted: muted.value, residual: residual.value })
          .filter(([, value]) => value !== "")
          .length;
    if (matches) return view.key;
  }
  return "";
});

function applyView(key: string): void {
  const view = VIEWS.find((item) => item.key === key);
  if (!view) return;
  lifecycle.value = view.params.lifecycle ?? "";
  muted.value = view.params.muted ?? "";
  residual.value = view.params.residual ?? "";
  page.value = 1;
  void load();
}
</script>

<template>
  <section data-page="alerts">
    <div class="cardhead">
      <h1>告警中心</h1>
      <ManualAlert @created="openDetail" />
    </div>
    <div
      class="tabs"
      data-section="alert-tabs"
    >
      <button
        v-for="view in VIEWS"
        :key="view.key"
        type="button"
        :data-action="`tab-${view.key}`"
        :class="{ active: activeView === view.key }"
        @click="applyView(view.key)"
      >
        {{ view.label }}
      </button>
    </div>
    <form @submit.prevent="onFilter">
      <label>
        关键字
        <input
          v-model="search"
          data-field="search"
          name="search"
          type="search"
          autocomplete="off"
          @input="scheduleSearch"
        >
      </label>
      <label>
        当前级别
        <select
          v-model="severity"
          data-field="severity"
          name="severity"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="P1">
            P1 紧急
          </option>
          <option value="P2">
            P2 严重
          </option>
          <option value="P3">
            P3 警告
          </option>
          <option value="P4">
            P4 提示
          </option>
        </select>
      </label>
      <label>
        创建级别
        <select
          v-model="createdSeverity"
          data-field="created-severity"
          name="created-severity"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="P1">
            P1 紧急
          </option>
          <option value="P2">
            P2 严重
          </option>
          <option value="P3">
            P3 警告
          </option>
          <option value="P4">
            P4 提示
          </option>
        </select>
      </label>
      <label>
        状态
        <select
          v-model="lifecycle"
          data-field="lifecycle"
          name="lifecycle"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="FIRING,PROCESSING">
            未恢复
          </option>
          <option value="FIRING">
            触发中
          </option>
          <option value="PROCESSING">
            处理中
          </option>
          <option value="RECOVERED">
            已恢复
          </option>
          <option value="CLOSED">
            已关闭
          </option>
        </select>
      </label>
      <label>
        静默
        <select
          v-model="muted"
          data-field="muted"
          name="muted"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="true">
            静默中
          </option>
          <option value="false">
            未静默
          </option>
        </select>
      </label>
      <label>
        源残留
        <select
          v-model="residual"
          data-field="residual"
          name="residual"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="true">
            关闭后源仍活跃
          </option>
          <option value="false">
            无残留
          </option>
        </select>
      </label>
      <label>
        源端状态
        <select
          v-model="sourceStillFiring"
          data-field="source-still-firing"
          name="source-still-firing"
          @change="onFilter"
        >
          <option value="">
            全部
          </option>
          <option value="true">
            源仍在触发
          </option>
          <option value="false">
            源已恢复
          </option>
        </select>
      </label>
      <label>
        来源
        <input
          v-model="source"
          data-field="source"
          name="source"
          @change="onFilter"
        >
      </label>
      <label>
        认领人 ID
        <input
          v-model="ownerId"
          data-field="owner-id"
          name="owner-id"
          @change="onFilter"
        >
      </label>
      <label>
        起始时间
        <input
          v-model="createdFrom"
          data-field="created-from"
          name="created-from"
          placeholder="如 2026-01-01T00:00:00Z…"
          @change="onFilter"
        >
      </label>
      <label>
        截止时间
        <input
          v-model="createdTo"
          data-field="created-to"
          name="created-to"
          placeholder="如 2026-01-01T00:00:00Z…"
          @change="onFilter"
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
      title="没有告警"
      description="当前范围没有可显示的告警事件"
    />
    <div class="tablewrap">
      <table v-if="items.length > 0">
        <thead>
          <tr>
            <th>标题</th>
            <th>级别</th>
            <th>状态</th>
            <th>源状态</th>
            <th>来源</th>
            <th>资源</th>
            <th>重复</th>
            <th>关闭原因</th>
            <th>映射</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in items"
            :key="item.id"
            :data-event="item.id"
          >
            <td>
              <RouterLink
                :to="{ name: 'alert-detail', params: { eventId: item.id } }"
                :data-action="`open-${item.id}`"
              >
                {{ item.title }}
              </RouterLink>
            </td>
            <td>
              <span
                data-badge="severity"
                :data-severity="item.severity"
              >{{ SEVERITY_LABEL[item.severity] }}</span>
            </td>
            <td>
              <span
                data-badge="status"
                :data-status="item.lifecycle_status"
              >{{ STATUS_LABEL[item.lifecycle_status] }}</span>
            </td>
            <td>
              <span
                v-if="item.source_residual"
                data-badge="source-residual"
              >关闭后源仍触发</span>
              <span
                v-else-if="item.source_still_firing"
                data-badge="source-still-firing"
              >源仍在触发</span>
              <span v-else-if="item.source_type === 'MANUAL'">不适用</span>
              <span v-else>源已恢复</span>
            </td>
            <td>{{ item.source_type === 'MANUAL' ? '人工登记' : item.source_key }}</td>
            <td>{{ item.resource_name ?? "未绑定" }}</td>
            <td class="tnum">
              {{ item.repeat_count }}
            </td>
            <td>
              {{ item.close_reason ? CLOSE_REASON_LABEL[item.close_reason] : "—" }}
            </td>
            <td>
              <span
                data-badge="mapping"
                :data-mapping="item.mapping_state"
              >{{ MAPPING_LABEL[item.mapping_state] }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <PaginationBar
      :page="page"
      :page-size="20"
      :total="total"
      name-prefix="alerts"
      @prev="changePage(-1)"
      @next="changePage(1)"
    >
      <span data-field="page-total">共 {{ total }} 条，第 {{ page }} 页</span>
    </PaginationBar>
    <section
      v-if="canSeeQuarantine"
      data-section="quarantine"
    >
      <h2>隔离收件</h2>
      <p
        v-if="quarantined.length === 0"
        data-field="quarantine-empty"
      >
        没有隔离告警
      </p>
      <ul v-else>
        <li
          v-for="row in quarantined"
          :key="row.id"
          data-badge="quarantine"
        >
          {{ row.alertname ?? "未命名告警" }} · {{ row.isolation_reason }} · {{ row.severity }}
        </li>
      </ul>
    </section>
    <RouterView />
  </section>
</template>
