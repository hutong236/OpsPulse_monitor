import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mountAnonymousApp } from "./anonymousApp";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("shell", () => {
  it("shows the anonymous layout and no identity switch", async () => {
    const { wrapper, router, fetchImpl } = await mountAnonymousApp();

    expect(wrapper.text()).toContain("未认证");
    expect(wrapper.text()).toContain("工作台");
    expect(wrapper.text()).not.toContain("身份切换");
    expect(wrapper.find("input").exists()).toBe(false);

    await wrapper.get("a[href='/dashboard']").trigger("click");
    await flushPromises();
    expect(fetchImpl).toHaveBeenCalledExactlyOnceWith("/api/v1/auth/csrf", expect.objectContaining({ method: "GET" }));
    expect(wrapper.find("main [role=alert]").exists()).toBe(false);

    expect(router.currentRoute.value.name).toBe("login");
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
    const { wrapper } = await mountAnonymousApp();

    await wrapper.get("[data-action='health-live']").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("ok");
  });
});
