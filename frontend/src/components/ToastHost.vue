<script setup lang="ts">
import { useUiStore } from "../stores/ui";

const ui = useUiStore();
</script>

<template>
  <div
    v-if="ui.toast"
    class="toast"
    role="status"
  >
    {{ ui.toast }}
  </div>
</template>
