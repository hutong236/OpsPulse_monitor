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
      请求编号：{{ requestId }}
    </p>
    <p v-if="currentVersion !== null">
      最新版本：{{ currentVersion }}
    </p>
    <p>当前编辑内容已保留，请核对最新版本后再提交。</p>
  </section>
</template>
