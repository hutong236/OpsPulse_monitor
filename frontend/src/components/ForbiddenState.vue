<script setup lang="ts">
withDefaults(defineProps<{ asPage?: boolean }>(), { asPage: false });
</script>

<template>
  <section
    class="state"
    data-state="forbidden"
  >
    <h1 v-if="asPage">
      没有权限执行该操作
    </h1>
    <h2 v-else>
      没有权限执行该操作
    </h2>
  </section>
</template>
