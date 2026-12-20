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

type Group = components["schemas"]["ResourceGroup"];

const api = inject(apiClientKey, null);
const route = useRoute();
const session = useSessionStore();
const confirm = useConfirm();

// 分组查询与写入分别校验 resource.read/manage；候选取两类授权的并集
const groupScopeChoices = computed(() => {
  const snapshot = session.snapshot;
  if (snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(snapshot.grants, snapshot.businessScopes, [
    "resource.manage",
    "resource.read",
  ]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () => session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

function defaultGroupScope(): string {
  const requested = route.query.scope_id;
  const candidates = groupScopeChoices.value.map((choice) => choice.id);
  // 合法深链按 UUID 回显；非法/越权参数不注入选项，回落到首个授权范围
  if (typeof requested === "string" && candidates.includes(requested)) return requested;
  return candidates[0] ?? "";
}

const scopeId = ref(defaultGroupScope());
useQueryWriteback({ scope_id: scopeId });
const groups = ref<Group[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const notice = ref("");

const form = ref({ name: "", resource_ids: "" });
const editing = ref<Group | null>(null);

const memberText = computed(() => {
  const ids = form.value.resource_ids
    .split(/[,\s]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
  return ids;
});

function resetForm(): void {
  form.value = { name: "", resource_ids: "" };
  editing.value = null;
}

async function load(): Promise<void> {
  if (!api || !scopeId.value.trim()) return;
  try {
    const params = new URLSearchParams({ scope_id: scopeId.value.trim() });
    const body = await api.request<{ items: Group[]; total: number }>(
      `/api/v1/resource-groups?${params.toString()}`,
    );
    groups.value = [...body.items];
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

function startEdit(group: Group): void {
  editing.value = group;
  form.value = { name: group.name, resource_ids: group.resource_ids.join(",") };
}

async function submit(): Promise<void> {
  if (!api) return;
  notice.value = "";
  const memberIds = memberText.value;
  try {
    if (editing.value) {
      await api.request(`/api/v1/resource-groups/${editing.value.id}`, {
        method: "PATCH",
        body: { name: form.value.name.trim(), resource_ids: memberIds },
      });
      notice.value = "分组已更新。";
    } else {
      await api.request("/api/v1/resource-groups", {
        method: "POST",
        body: {
          scope_id: scopeId.value.trim(),
          name: form.value.name.trim(),
          resource_ids: memberIds,
        },
      });
      notice.value = "分组已创建。";
    }
    resetForm();
    await load();
  } catch (error) {
    notice.value = error instanceof ApiError ? `操作失败：${error.message}` : "操作失败";
  }
}

async function remove(group: Group): Promise<void> {
  if (!api) return;
  const values = await confirm.ask({
    title: "删除资源分组",
    message: `将删除分组「${group.name}」。删除后不可恢复。`,
    confirmLabel: "删除",
    danger: true,
  });
  if (!values) return;
  notice.value = "";
  try {
    await api.request(`/api/v1/resource-groups/${group.id}`, { method: "DELETE" });
    notice.value = "分组已删除。";
    if (editing.value?.id === group.id) resetForm();
    await load();
  } catch (error) {
    notice.value = error instanceof ApiError ? `删除失败：${error.message}` : "删除失败";
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section data-page="resource-groups">
    <h1>资源分组</h1>
    <p>按业务系统与环境组织资源；分组可用于列表过滤与报表下钻。</p>
    <form
      data-form="group-scope"
      @submit.prevent="load()"
    >
      <label>
        业务范围
        <select
          v-model="scopeId"
          data-field="group-scope-id"
          name="group-scope-id"
          @change="load()"
        >
          <option
            v-for="choice in groupScopeChoices"
            :key="choice.id"
            :value="choice.id"
          >
            {{ choice.label }}
          </option>
        </select>
      </label>
      <button
        type="submit"
        data-action="load-groups"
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
      data-form="group-editor"
      @submit.prevent="submit()"
    >
      <h2>{{ editing ? "编辑分组" : "新建分组" }}</h2>
      <label>
        分组名称
        <input
          v-model="form.name"
          data-field="group-name"
          name="group-name"
          maxlength="128"
        >
      </label>
      <label>
        成员资源 ID
        <textarea
          v-model="form.resource_ids"
          data-field="group-members"
          name="group-members"
          placeholder="逗号或空格分隔的资源 uuid…"
        />
      </label>
      <button
        type="submit"
        data-action="save-group"
      >
        {{ editing ? "保存修改" : "创建分组" }}
      </button>
      <button
        v-if="editing"
        type="button"
        data-action="cancel-edit"
        @click="resetForm()"
      >
        取消编辑
      </button>
    </form>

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
      v-else-if="loaded && groups.length === 0"
      title="没有资源分组"
      description="当前业务域还没有分组"
    />
    <table
      v-if="groups.length > 0"
      data-table="groups"
    >
      <thead>
        <tr>
          <th>名称</th>
          <th>成员数</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="group in groups"
          :key="group.id"
          :data-group="group.id"
        >
          <td>{{ group.name }}</td>
          <td class="tnum">
            {{ group.member_count }}
          </td>
          <td>{{ formatDateTime(group.created_at) }}</td>
          <td>
            <button
              type="button"
              :data-action="`edit-${group.id}`"
              @click="startEdit(group)"
            >
              编辑
            </button>
            <button
              type="button"
              :data-action="`delete-${group.id}`"
              :disabled="group.member_count > 0"
              @click="remove(group)"
            >
              删除
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </section>
  <ConfirmDialog />
</template>
