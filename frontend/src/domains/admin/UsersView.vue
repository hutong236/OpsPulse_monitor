<script setup lang="ts">
import { inject, onMounted, ref } from "vue";

import { ApiError, readCurrentVersion } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";

type UserPage = components["schemas"]["UserPage"];
type User = components["schemas"]["UserModel"];

const api = inject(apiClientKey, null);
const users = ref<User[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const username = ref("");
const displayName = ref("");
const password = ref("");

async function load(): Promise<void> {
  if (!api) return;
  try {
    const page = await api.request<UserPage>("/api/v1/admin/users");
    users.value = [...page.items];
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function createUser(): Promise<void> {
  if (!api) return;
  try {
    await api.request("/api/v1/admin/users", {
      method: "POST",
      body: {
        username: username.value,
        display_name: displayName.value,
        password: password.value,
        role_ids: [],
      },
    });
    username.value = "";
    displayName.value = "";
    password.value = "";
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function disable(user: User): Promise<void> {
  if (!api) return;
  try {
    await api.request(`/api/v1/admin/users/${user.id}/disable`, {
      method: "POST",
      headers: { "If-Match": String(user.version) },
      body: { reason: "管理员禁用" },
    });
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section>
    <h1>用户</h1>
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
      @submit.prevent="createUser"
    >
      <label>
        用户名
        <input
          v-model="username"
          name="username"
          required
        >
      </label>
      <label>
        显示名
        <input
          v-model="displayName"
          name="display_name"
          required
        >
      </label>
      <label>
        初始口令
        <input
          v-model="password"
          name="password"
          type="password"
          autocomplete="new-password"
          required
        >
      </label>
      <button type="submit">
        创建用户
      </button>
    </form>
    <EmptyState
      v-if="loaded && users.length === 0 && failure?.kind !== 'forbidden'"
      title="没有用户"
      description="当前还没有可显示的账号"
    />
    <ul v-if="failure?.kind !== 'forbidden'">
      <li
        v-for="user in users"
        :key="user.id"
      >
        <span>{{ user.display_name }}</span>
        <span>{{ user.username }}</span>
        <span>{{ user.enabled ? "启用" : "已禁用" }}</span>
        <button
          v-if="user.enabled"
          type="button"
          @click="disable(user)"
        >
          禁用
        </button>
      </li>
    </ul>
  </section>
</template>
