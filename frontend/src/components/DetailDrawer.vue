<script setup lang="ts">
import { nextTick, ref, watch } from "vue";

const props = defineProps<{ open: boolean }>();
const emit = defineEmits<{ close: [] }>();
const dialogEl = ref<HTMLDialogElement | null>(null);

watch(
  () => props.open,
  async (open) => {
    if (open) {
      await nextTick();
      if (!dialogEl.value?.open) dialogEl.value?.showModal();
    } else {
      dialogEl.value?.close();
    }
  },
  { immediate: true },
);

function onClose(): void {
  // Escape（真实浏览器）或编程式 close 都会触发 close 事件
  emit("close");
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="drawer-panel"
    aria-modal="true"
    @close="onClose"
  >
    <div class="drawer-body">
      <slot />
    </div>
  </dialog>
</template>
