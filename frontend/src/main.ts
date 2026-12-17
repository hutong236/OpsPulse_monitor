import { createPinia } from "pinia";
import { createApp } from "vue";

import App from "./App.vue";
import { createAppRouter } from "./app/router";
import "./styles/base.css";
import { anonymousSessionSource, useSessionStore } from "./stores/session";

const app = createApp(App);
const pinia = createPinia();
app.use(pinia);
const session = useSessionStore(pinia);
await session.load(anonymousSessionSource);
app.use(createAppRouter({ getSession: () => session.snapshot }));
app.mount("#app");
