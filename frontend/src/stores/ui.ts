import { defineStore } from "pinia";
import { ref } from "vue";

export interface ConfirmField {
  key: string;
  label: string;
  type?: "text" | "number";
  required?: boolean;
  initial?: string;
  placeholder?: string;
}

export interface ConfirmRequest {
  title: string;
  message: string;
  confirmLabel?: string;
  danger?: boolean;
  fields?: ConfirmField[];
}

interface PendingConfirm extends ConfirmRequest {
  resolve: (value: Record<string, string> | null) => void;
}

export const useUiStore = defineStore("ui", () => {
  const pending = ref<PendingConfirm | null>(null);
  const toast = ref<string | null>(null);
  let toastTimer: ReturnType<typeof setTimeout> | null = null;

  function ask(request: ConfirmRequest): Promise<Record<string, string> | null> {
    if (pending.value) pending.value.resolve(null);
    return new Promise((resolve) => {
      pending.value = { ...request, resolve };
    });
  }

  function answer(values: Record<string, string> | null): void {
    const current = pending.value;
    if (!current) return;
    pending.value = null;
    current.resolve(values);
  }

  function notify(text: string): void {
    toast.value = text;
    if (toastTimer !== null) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast.value = null;
    }, 3500);
  }

  function clearToast(): void {
    if (toastTimer !== null) clearTimeout(toastTimer);
    toastTimer = null;
    toast.value = null;
  }

  return { pending, toast, ask, answer, notify, clearToast };
});
