import { mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { onTestFinished, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { anonymousSessionSource, useSessionStore } from "../src/stores/session";

export async function mountAnonymousApp() {
  const pinia = createPinia();
  const session = useSessionStore(pinia);
  await session.load(anonymousSessionSource);
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/");
  await router.isReady();

  // 登录页挂载会请求 CSRF，避免测试触发 happy-dom 的真实网络请求。
  const fetchImpl = vi.fn<typeof fetch>(async (input) => {
    if (String(input) !== "/api/v1/auth/csrf") throw new Error("Unexpected anonymous request");
    return Response.json({ csrf_token: "test-csrf" });
  });
  const api = createApiClient({ fetchImpl });
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  onTestFinished(() => wrapper.unmount());
  return { wrapper, router, fetchImpl };
}
