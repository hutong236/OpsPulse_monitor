<script setup lang="ts">
import { computed, inject } from "vue";
import { RouterLink, useRouter } from "vue-router";

import { apiClientKey } from "../api/keys";
import InboxBadge from "../domains/notifications/InboxBadge.vue";
import GlobalRefresh from "../components/GlobalRefresh.vue";
import { useSessionStore } from "../stores/session";
import { visibleModuleRoutes } from "./navigation";

const session = useSessionStore();
const router = useRouter();
const api = inject(apiClientKey, null);
const sessionLabel = computed(() =>
  session.snapshot.status === "authenticated" ? session.snapshot.subject : "未认证",
);
const canRegister = computed(() => {
  const user = session.snapshot;
  return user.status === "authenticated" && user.grants.some(g =>
    g.permission === "alert.manual" && user.grants.some(r =>
      r.scope === g.scope && r.permission === "alert.read"));
});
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
      <RouterLink
        v-if="canRegister"
        to="/alerts?manual=1"
      >新增告警</RouterLink>
      <InboxBadge />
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
