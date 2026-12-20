<script setup lang="ts">
import { useUiStore } from "../stores/ui";

const ui = useUiStore();
</script>

<template>
  <!-- live region 常挂载：新插入的 live region 不可靠播报，仅切换内部内容 -->
  <div
    class="toast-host"
    role="status"
  >
    <div
      v-if="ui.toast"
      class="toast"
    >
      {{ ui.toast }}
    </div>
  </div>
</template>

<style scoped>
.toast-host {
  display: contents;
}
</style>
