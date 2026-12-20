<script setup lang="ts">
import { inject, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { createApiClient } from "../api/client";
import { ApiError } from "../api/errors";
import type { components } from "../api/generated/openapi";
import { apiClientKey } from "../api/keys";
import { safeInternalPath } from "../app/guards";
import { landingPath } from "../app/navigation";
import { principalToSession, useSessionStore } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSessionStore();
const api = inject(apiClientKey, null) ?? createApiClient();
const username = ref("");
const password = ref("");
const csrfToken = ref<string | null>(null);
const message = ref("");
const submitting = ref(false);

onMounted(async () => {
  try {
    const body = await api.request<components["schemas"]["CsrfModel"]>("/api/v1/auth/csrf");
    csrfToken.value = body.csrf_token;
  } catch (error) {
    message.value = error instanceof ApiError
      ? error.message
      : "无法初始化登录：请确认服务已启动并刷新页面重试。";
  }
});

async function submit(): Promise<void> {
  if (submitting.value) return;
  submitting.value = true;
  message.value = "";
  try {
    const principal = await api.request<components["schemas"]["PrincipalModel"]>("/api/v1/auth/login", {
      method: "POST",
      csrfToken: csrfToken.value,
      body: {
        username: username.value,
        password: password.value,
        csrf_token: csrfToken.value,
      },
    });
    session.apply(principalToSession(principal));
    const requested = safeInternalPath(route.query.return_to);
    await router.push(landingPath(session.snapshot, requested));
  } catch (error) {
    message.value = error instanceof ApiError
      ? error.message
      : "登录失败：请检查用户名与口令后重试。";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <section class="card login-panel">
    <h1>登录</h1>
    <form @submit.prevent="submit">
      <label>
        用户名
        <input
          v-model="username"
          name="username"
          autocomplete="username"
          spellcheck="false"
          required
        >
      </label>
      <label>
        口令
        <input
          v-model="password"
          name="password"
          type="password"
          autocomplete="current-password"
          required
        >
      </label>
      <button
        type="submit"
        class="btn primary"
        :disabled="submitting"
      >
        {{ submitting ? "登录中…" : "登录" }}
      </button>
    </form>
    <p
      v-if="message"
      role="alert"
    >
      {{ message }}
    </p>
  </section>
</template>
