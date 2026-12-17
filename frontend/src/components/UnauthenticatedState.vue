<script setup lang="ts">
defineProps<{
  returnTo: string | null;
}>();
</script>

<template>
  <section
    class="state"
    role="alert"
  >
    <h2>需要身份认证</h2>
    <p>当前没有会话。页面不收集密码，也没有角色开关。</p>
    <p v-if="returnTo">
      原先请求的站内路径：{{ returnTo }}
    </p>
  </section>
</template>
