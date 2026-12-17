import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createAppRouter } from "../src/app/router";
import { anonymousSessionSource, useSessionStore } from "../src/stores/session";
import ShellView from "../src/views/ShellView.vue";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("shell", () => {
  it("shows the anonymous layout and no identity switch", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const session = useSessionStore();
    await session.load(anonymousSessionSource);
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => session.snapshot,
    });
    await router.push("/");
    await router.isReady();
    const wrapper = mount(App, { global: { plugins: [pinia, router] } });

    expect(wrapper.text()).toContain("未认证");
    expect(wrapper.text()).toContain("工作台");
    expect(wrapper.text()).not.toContain("身份切换");
    expect(wrapper.find("input").exists()).toBe(false);

    await wrapper.get("a[href='/dashboard']").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.name).toBe("unauthenticated");
  });

  it("renders the live probe result from the dev server path", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        expect(String(input)).toContain("/health/live");
        return new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "content-type": "application/json", "X-Request-ID": REQUEST_ID },
        });
      }),
    );
    const wrapper = mount(ShellView);

    await wrapper.get("[data-action='health-live']").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("ok");
  });
});
