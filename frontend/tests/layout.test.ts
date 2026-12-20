import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createAppRouter } from "../src/app/router";
import { anonymousSessionSource, useSessionStore } from "../src/stores/session";

describe("app layout", () => {
  it("renders sidebar navigation groups with a skip link and one entry per module", async () => {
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

    expect(wrapper.get("a.skip-link").attributes("href")).toBe("#main");
    expect(wrapper.find("main#main").exists()).toBe(true);

    const labels = wrapper.findAll("p.navlabel").map((node) => node.text());
    expect(labels).toEqual(["运维工作空间", "管理与审计"]);

    const hrefs = wrapper.findAll("a.navitem").map((node) => node.attributes("href"));
    expect(hrefs.filter((href) => href === "/dashboard")).toHaveLength(1);
    expect(hrefs.filter((href) => href === "/inbox")).toHaveLength(1);
    expect(hrefs.filter((href) => href === "/settings/audit")).toHaveLength(1);
    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("服务端仍会单独校验");
    await router.push("/login");
    expect(wrapper.find("main form").exists()).toBe(true);
    expect(wrapper.text()).not.toContain("角色开关");
  });
});
