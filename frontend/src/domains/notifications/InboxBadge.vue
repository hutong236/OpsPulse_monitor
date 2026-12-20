<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";

const session = useSessionStore();
const refresh = useRefreshStore();
const route = useRoute();
const api = inject(apiClientKey, null);
const count = ref<number | null>(null);
const allowed = computed(() => {
  const user = session.snapshot;
  return user.status === "authenticated" && user.grants.some(g =>
    g.permission === "inbox.read" && user.grants.some(a =>
      a.permission === "alert.read" && a.scope === g.scope));
});
watch([() => session.snapshot, () => refresh.tick, () => route.path], async (_, __, invalidate) => {
  count.value = null;
  if (!api || !allowed.value) return;
  const controller = new AbortController();
  invalidate(() => controller.abort());
  try {
    const page = await api.request<components["schemas"]["InboxPage"]>(
      "/api/v1/inbox?page_size=1&unread=true", {signal: controller.signal});
    if (!controller.signal.aborted) count.value = page.unread_count;
  } catch {
    // An unavailable count must not look like zero unread messages.
  }
}, {immediate:true});
</script>
<template>
  <RouterLink
    v-if="allowed"
    to="/inbox"
    class="navitem"
    data-unread
  >
    消息中心<i class="nav-count">{{ count ?? "—" }}</i>
  </RouterLink>
</template>
