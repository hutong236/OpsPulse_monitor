<script setup lang="ts">
import { nextTick, ref, watch } from "vue";

import { useUiStore } from "../stores/ui";

const ui = useUiStore();
const dialogEl = ref<HTMLDialogElement | null>(null);
const values = ref<Record<string, string>>({});

watch(
  () => ui.pending,
  async (pending, previous) => {
    if (pending && !previous) {
      values.value = Object.fromEntries(
        (pending.fields ?? []).map((field) => [field.key, field.initial ?? ""]),
      );
      await nextTick();
      dialogEl.value?.showModal();
    } else if (!pending && previous) {
      dialogEl.value?.close();
    }
  },
);

function cancel(): void {
  ui.answer(null);
}

function submit(): void {
  const pending = ui.pending;
  if (!pending) return;
  for (const field of pending.fields ?? []) {
    if (field.required && !(values.value[field.key] ?? "").trim()) return;
  }
  ui.answer({ ...values.value });
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="dialog-panel"
    aria-modal="true"
    :aria-label="ui.pending?.title"
    @close="cancel"
  >
    <template v-if="ui.pending">
      <h2>{{ ui.pending.title }}</h2>
      <p>{{ ui.pending.message }}</p>
      <form
        data-form="confirm"
        @submit.prevent="submit"
      >
        <label
          v-for="field in ui.pending.fields"
          :key="field.key"
        >
          {{ field.label }}
          <input
            v-model="values[field.key]"
            :type="field.type ?? 'text'"
            :required="field.required"
            :placeholder="field.placeholder"
            :data-field="`confirm-${field.key}`"
            :name="`confirm-${field.key}`"
            autocomplete="off"
          >
        </label>
        <div class="confirm-actions">
          <button
            type="button"
            class="btn"
            data-action="confirm-cancel"
            @click="cancel"
          >
            取消
          </button>
          <button
            type="submit"
            class="btn"
            :class="{ danger: ui.pending.danger }"
            data-action="confirm-accept"
          >
            {{ ui.pending.confirmLabel ?? "确认" }}
          </button>
        </div>
      </form>
    </template>
  </dialog>
</template>

<style scoped>
.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 14px;
}

.dialog-panel p {
  color: var(--muted);
  font-size: 13px;
}
</style>
