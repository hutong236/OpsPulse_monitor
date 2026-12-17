<script setup lang="ts">
import { computed, inject } from "vue";
import { RouterLink, useRouter } from "vue-router";

import { apiClientKey } from "../api/keys";
import GlobalRefresh from "../components/GlobalRefresh.vue";
import { useSessionStore } from "../stores/session";
import { visibleModuleRoutes } from "./navigation";

const session = useSessionStore();
const router = useRouter();
const api = inject(apiClientKey, null);
const sessionLabel = computed(() =>
  session.snapshot.status === "authenticated" ? session.snapshot.subject : "未认证",
);
const links = computed(() => visibleModuleRoutes(session.snapshot));

async function logout(): Promise<void> {
  try {
    await api?.request("/api/v1/auth/logout", {
      method: "POST",
      csrfToken: session.csrfToken(),
    });
  } catch {
    // 会话已经失效时仍然回到登录页。
  }
  session.clear();
  await router.push({ name: "login" });
}
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <p class="brand">
        OpsPulse Monitor
      </p>
      <p>工程骨架</p>
      <p class="session">
        {{ sessionLabel }}
      </p>
      <GlobalRefresh />
      <button
        v-if="session.snapshot.status === 'authenticated'"
        type="button"
        data-action="logout"
        @click="logout"
      >
        退出
      </button>
    </header>
    <div class="body">
      <nav aria-label="主导航">
        <p>菜单按当前会话的权限显示。服务端仍会单独校验。</p>
        <RouterLink to="/">概览</RouterLink>
        <RouterLink
          v-for="item in links"
          :key="item.name"
          :to="item.path"
        >{{ item.title }}</RouterLink>
      </nav>
      <main>
        <slot />
      </main>
    </div>
  </div>
</template>
