import { defineStore } from "pinia";
import { ref } from "vue";

export const useRefreshStore = defineStore("refresh", () => {
  const tick = ref(0);
  const inflight = ref(false);
  const lastSuccessAt = ref<string | null>(null);
  const error = ref<string | null>(null);
  const intervalSeconds = ref(0);

  const lastTimezone = ref<string>();

  function recordSuccess(timestamp: string, timezone?: string | null): void {
    lastSuccessAt.value = timestamp;
    lastTimezone.value = timezone ?? undefined;
  }

  function request(): void {
    tick.value += 1;
  }

  return { tick, inflight, lastSuccessAt, lastTimezone, recordSuccess, error, intervalSeconds, request };
});
