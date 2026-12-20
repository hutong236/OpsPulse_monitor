<script setup lang="ts">
import { inject, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { ApiError, readCurrentVersion } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useSessionStore } from "../../stores/session";

type UserPage = components["schemas"]["UserPage"];
type User = components["schemas"]["UserModel"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const confirm = useConfirm();
const users = ref<User[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const username = ref("");
const displayName = ref("");
const password = ref("");
const busy = ref(false);
const route = useRoute();
const requestedPage = Number(route?.query.page);
if (Number.isInteger(requestedPage) && requestedPage > 1) page.value = requestedPage;
useQueryWriteback({ page });

async function load(): Promise<void> {
  if (!api) return;
  try {
    const body = await api.request<UserPage>(
      `/api/v1/admin/users?page=${page.value}&page_size=${pageSize}`,
    );
    users.value = [...body.items];
    total.value = body.total;
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

function changePage(next: number): void {
  page.value = Math.max(1, next);
  void load();
}

async function createUser(): Promise<void> {
  if (!api || busy.value) return;
  busy.value = true;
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
  } finally {
    busy.value = false;
  }
}

async function disable(user: User): Promise<void> {
  if (!api) return;
  const self = session.snapshot.status === "authenticated" && session.snapshot.userId === user.id;
  const values = await confirm.ask({
    title: "禁用用户",
    message: `将禁用「${user.display_name}」。禁用会立即吊销该用户的全部会话。${
      self ? "注意：这是当前登录账号自身。" : ""
    }`,
    confirmLabel: "禁用",
    danger: true,
    fields: [{ key: "reason", label: "禁用原因", required: true, initial: "管理员禁用" }],
  });
  if (!values) return;
  busy.value = true;
  try {
    await api.request(`/api/v1/admin/users/${user.id}/disable`, {
      method: "POST",
      headers: { "If-Match": String(user.version) },
      body: { reason: (values.reason ?? "").trim() },
    });
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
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
      @submit.prevent="createUser"
    >
      <label>
        用户名
        <input
          v-model="username"
          name="username"
          autocomplete="off"
          spellcheck="false"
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
      <button
        type="submit"
        :disabled="busy"
      >
        创建用户
      </button>
    </form>
    <EmptyState
      v-if="loaded && users.length === 0 && failure?.kind !== 'forbidden'"
      title="没有用户"
      description="当前还没有可显示的账号"
    />
    <ul
      v-if="failure?.kind !== 'forbidden'"
      class="user-list"
    >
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
          :disabled="busy"
          @click="disable(user)"
        >
          禁用
        </button>
      </li>
    </ul>
    <PaginationBar
      :page="page"
      :page-size="pageSize"
      :total="total"
      name-prefix="users"
      @prev="changePage(page - 1)"
      @next="changePage(page + 1)"
    />
  </section>
  <ConfirmDialog />
</template>
