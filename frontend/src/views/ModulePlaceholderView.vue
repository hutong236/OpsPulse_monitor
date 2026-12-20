<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

const route = useRoute();
const title = computed(() => (typeof route.meta.title === "string" ? route.meta.title : "未命名模块"));
</script>

<template>
  <section class="card">
    <h1>{{ title }}</h1>
    <p>
      在规则管理的发布面板中查看记录。
      <RouterLink to="/settings/rules">前往规则管理</RouterLink>
    </p>
  </section>
</template>
