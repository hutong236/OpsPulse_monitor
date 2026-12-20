<script setup lang="ts">
import { computed, inject } from "vue";
import { RouterLink, useRouter } from "vue-router";

import { apiClientKey } from "../api/keys";
import InboxBadge from "../domains/notifications/InboxBadge.vue";
import GlobalRefresh from "../components/GlobalRefresh.vue";
import ToastHost from "../components/ToastHost.vue";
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
const inboxAllowed = computed(() => {
  const user = session.snapshot;
  return user.status === "authenticated" && user.grants.some(g =>
    g.permission === "inbox.read" && user.grants.some(a =>
      a.permission === "alert.read" && a.scope === g.scope));
});
const links = computed(() => visibleModuleRoutes(session.snapshot));
const opsLinks = computed(() => links.value.filter((item) => !item.path.startsWith("/settings")));
const adminLinks = computed(() => links.value.filter((item) => item.path.startsWith("/settings")));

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
    <a
      class="skip-link"
      href="#main"
    >跳到主内容</a>
    <aside class="sidebar">
      <div class="brand">
        <div
          class="logo"
          aria-hidden="true"
        >
          OP
        </div>
        <div>
          <b>OpsPulse Monitor</b>
          <small>统一监控告警平台</small>
        </div>
      </div>
      <nav
        class="sidebody"
        aria-label="主导航"
      >
        <template v-if="opsLinks.length > 0">
          <p class="navlabel">
            运维工作空间
          </p>
          <template
            v-for="item in opsLinks"
            :key="item.name"
          >
            <InboxBadge v-if="item.name === 'inbox' && inboxAllowed" />
            <RouterLink
              v-else
              class="navitem"
              :to="item.path"
            >{{ item.title }}</RouterLink>
          </template>
        </template>
        <template v-if="adminLinks.length > 0">
          <p class="navlabel">
            管理与审计
          </p>
          <RouterLink
            v-for="item in adminLinks"
            :key="item.name"
            class="navitem"
            :to="item.path"
          >{{ item.title }}</RouterLink>
        </template>
      </nav>
      <p class="sidefoot">
        菜单按会话权限显示。服务端仍会单独校验。
      </p>
    </aside>
    <div class="main">
      <header class="topbar">
        <p class="topbar-title">
          统一监控告警平台
        </p>
        <p class="session">
          {{ sessionLabel }}
        </p>
        <div class="topbar-actions">
          <RouterLink
            v-if="canRegister"
            class="btn primary"
            to="/alerts?manual=1"
          >新增告警</RouterLink>
          <GlobalRefresh />
          <button
            v-if="session.snapshot.status === 'authenticated'"
            type="button"
            class="btn"
            data-action="logout"
            @click="logout"
          >
            退出
          </button>
        </div>
      </header>
      <main
        id="main"
        class="content"
      >
        <slot />
      </main>
    </div>
    <ToastHost />
  </div>
</template>
