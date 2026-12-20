import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { h, ref } from "vue";
import { createMemoryHistory, createRouter, RouterView, type Router } from "vue-router";

import { useUnsavedGuard } from "../src/composables/useUnsavedGuard";

// onBeforeRouteLeave 只对渲染在 RouterView 内的路由组件生效
function mountGuard(): { router: Router; dirty: ReturnType<typeof ref<boolean>> } {
  const dirty = ref(false);
  const GuardedView = {
    setup(): () => ReturnType<typeof h> {
      useUnsavedGuard(dirty);
      return () => h("div");
    },
  };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      // 两条独立路由记录：leaveGuards 仅在路由记录失活时触发
      { path: "/editor", component: GuardedView },
      { path: "/elsewhere", component: { template: "<div/>" } },
    ],
  });
  mount({ setup: () => () => h(RouterView) }, { global: { plugins: [router] } });
  return { router, dirty };
}

describe("unsaved guard", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("blocks route leave while dirty and allows after confirmation", async () => {
    const confirmMock = vi.fn(() => false);
    vi.stubGlobal("confirm", confirmMock);
    const { router, dirty } = mountGuard();
    await router.push("/editor");
    await router.isReady();

    dirty.value = true;
    await router.push("/elsewhere");
    expect(confirmMock).toHaveBeenCalledTimes(1);
    expect(router.currentRoute.value.path).toBe("/editor");

    confirmMock.mockReturnValue(true);
    await router.push("/elsewhere");
    expect(router.currentRoute.value.path).toBe("/elsewhere");
  });

  it("leaves silently when clean", async () => {
    const confirmMock = vi.fn(() => false);
    vi.stubGlobal("confirm", confirmMock);
    const { router } = mountGuard();
    await router.push("/editor");
    await router.isReady();
    await router.push("/elsewhere");
    expect(router.currentRoute.value.path).toBe("/elsewhere");
    expect(confirmMock).not.toHaveBeenCalled();
  });

  it("is a no-op without a router (component-level tests)", () => {
    const dirty = ref(false);
    const TestView = {
      setup(): () => ReturnType<typeof h> {
        useUnsavedGuard(dirty);
        return () => h("div");
      },
    };
    expect(() => mount(TestView)).not.toThrow();
    dirty.value = true;
  });
});
