<script setup lang="ts">
defineProps<{
  message: string;
  code: string | null;
  requestId: string | null;
  currentVersion: number | null;
}>();
</script>

<template>
  <section
    class="state"
    role="alert"
    data-state="conflict"
  >
    <h2>资源版本冲突</h2>
    <p>{{ message }}</p>
    <p v-if="code">
      错误码：{{ code }}
    </p>
    <p v-if="requestId">
      request_id：{{ requestId }}
    </p>
    <p v-if="currentVersion !== null">
      服务端当前版本：{{ currentVersion }}
    </p>
    <p>不会自动用服务端内容覆盖当前内容。</p>
  </section>
</template>
