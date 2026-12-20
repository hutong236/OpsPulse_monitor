<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { safeInternalPath } from "../app/guards";
import UnauthenticatedState from "../components/UnauthenticatedState.vue";

const route = useRoute();
const returnTo = computed(() => {
  const raw = route.query.return_to;
  return safeInternalPath(typeof raw === "string" ? raw : null);
});
const loginHref = computed(() =>
  returnTo.value ? `/login?return_to=${encodeURIComponent(returnTo.value)}` : "/login",
);
</script>

<template>
  <UnauthenticatedState
    :return-to="returnTo"
    as-page
  />
  <p>
    <RouterLink :to="loginHref">前往登录</RouterLink>
  </p>
</template>
