<script setup lang="ts">
defineProps<{ badge: string; tone?: string | null }>();
</script>

<template>
  <span
    class="pill"
    :data-badge="badge"
    :data-status="tone ?? undefined"
  ><slot /></span>
</template>
