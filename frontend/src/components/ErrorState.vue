<script setup lang="ts">
defineProps<{
  title: string;
  message: string;
  requestId: string | null;
}>();

const emit = defineEmits<{ retry: [] }>();
</script>

<template>
  <section
    class="state state-error"
    role="alert"
  >
    <h2>{{ title }}</h2>
    <p>{{ message }}</p>
    <p v-if="requestId">
      请求编号：{{ requestId }}
    </p>
    <button
      type="button"
      @click="emit('retry')"
    >
      重试
    </button>
  </section>
</template>
