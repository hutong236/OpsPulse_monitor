<script setup lang="ts">
import { inject, onMounted, ref, watch } from "vue";

import { ApiError, readCurrentVersion } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import ConflictState from "../../components/ConflictState.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import { useConfirm } from "../../composables/useConfirm";

type RolePage = components["schemas"]["RolePage"];
type ScopePage = components["schemas"]["ScopePage"];
type Role = components["schemas"]["RoleModel"];
type Scope = components["schemas"]["ScopeModel"];

const api = inject(apiClientKey, null);
const confirm = useConfirm();
const roles = ref<Role[]>([]);
const scopes = ref<Scope[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const code = ref("");
const name = ref("");
const selectedRole = ref("");
const selectedScopes = ref<string[]>([]);

function syncSelectedScopes(): void {
  const role = roles.value.find((item) => item.id === selectedRole.value);
  selectedScopes.value = role ? [...role.scope_ids] : [];
}

async function load(): Promise<void> {
  if (!api) return;
  try {
    const [rolePage, scopePage] = await Promise.all([
      api.request<RolePage>("/api/v1/admin/roles"),
      // 绑定表单需要全部范围，默认 page_size=20 会静默截断，取单页上限
      api.request<ScopePage>("/api/v1/admin/scopes?page_size=100"),
    ]);
    roles.value = [...rolePage.items];
    scopes.value = [...scopePage.items];
    syncSelectedScopes();
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function createScope(): Promise<void> {
  if (!api) return;
  try {
    await api.request("/api/v1/admin/scopes", {
      method: "POST",
      body: { code: code.value, name: name.value },
    });
    code.value = "";
    name.value = "";
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function saveScopes(): Promise<void> {
  if (!api || selectedRole.value === "") return;
  const role = roles.value.find((item) => item.id === selectedRole.value);
  if (!role) return;
  try {
    await api.request(`/api/v1/admin/roles/${role.id}/scopes`, {
      method: "PUT",
      headers: { "If-Match": String(role.version) },
      body: { scope_ids: selectedScopes.value },
    });
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function renameScope(scope: Scope): Promise<void> {
  if (!api) return;
  const values = await confirm.ask({
    title: "重命名业务范围",
    message: `将把「${scope.name}」（${scope.code}）改名，绑定该范围的角色不受影响。`,
    confirmLabel: "保存",
    fields: [
      { key: "name", label: "范围名称", required: true, initial: scope.name },
    ],
  });
  if (!values) return;
  const nextName = (values.name ?? "").trim();
  if (!nextName || nextName === scope.name) return;
  try {
    await api.request(`/api/v1/admin/scopes/${scope.id}`, {
      method: "PATCH",
      headers: { "If-Match": String(scope.version) },
      body: { name: nextName },
    });
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function toggleScope(scope: Scope): Promise<void> {
  if (!api) return;
  const next = !scope.enabled;
  const values = await confirm.ask({
    title: next ? "启用业务范围" : "停用业务范围",
    message: next
      ? `将启用「${scope.name}」（${scope.code}），启用后可重新绑定到角色。`
      : `将停用「${scope.name}」（${scope.code}）。停用后不再出现在新授权里；仍被角色引用时操作会被拒绝。`,
    confirmLabel: next ? "启用" : "停用",
    danger: !next,
  });
  if (!values) return;
  try {
    await api.request(`/api/v1/admin/scopes/${scope.id}`, {
      method: "PATCH",
      headers: { "If-Match": String(scope.version) },
      body: { enabled: next },
    });
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

watch(selectedRole, () => {
  syncSelectedScopes();
});

onMounted(() => {
  void load();
});
</script>

<template>
  <section>
    <h1>角色与业务范围</h1>
    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <ConflictState
      v-else-if="failure?.kind === 'conflict'"
      :message="failure.message"
      :code="failure.code"
      :request-id="failure.requestId"
      :current-version="readCurrentVersion(failure.details)"
    />
    <form
      v-if="failure?.kind !== 'forbidden'"
      @submit.prevent="createScope"
    >
      <label>
        范围代码
        <input
          v-model="code"
          name="code"
          required
        >
      </label>
      <label>
        范围名称
        <input
          v-model="name"
          name="name"
          required
        >
      </label>
      <button type="submit">
        创建范围
      </button>
    </form>
    <EmptyState
      v-if="loaded && scopes.length === 0 && failure?.kind !== 'forbidden'"
      title="没有业务范围"
      description="隔离域不会出现在这个列表里"
    />
    <ul
      v-if="failure?.kind !== 'forbidden' && scopes.length > 0"
      data-list="scopes"
    >
      <li
        v-for="scope in scopes"
        :key="scope.id"
        :data-scope-id="scope.id"
      >
        <span data-field="scope-name">{{ scope.name }}（{{ scope.code }}）</span>
        <span data-field="scope-status">{{ scope.enabled ? "启用" : "已停用" }}</span>
        <button
          type="button"
          data-action="scope-rename"
          @click="renameScope(scope)"
        >
          改名
        </button>
        <button
          type="button"
          data-action="scope-toggle"
          @click="toggleScope(scope)"
        >
          {{ scope.enabled ? "停用" : "启用" }}
        </button>
      </li>
    </ul>
    <form
      v-if="failure?.kind !== 'forbidden'"
      @submit.prevent="saveScopes"
    >
      <label>
        角色
        <select
          v-model="selectedRole"
          name="role"
        >
          <option value="">
            选择角色
          </option>
          <option
            v-for="role in roles"
            :key="role.id"
            :value="role.id"
          >
            {{ role.name }}
          </option>
        </select>
      </label>
      <fieldset>
        <legend>授权范围</legend>
        <label
          v-for="scope in scopes"
          :key="scope.id"
        >
          <input
            v-model="selectedScopes"
            type="checkbox"
            :value="scope.id"
            :disabled="!scope.enabled"
          >
          {{ scope.name }}
        </label>
      </fieldset>
      <button
        type="submit"
        :disabled="selectedRole === ''"
      >
        保存范围
      </button>
    </form>
    <ConfirmDialog />
  </section>
</template>
