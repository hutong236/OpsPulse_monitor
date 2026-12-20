<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import DetailDrawer from "../../components/DetailDrawer.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useConfirm } from "../../composables/useConfirm";
import { formatDateTime } from "../../lib/format";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";

type Detail = components["schemas"]["AlertEventDetail"];
type MemberPage = components["schemas"]["AlertMemberPage"];
type TimelinePage = components["schemas"]["AlertTimelinePage"];
type NotePage = components["schemas"]["AlertNotePage"];
type NoteCreated = components["schemas"]["AlertNoteCreated"];
type Annotation = components["schemas"]["AlertAnnotationModel"];
type CloseReason = NonNullable<Detail["close_reason"]>;

const STATUS_LABEL: Record<Detail["lifecycle_status"], string> = {
  FIRING: "触发中",
  PROCESSING: "处理中",
  RECOVERED: "已恢复",
  CLOSED: "已关闭",
};

const MAPPING_LABEL: Record<Detail["mapping_state"], string> = {
  BOUND: "已绑定",
  PENDING_BIND: "待绑定",
  QUARANTINE: "隔离",
};

const CLOSE_REASON_LABEL: Record<CloseReason, string> = {
  RESOLVED_CONFIRMED: "已确认恢复",
  FALSE_POSITIVE: "误报",
  DUPLICATE: "重复告警",
  KNOWN_ISSUE: "已知问题",
  OTHER: "其他",
};

const api = inject(apiClientKey, null);
const route = useRoute();
const router = useRouter();
const session = useSessionStore();
const refresh = useRefreshStore();
const confirm = useConfirm();

function closeDrawer(): void {
  if (router.currentRoute.value.name === "alert-detail") {
    void router.push({ name: "alerts" });
  }
}
const detail = ref<Detail | null>(null);
const annotations = ref<Annotation | null>(null);
const members = ref<MemberPage["items"]>([]);
const timeline = ref<TimelinePage["items"]>([]);
const notes = ref<NotePage["items"]>([]);
const failure = ref<ApiError | null>(null);
const actionError = ref<string | null>(null);
const actionConflict = ref(false);
const busy = ref(false);

const assigneeId = ref("");
const assignReason = ref("");
const handoverOwnerId = ref("");
const handoverReason = ref("");
const noteBody = ref("");
const closeReason = ref<CloseReason>("KNOWN_ISSUE");
const closeDescription = ref("");

function hasScopePerm(permission: string): boolean {
  if (!detail.value || session.snapshot.status !== "authenticated") return false;
  const scope = detail.value.scope_id;
  return session.snapshot.grants.some(
    (grant) => grant.permission === permission && grant.scope === scope,
  );
}

const canClaim = computed(
  () =>
    detail.value !== null &&
    detail.value.lifecycle_status === "FIRING" &&
    detail.value.owner_id === null &&
    hasScopePerm("alert.claim"),
);
const canAssign = computed(
  () =>
    detail.value !== null &&
    (detail.value.lifecycle_status === "FIRING" ||
      detail.value.lifecycle_status === "PROCESSING") &&
    hasScopePerm("alert.assign"),
);
const canHandover = computed(
  () =>
    detail.value !== null &&
    detail.value.lifecycle_status === "PROCESSING" &&
    detail.value.owner_id !== null &&
    hasScopePerm("alert.handover"),
);
const canNote = computed(() => detail.value !== null && hasScopePerm("alert.note"));
const canClose = computed(
  () =>
    detail.value !== null &&
    detail.value.lifecycle_status !== "CLOSED" &&
    hasScopePerm("alert.close"),
);

async function load(): Promise<void> {
  if (!api) return;
  const eventId = String(route.params.eventId ?? "");
  refresh.inflight = true;
  // 整页刷新时子表回到第一页
  memberPage.value = 1;
  timelinePage.value = 1;
  notePage.value = 1;
  try {
    const [eventBody, annotationBody, memberBody, timelineBody, noteBodyPage] = await Promise.all([
      api.request<Detail>(`/api/v1/alerts/${eventId}`),
      api.request<Annotation>(`/api/v1/alerts/${eventId}/annotations`),
      fetchMembers(eventId, 1),
      fetchTimeline(eventId, 1),
      fetchNotes(eventId, 1),
    ]);
    detail.value = eventBody;
    annotations.value = annotationBody;
    members.value = memberBody.items.map((item) => item);
    timeline.value = timelineBody.items.map((item) => item);
    notes.value = noteBodyPage.items.map((item) => item);
    memberTotal.value = memberBody.total ?? members.value.length;
    timelineTotal.value = timelineBody.total ?? timeline.value.length;
    noteTotal.value = noteBodyPage.total ?? notes.value.length;
    detailTimezone.value = memberBody.business_timezone ?? undefined;
    failure.value = null;
    refresh.recordSuccess(new Date().toISOString(), detailTimezone.value);
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "告警详情加载失败";
  } finally {
    refresh.inflight = false;
  }
}

const memberPage = ref(1);
const timelinePage = ref(1);
const notePage = ref(1);
const memberTotal = ref(0);
const timelineTotal = ref(0);
const noteTotal = ref(0);
const detailTimezone = ref<string | undefined>(undefined);

function fetchMembers(eventId: string, page: number): Promise<MemberPage> {
  return api!.request<MemberPage>(`/api/v1/alerts/${eventId}/members?page=${page}&page_size=20`);
}

function fetchTimeline(eventId: string, page: number): Promise<TimelinePage> {
  return api!.request<TimelinePage>(`/api/v1/alerts/${eventId}/timeline?page=${page}&page_size=20`);
}

function fetchNotes(eventId: string, page: number): Promise<NotePage> {
  return api!.request<NotePage>(`/api/v1/alerts/${eventId}/notes?page=${page}&page_size=20`);
}

async function changeMembersPage(delta: number): Promise<void> {
  if (!api || !detail.value) return;
  try {
    const body = await fetchMembers(detail.value.id, memberPage.value + delta);
    memberPage.value = Math.max(1, memberPage.value + delta);
    memberTotal.value = body.total ?? memberTotal.value;
    members.value = body.items.map((item) => item);
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

async function changeTimelinePage(delta: number): Promise<void> {
  if (!api || !detail.value) return;
  try {
    const body = await fetchTimeline(detail.value.id, timelinePage.value + delta);
    timelinePage.value = Math.max(1, timelinePage.value + delta);
    timelineTotal.value = body.total ?? timelineTotal.value;
    timeline.value = body.items.map((item) => item);
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

async function changeNotesPage(delta: number): Promise<void> {
  if (!api || !detail.value) return;
  try {
    const body = await fetchNotes(detail.value.id, notePage.value + delta);
    notePage.value = Math.max(1, notePage.value + delta);
    noteTotal.value = body.total ?? noteTotal.value;
    notes.value = body.items.map((item) => item);
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

function versionHeaders(): Record<string, string> {
  return { "If-Match": `"${detail.value?.version ?? 1}"` };
}

async function runMutation(fn: () => Promise<void>): Promise<void> {
  if (!api || !detail.value || busy.value) return;
  busy.value = true;
  actionError.value = null;
  actionConflict.value = false;
  try {
    await fn();
    await load();
  } catch (error) {
    if (error instanceof ApiError) {
      actionError.value = error.message;
      if (error.status === 409) {
        actionConflict.value = true;
        await load();
      }
    } else {
      actionError.value = "处置操作失败";
    }
  } finally {
    busy.value = false;
  }
}

async function onRecover() {
  if (!api || !detail.value) return;
  const values = await confirm.ask({
    title: "确认恢复",
    message: "将把该人工告警置为已恢复；自动告警必须由源端 resolved 驱动恢复。",
    confirmLabel: "确认恢复",
  });
  if (!values) return;
  const id = detail.value.id;
  await runMutation(async () => {
    detail.value = await api.request<Detail>(`/api/v1/alerts/${id}/recover`, {
      method: "POST", headers: versionHeaders(),
    });
  });
}

async function onClaim(): Promise<void> {
  if (!api || !detail.value) return;
  const eventId = detail.value.id;
  await runMutation(async () => {
    const body: components["schemas"]["AlertClaimRequest"] = {};
    const updated = await api.request<Detail>(`/api/v1/alerts/${eventId}/claim`, {
      method: "POST",
      headers: versionHeaders(),
      body,
    });
    detail.value = updated;
  });
}

async function onAssign(): Promise<void> {
  if (!api || !detail.value || !assigneeId.value.trim()) return;
  const eventId = detail.value.id;
  const body: components["schemas"]["AlertAssignRequest"] = {
    assignee_id: assigneeId.value.trim(),
    reason: assignReason.value.trim() || null,
  };
  await runMutation(async () => {
    const updated = await api.request<Detail>(`/api/v1/alerts/${eventId}/assign`, {
      method: "POST",
      headers: versionHeaders(),
      body,
    });
    detail.value = updated;
    assigneeId.value = "";
    assignReason.value = "";
  });
}

async function onHandover(): Promise<void> {
  if (!api || !detail.value || !handoverOwnerId.value.trim() || !handoverReason.value.trim()) {
    return;
  }
  const eventId = detail.value.id;
  const body: components["schemas"]["AlertHandoverRequest"] = {
    owner_id: handoverOwnerId.value.trim(),
    reason: handoverReason.value.trim(),
  };
  await runMutation(async () => {
    const updated = await api.request<Detail>(`/api/v1/alerts/${eventId}/handover`, {
      method: "POST",
      headers: versionHeaders(),
      body,
    });
    detail.value = updated;
    handoverOwnerId.value = "";
    handoverReason.value = "";
  });
}

async function onAddNote(): Promise<void> {
  if (!api || !detail.value || !noteBody.value.trim()) return;
  const eventId = detail.value.id;
  const body: components["schemas"]["AlertNoteCreateRequest"] = {
    body: noteBody.value.trim(),
  };
  await runMutation(async () => {
    await api.request<NoteCreated>(`/api/v1/alerts/${eventId}/notes`, {
      method: "POST",
      headers: versionHeaders(),
      body,
    });
    noteBody.value = "";
  });
}

async function onClose(): Promise<void> {
  if (!api || !detail.value) return;
  const values = await confirm.ask({
    title: "关闭告警",
    message: "关闭为不可逆操作：事件将进入终态并终止处置流程；不会清除或伪造源端恢复状态。",
    confirmLabel: "确认关闭",
  });
  if (!values) return;
  const eventId = detail.value.id;
  const body: components["schemas"]["AlertCloseRequest"] = {
    reason: closeReason.value,
    description: closeDescription.value.trim() || null,
  };
  await runMutation(async () => {
    const updated = await api.request<Detail>(`/api/v1/alerts/${eventId}/close`, {
      method: "POST",
      headers: versionHeaders(),
      body,
    });
    detail.value = updated;
    closeDescription.value = "";
  });
}

onMounted(() => {
  void load();
});

watch(
  () => route.params.eventId,
  () => {
    void load();
  },
);

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous) return;
    void load();
  },
);

function labelText(labels: Record<string, string>): string {
  return Object.entries(labels)
    .map(([key, value]) => `${key}=${value}`)
    .join(", ");
}
</script>

<template>
  <DetailDrawer
    open
    @close="closeDrawer"
  >
    <section data-page="alert-detail">
      <RouterLink
        class="btn"
        data-action="back-alerts"
        :to="{ name: 'alerts' }"
      >
        返回列表
      </RouterLink>
      <p
        v-if="failure"
        role="alert"
        data-field="page-error"
      >
        {{ failure.message }}
      </p>
      <template v-if="detail">
        <h1>{{ detail.title }}</h1>
        <p>
          <span
            data-badge="severity"
            :data-severity="detail.severity"
          >{{ detail.severity }}</span>
          <span
            data-badge="status"
            :data-status="detail.lifecycle_status"
          >{{ STATUS_LABEL[detail.lifecycle_status] }}</span>
          <span
            data-badge="mapping"
            :data-mapping="detail.mapping_state"
          >{{ MAPPING_LABEL[detail.mapping_state] }}</span>
          <span
            v-if="detail.source_residual"
            data-badge="source-residual"
          >关闭后源仍触发</span>
          <span
            v-else-if="detail.source_still_firing"
            data-badge="source-still-firing"
          >源仍在触发</span>
        </p>
        <p
          v-if="detail.source_still_firing"
          role="status"
          data-banner="source-residual"
        >
          当前源端告警仍处于活动触发状态；直接关闭事件不会清除或伪造源端恢复。
        </p>
        <p
          v-if="actionError"
          role="alert"
          data-field="action-error"
          :data-conflict="actionConflict ? 'true' : 'false'"
        >
          {{ actionError }}
        </p>
        <dl class="keyval">
          <dt>创建级别</dt>
          <dd data-field="created-severity">
            {{ detail.created_severity }}
          </dd>
          <dt>当前版本</dt>
          <dd data-field="version">
            {{ detail.version }}
          </dd>
          <dt>认领人</dt>
          <dd data-field="owner-id">
            {{ detail.owner_id ?? "未认领" }}
          </dd>
          <dt>指派人</dt>
          <dd data-field="assignee-id">
            {{ detail.assignee_id ?? "未指派" }}
          </dd>
          <dt>关闭原因</dt>
          <dd data-field="close-reason">
            {{ detail.close_reason ? CLOSE_REASON_LABEL[detail.close_reason] : "—" }}
          </dd>
          <dt>来源</dt><dd>{{ detail.source_type === "MANUAL" ? "人工登记" : "自动告警" }}</dd>
          <template v-if="detail.source_type === 'AUTO'">
            <dt>重复次数</dt>
            <dd data-field="repeat-count">
              {{ detail.repeat_count }}
            </dd>
            <dt>alertname</dt>
            <dd>{{ detail.alertname ?? "未命名告警" }}</dd>
            <dt>fingerprint</dt>
            <dd data-field="fingerprint">
              {{ detail.fingerprint ?? detail.identity_key }}
            </dd>
            <dt>标签</dt>
            <dd data-field="labels">
              {{ labelText(detail.labels) || "无" }}
            </dd>
          </template><dt>资源</dt>
          <dd>{{ detail.resource_name ?? "未绑定" }}</dd>
          <template v-if="detail.source_type === 'MANUAL'">
            <dt>人工登记描述</dt><dd>{{ detail.description || '无' }}</dd>
            <dt>关联节点</dt><dd>{{ detail.node_names?.join('、') || '无可见节点' }}</dd>
          </template>
          <dt>最近触发</dt>
          <dd>{{ detail.last_firing_at ? formatDateTime(detail.last_firing_at, detailTimezone) : "无" }}</dd>
        </dl>

        <section data-panel="disposal">
          <h2>处置操作</h2>
          <button
            v-if="detail.source_type === 'MANUAL' && ['FIRING','PROCESSING'].includes(detail.lifecycle_status) && hasScopePerm('alert.recover')"
            type="button"
            data-action="recover"
            :disabled="busy"
            @click="onRecover"
          >
            确认恢复
          </button>
          <button
            v-if="canClaim"
            type="button"
            data-action="claim"
            :disabled="busy"
            @click="onClaim"
          >
            认领告警
          </button>

          <form
            v-if="canAssign"
            data-form="assign"
            @submit.prevent="onAssign"
          >
            <label>
              指派人 ID
              <input
                v-model="assigneeId"
                data-field="assign-target"
                name="assign-target"
                required
              >
            </label>
            <label>
              指派说明
              <input
                v-model="assignReason"
                data-field="assign-reason"
                name="assign-reason"
              >
            </label>
            <button
              type="submit"
              data-action="assign"
              :disabled="busy"
            >
              指派
            </button>
          </form>

          <form
            v-if="canHandover"
            data-form="handover"
            @submit.prevent="onHandover"
          >
            <label>
              交接目标 ID
              <input
                v-model="handoverOwnerId"
                data-field="handover-target"
                name="handover-target"
                required
              >
            </label>
            <label>
              交接原因
              <input
                v-model="handoverReason"
                data-field="handover-reason"
                name="handover-reason"
                required
              >
            </label>
            <button
              type="submit"
              data-action="handover"
              :disabled="busy"
            >
              交接
            </button>
          </form>

          <form
            v-if="canNote"
            data-form="note"
            @submit.prevent="onAddNote"
          >
            <label>
              处置备注
              <textarea
                v-model="noteBody"
                data-field="note-body"
                name="note-body"
                required
              />
            </label>
            <button
              type="submit"
              data-action="add-note"
              :disabled="busy"
            >
              添加备注
            </button>
          </form>

          <form
            v-if="canClose"
            data-form="close"
            @submit.prevent="onClose"
          >
            <label>
              关闭原因
              <select
                v-model="closeReason"
                data-field="close-reason-select"
                name="close-reason-select"
              >
                <option value="RESOLVED_CONFIRMED">
                  已确认恢复
                </option>
                <option value="FALSE_POSITIVE">
                  误报
                </option>
                <option value="DUPLICATE">
                  重复告警
                </option>
                <option value="KNOWN_ISSUE">
                  已知问题
                </option>
                <option value="OTHER">
                  其他
                </option>
              </select>
            </label>
            <label>
              关闭说明
              <input
                v-model="closeDescription"
                data-field="close-description"
                name="close-description"
                :required="detail.source_still_firing || (detail.source_type === 'MANUAL' && detail.lifecycle_status !== 'RECOVERED')"
              >
            </label>
            <button
              type="submit"
              data-action="close"
              :disabled="busy"
            >
              关闭告警
            </button>
          </form>
        </section>

        <section data-section="suggestions">
          <h2>排查建议</h2>
          <p data-field="suggestion-disclaimer">
            {{ detail.suggestion_disclaimer }}
          </p>
          <ul>
            <li
              v-for="item in detail.suggestions"
              :key="item.code"
              data-field="suggestion-item"
            >
              <strong>{{ item.title }}</strong>
              <ol>
                <li
                  v-for="(step, idx) in item.steps"
                  :key="idx"
                >
                  {{ step }}
                </li>
              </ol>
            </li>
          </ul>
        </section>

        <h2>触发注解与规则快照</h2>
        <p data-field="annotations">
          {{ annotations ? labelText(annotations.annotations) || "无注解" : "无注解" }}
        </p>
        <p
          data-field="expr-status"
          :data-expr="detail.rule_snapshot.status"
        >
          <template v-if="detail.rule_snapshot.status === 'VERIFIED' && detail.expr">
            {{ detail.expr }}
            <span data-field="rule-version">{{ detail.rule_snapshot.version_id }}</span>
            <span data-field="rule-severity">{{ detail.rule_snapshot.severity }}</span>
            <span data-field="rule-for">{{ detail.rule_snapshot.for_seconds }} 秒</span>
          </template>
          <template v-else>
            历史表达式未验证，不可用
          </template>
        </p>

        <section data-section="notes">
          <h2>处置备注</h2>
          <ul v-if="notes.length > 0">
            <li
              v-for="note in notes"
              :key="note.id"
              data-field="note-item"
            >
              {{ note.author_display }}：{{ note.body }}（{{ formatDateTime(note.created_at, detailTimezone) }}）
            </li>
          </ul>
          <p v-else>
            暂无备注
          </p>
          <PaginationBar
            :page="notePage"
            :page-size="20"
            :total="noteTotal"
            name-prefix="note"
            @prev="changeNotesPage(-1)"
            @next="changeNotesPage(1)"
          />
        </section>

        <h2>成员</h2>
        <ul v-if="members.length > 0">
          <li
            v-for="member in members"
            :key="member.id"
            data-field="member"
          >
            {{ member.source_state }} · {{ member.severity }} · {{ formatDateTime(member.starts_at_exact, detailTimezone) }}
          </li>
        </ul>
        <p
          v-else
          class="muted"
        >
          暂无源成员
        </p>
        <PaginationBar
          :page="memberPage"
          :page-size="20"
          :total="memberTotal"
          name-prefix="member"
          @prev="changeMembersPage(-1)"
          @next="changeMembersPage(1)"
        />
        <h2>时间线</h2>
        <ol
          v-if="timeline.length > 0"
          class="timeline"
        >
          <li
            v-for="item in timeline"
            :key="item.id"
            data-field="timeline"
          >
            {{ item.seq }}. {{ item.action }} · {{ formatDateTime(item.occurred_at, detailTimezone) }}
          </li>
        </ol>
        <p
          v-else
          class="muted"
        >
          暂无时间线记录
        </p>
        <PaginationBar
          :page="timelinePage"
          :page-size="20"
          :total="timelineTotal"
          name-prefix="timeline"
          @prev="changeTimelinePage(-1)"
          @next="changeTimelinePage(1)"
        />
      </template>
    </section>
  </DetailDrawer>
  <ConfirmDialog />
</template>
