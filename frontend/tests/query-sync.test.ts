import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { useQueryWriteback } from "../src/composables/useListQuery";

function makeRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div/>" } }],
  });
}

it("writes changed state into query, preserves siblings and omits defaults", async () => {
  const scopeId = ref("a");
  const page = ref(1);
  const router = makeRouter();
  await router.push("/reports?scope_id=a&x=1");
  const TestView = {
    setup(): () => string {
      useQueryWriteback({ scope_id: scopeId, page });
      return () => "<div/>";
    },
  };
  mount(TestView, { global: { plugins: [router] } });

  scopeId.value = "b";
  await new Promise((resolve) => setTimeout(resolve));
  expect(router.currentRoute.value.query).toEqual({ scope_id: "b", x: "1" });

  page.value = 2;
  await new Promise((resolve) => setTimeout(resolve));
  expect(router.currentRoute.value.query).toEqual({ scope_id: "b", x: "1", page: "2" });

  // page=1 为默认值，不写入
  page.value = 1;
  await new Promise((resolve) => setTimeout(resolve));
  expect(router.currentRoute.value.query).toEqual({ scope_id: "b", x: "1" });
});

it("is a no-op without a router (component-level tests)", () => {
  const scopeId = ref("a");
  const TestView = {
    setup(): () => string {
      useQueryWriteback({ scope_id: scopeId });
      return () => "<div/>";
    },
  };
  expect(() => mount(TestView)).not.toThrow();
  scopeId.value = "b";
});
