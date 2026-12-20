<script setup lang="ts">
withDefaults(defineProps<{ returnTo: string | null; asPage?: boolean }>(), { asPage: false });
</script>

<template>
  <section class="state">
    <h1 v-if="asPage">
      需要身份认证
    </h1>
    <h2 v-else>
      需要身份认证
    </h2>
    <p>请重新登录后继续。</p>
    <p v-if="returnTo">
      原先请求的站内路径：{{ returnTo }}
    </p>
  </section>
</template>
