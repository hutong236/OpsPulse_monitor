<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

const route = useRoute();
const title = computed(() => (typeof route.meta.title === "string" ? route.meta.title : "未命名模块"));
</script>

<template>
  <section>
    <h1>{{ title }}</h1>
    <p>本模块未在 Issue #9 交付，没有业务数据或操作。</p>
  </section>
</template>
