<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";

import { useSessionStore } from "../stores/session";
import { moduleRoutes } from "./routes";

const session = useSessionStore();
const sessionLabel = computed(() =>
  session.snapshot.status === "authenticated" ? session.snapshot.subject : "未认证",
);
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
    </header>
    <div class="body">
      <nav aria-label="主导航">
        <p>这些入口尚未交付业务功能。没有会话时会进入未认证状态。</p>
        <RouterLink to="/">概览</RouterLink>
        <RouterLink
          v-for="item in moduleRoutes"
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
