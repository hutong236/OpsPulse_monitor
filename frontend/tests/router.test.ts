import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { createAppRouter } from "../src/app/router";
import { moduleRoutes } from "../src/app/routes";
import type { SessionState } from "../src/stores/session";
import ModulePlaceholderView from "../src/views/ModulePlaceholderView.vue";
import UnauthenticatedView from "../src/views/UnauthenticatedView.vue";

const anonymous: SessionState = { status: "anonymous" };
const authenticated: SessionState = {
  status: "authenticated",
  subject: "synthetic-user",
  grants: [{ permission: "resource.read", scope: "scope-a" }],
};

const modulePaths = [
  "/dashboard",
  "/resources",
  "/alerts",
  "/topology",
  "/inbox",
  "/reports",
  "/settings/integrations",
  "/settings/resources",
  "/settings/rules",
  "/settings/releases",
  "/settings/maintenance",
  "/settings/users",
  "/settings/roles",
  "/settings/oncall",
  "/settings/channels",
  "/settings/notifications",
  "/settings/system",
  "/settings/health",
  "/settings/audit",
];

describe("module routes", () => {
  it("matches the FRS navigation table and gates each route by permission", () => {
    expect(moduleRoutes.map((route) => route.path)).toEqual(modulePaths);

    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => anonymous,
    });
    for (const path of modulePaths) {
      const record = router.getRoutes().find((route) => route.path === path);
      expect(record?.meta.requiresAuth).toBe(true);
      expect(typeof record?.meta.permission).toBe("string");
    }
    expect(router.getRoutes().find((route) => route.path === "/resources")?.meta.delivered).toBe(true);
    expect(router.getRoutes().find((route) => route.path === "/alerts")?.meta.delivered).toBe(false);
    expect(router.getRoutes().find((route) => route.path === "/settings/users")?.meta.delivered).toBe(
      true,
    );
    expect(
      router.getRoutes().find((route) => route.path === "/settings/integrations")?.meta.delivered,
    ).toBe(true);
  });
});

describe("router guard", () => {
  it("redirects an anonymous session away from a module route", async () => {
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => anonymous,
    });

    await router.push("/dashboard");

    expect(router.currentRoute.value.name).toBe("login");
    expect(router.currentRoute.value.query.return_to).toBe("/dashboard");
  });

  it("lets an authenticated session reach an undelivered module", async () => {
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => ({
        status: "authenticated",
        subject: "synthetic-user",
        grants: [{ permission: "alert.read", scope: "scope-a" }],
      }),
    });

    await router.push("/alerts");
    await router.isReady();
    const wrapper = mount(ModulePlaceholderView, { global: { plugins: [router] } });

    expect(router.currentRoute.value.name).toBe("alerts");
    expect(wrapper.text()).toContain("告警中心");
    expect(wrapper.text()).toContain("未在 Issue #9 交付");
  });

  it("redirects a missing permission pair to forbidden", async () => {
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => authenticated,
      routes: [
        {
          path: "/secret",
          name: "secret",
          component: { render: () => null },
          meta: { requiresAuth: true, permission: "audit.read", scope: "scope-a" },
        },
      ],
    });

    await router.push("/secret");

    expect(router.currentRoute.value.name).toBe("forbidden");
    expect(router.currentRoute.value.fullPath).not.toContain("secret");
  });

  it("names an unknown path instead of sending it to a module", async () => {
    const router = createAppRouter({
      history: createMemoryHistory(),
      getSession: () => anonymous,
    });

    await router.push("/missing-page");

    expect(router.currentRoute.value.name).toBe("not-found");
  });
});

describe("UnauthenticatedView", () => {
  it("does not render an external return target or a credential form", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/unauthenticated", component: UnauthenticatedView }],
    });
    await router.push({ path: "/unauthenticated", query: { return_to: "https://evil.example/phish" } });
    await router.isReady();
    const wrapper = mount(UnauthenticatedView, { global: { plugins: [router] } });

    expect(wrapper.text()).toContain("需要身份认证");
    expect(wrapper.text()).not.toContain("evil.example");
    expect(wrapper.find("form").exists()).toBe(false);
    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.find("a").attributes("href")).toBe("/login");
  });

  it("shows a safe internal path as text", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/unauthenticated", component: UnauthenticatedView }],
    });
    await router.push({ path: "/unauthenticated", query: { return_to: "/alerts?event_id=1" } });
    await router.isReady();
    const wrapper = mount(UnauthenticatedView, { global: { plugins: [router] } });

    expect(wrapper.text()).toContain("/alerts?event_id=1");
    expect(wrapper.find("a").attributes("href")).toContain("/login?return_to=");
    expect(wrapper.find("a").attributes("href")).not.toContain("evil.example");
  });
});
