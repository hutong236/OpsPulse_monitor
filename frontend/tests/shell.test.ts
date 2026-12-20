import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "../src/stores/session";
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

    expect(wrapper.get("main a[href='/login']").text()).toContain("登录");
    expect(wrapper.get("main").text()).toContain("尚未检查");
    await wrapper.get("main a[href='/dashboard']").trigger("click");
    await flushPromises();
    expect(fetchImpl).toHaveBeenCalledExactlyOnceWith("/api/v1/auth/csrf", expect.objectContaining({ method: "GET" }));
    expect(wrapper.find("main [role=alert]").exists()).toBe(false);

    expect(router.currentRoute.value.name).toBe("login");
  });

  it("only offers authorized shortcuts after login", async () => {
    const { wrapper } = await mountAnonymousApp();
    useSessionStore().apply({
      status: "authenticated",
      subject: "测试用户",
      grants: [{ permission: "resource.read", scope: "test" }],
    });
    await flushPromises();
    expect(wrapper.findAll("main a").map(link => link.attributes("href"))).toEqual(["/resources"]);
  });

  it("recovers from a failed probe on retry", async () => {
    vi.stubGlobal("fetch", vi.fn()
      .mockRejectedValueOnce(new Error("offline"))
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce(Response.json({ status: "ok" })));
    const { wrapper } = await mountAnonymousApp();
    await wrapper.get("[data-action='health-live']").trigger("click");
    await flushPromises();
    expect(wrapper.get("main [role=alert]").text()).toContain("检查失败");
    const retry = wrapper.get("[data-action='health-live']");
    expect(retry.text()).toBe("重试");
    await retry.trigger("click");
    await flushPromises();
    expect(wrapper.find("main [role=alert]").exists()).toBe(false);
    expect(wrapper.get("main [role=status]").text()).toContain("ok");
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

    expect(wrapper.get("main [role=status]").text()).toContain("ok");
    await wrapper.get("[data-action='health-live']").trigger("click");
    expect(wrapper.get("main [role=status]").text()).not.toContain("ok");
    await flushPromises();
  });
});
