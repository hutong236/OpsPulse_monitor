<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

const route = useRoute();
const title = computed(() => (typeof route.meta.title === "string" ? route.meta.title : "未命名模块"));
</script>

<template>
  <section>
    <h1>{{ title }}</h1>
    <p>该模块尚未交付，没有业务数据或操作。</p>
    <p>
      发布记录可在规则管理页的发布面板查看：
      <RouterLink to="/settings/rules">前往规则管理</RouterLink>
    </p>
  </section>
</template>
