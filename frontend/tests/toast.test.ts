import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it } from "vitest";

import ToastHost from "../src/components/ToastHost.vue";
import { useUiStore } from "../src/stores/ui";

describe("toast host", () => {
  it("keeps the status live region mounted before and after the toast", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const ui = useUiStore();
    const wrapper = mount(ToastHost);

    // live region 常挂载：toast 出现前 role="status" 容器已存在，内容切换才可被读屏播报
    expect(wrapper.find('[role="status"]').exists()).toBe(true);
    expect(wrapper.find(".toast").exists()).toBe(false);

    ui.toast = "已保存";
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toBe("已保存");

    ui.toast = null;
    await flushPromises();
    expect(wrapper.find('[role="status"]').exists()).toBe(true);
    expect(wrapper.find(".toast").exists()).toBe(false);
  });
});
