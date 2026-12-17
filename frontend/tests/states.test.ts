import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import ConflictState from "../src/components/ConflictState.vue";
import EmptyState from "../src/components/EmptyState.vue";
import ErrorState from "../src/components/ErrorState.vue";
import ForbiddenState from "../src/components/ForbiddenState.vue";
import UnauthenticatedState from "../src/components/UnauthenticatedState.vue";

const REQUEST_ID = "11111111-1111-4111-8111-111111111111";

describe("state components", () => {
  it("renders an empty state without turning it into zero", () => {
    const wrapper = mount(EmptyState, {
      props: { title: "没有数据", description: "当前范围没有可显示的记录" },
    });

    expect(wrapper.get("[role='status']").text()).toContain("没有数据");
    expect(wrapper.text()).toContain("当前范围没有可显示的记录");
    expect(wrapper.text()).not.toContain("0");
  });

  it("renders an error state with the request id and a retry button", async () => {
    const wrapper = mount(ErrorState, {
      props: { title: "请求失败", message: "网络不可达", requestId: REQUEST_ID },
    });

    expect(wrapper.get("[role='alert']").text()).toContain("网络不可达");
    expect(wrapper.text()).toContain(REQUEST_ID);
    await wrapper.get("button").trigger("click");
    expect(wrapper.emitted("retry")).toHaveLength(1);
  });

  it("explains a missing request id", () => {
    const wrapper = mount(ErrorState, {
      props: { title: "请求失败", message: "网络不可达", requestId: null },
    });

    expect(wrapper.text()).toContain("没有服务端编号");
  });

  it("renders 401 without a credential control", () => {
    const wrapper = mount(UnauthenticatedState, { props: { returnTo: null } });

    expect(wrapper.text()).toContain("需要身份认证");
    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.find("form").exists()).toBe(false);
  });

  it("renders 403 without an object name", () => {
    const wrapper = mount(ForbiddenState);

    expect(wrapper.text()).toContain("没有权限执行该操作");
    expect(wrapper.text()).not.toContain("hidden");
  });

  it("renders 409 with the server version and no overwrite action", () => {
    const wrapper = mount(ConflictState, {
      props: {
        message: "事件已更新，请刷新后重试",
        code: "VERSION_CONFLICT",
        requestId: REQUEST_ID,
        currentVersion: 4,
      },
    });

    expect(wrapper.text()).toContain("资源版本冲突");
    expect(wrapper.text()).toContain("VERSION_CONFLICT");
    expect(wrapper.text()).toContain(REQUEST_ID);
    expect(wrapper.text()).toContain("4");
    expect(wrapper.text()).toContain("不会自动用服务端内容覆盖");
    expect(wrapper.find("button").exists()).toBe(false);
  });
});
