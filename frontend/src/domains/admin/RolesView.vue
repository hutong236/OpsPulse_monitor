<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";

import { ApiError, readCurrentVersion } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import { annotateScopes } from "../../lib/scopes";

type RolePage = components["schemas"]["RolePage"];
type ScopePage = components["schemas"]["ScopePage"];
type Role = components["schemas"]["RoleModel"];
type Scope = components["schemas"]["ScopeModel"];

const api = inject(apiClientKey, null);
const roles = ref<Role[]>([]);
const scopes = ref<Scope[]>([]);
// 授权复选框按目录标注：同名范围显示"名称（唯一代码）"以区分
const scopeChoices = computed(() => annotateScopes(scopes.value));
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const code = ref("");
const name = ref("");
const selectedRole = ref("");
const selectedScopes = ref<string[]>([]);
const busy = ref(false);

function syncSelectedScopes(): void {
  const role = roles.value.find((item) => item.id === selectedRole.value);
  selectedScopes.value = role ? [...role.scope_ids] : [];
}

async function load(): Promise<void> {
  if (!api) return;
  try {
    const [rolePage, scopePage] = await Promise.all([
      api.request<RolePage>("/api/v1/admin/roles"),
      api.request<ScopePage>("/api/v1/admin/scopes"),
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
  if (!api || busy.value) return;
  busy.value = true;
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
  } finally {
    busy.value = false;
  }
}

async function saveScopes(): Promise<void> {
  if (!api || busy.value || selectedRole.value === "") return;
  const role = roles.value.find((item) => item.id === selectedRole.value);
  if (!role) return;
  busy.value = true;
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
  } finally {
    busy.value = false;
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
    <p
      v-else-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }} 请核对输入后重试；持续失败请检查服务状态。
    </p>
    <form
      v-if="failure?.kind !== 'forbidden'"
      autocomplete="off"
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
      <button
        type="submit"
        :disabled="busy"
      >
        创建范围
      </button>
    </form>
    <EmptyState
      v-if="loaded && scopes.length === 0 && failure?.kind !== 'forbidden'"
      title="没有业务范围"
      description="隔离域不会出现在这个列表里"
    />
    <ul>
      <li
        v-for="scope in scopes"
        :key="scope.id"
      >
        {{ scope.name }}（{{ scope.code }}）
      </li>
    </ul>
    <form
      v-if="failure?.kind !== 'forbidden'"
      autocomplete="off"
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
          v-for="choice in scopeChoices"
          :key="choice.id"
        >
          <input
            v-model="selectedScopes"
            type="checkbox"
            :value="choice.id"
          >
          {{ choice.label }}
        </label>
      </fieldset>
      <button
        type="submit"
        :disabled="busy"
      >
        保存范围
      </button>
    </form>
  </section>
</template>
