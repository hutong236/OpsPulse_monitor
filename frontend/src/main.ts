import { createPinia } from "pinia";
import { createApp } from "vue";

import App from "./App.vue";
import { safeInternalPath } from "./app/guards";
import { createAppRouter } from "./app/router";
import { createApiClient } from "./api/client";
import { apiClientKey } from "./api/keys";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import { createRemoteSessionSource, useSessionStore } from "./stores/session";

const app = createApp(App);
const pinia = createPinia();
app.use(pinia);
const session = useSessionStore(pinia);
const redirect: { run: (() => void) | null } = { run: null };
const api = createApiClient({
  csrfToken: () => session.csrfToken(),
  onUnauthenticated: () => redirect.run?.(),
});
await session.load(createRemoteSessionSource(api));
const router = createAppRouter({ getSession: () => session.snapshot });
redirect.run = () => {
  const returnTo = safeInternalPath(router.currentRoute.value.fullPath);
  session.clear();
  void router.replace(returnTo ? { name: "login", query: { return_to: returnTo } } : { name: "login" });
};
app.provide(apiClientKey, api);
app.use(router);
app.mount("#app");
