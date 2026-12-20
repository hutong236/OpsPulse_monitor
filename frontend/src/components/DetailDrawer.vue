<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from "vue";

const props = defineProps<{ open: boolean }>();
const emit = defineEmits<{ close: [] }>();
const dialogEl = ref<HTMLDialogElement | null>(null);

async function present(): Promise<void> {
  await nextTick();
  if (dialogEl.value && !dialogEl.value.open) dialogEl.value.showModal();
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      await present();
    } else {
      dialogEl.value?.close();
    }
  },
);

// 组件以 open=true 挂载时（告警详情路由直接进入），watch 不会触发，挂载后主动弹出。
onMounted(() => {
  if (props.open) void present();
});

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
