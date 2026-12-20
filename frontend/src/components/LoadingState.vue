<script setup lang="ts">
defineProps<{ label?: string }>();
</script>

<template>
  <p
    class="loading-state"
    role="status"
  >
    {{ label ?? "正在加载…" }}
  </p>
</template>

<style scoped>
.loading-state {
  color: var(--muted);
  font-size: 13px;
}
</style>
