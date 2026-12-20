<script setup lang="ts">
import { RouterLink } from "vue-router";
</script>

<template>
  <section class="state">
    <h1>页面不存在</h1>
    <p>这个地址没有对应的功能。</p>
    <p>
      <RouterLink to="/dashboard">返回工作台</RouterLink>
    </p>
  </section>
</template>
