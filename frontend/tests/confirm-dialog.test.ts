import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it } from "vitest";
import { nextTick } from "vue";

import ConfirmDialog from "../src/components/ConfirmDialog.vue";
import { useConfirm } from "../src/composables/useConfirm";
import { useUiStore } from "../src/stores/ui";

describe("confirm dialog", () => {
  it("resolves with values on confirm and opens a native dialog", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const confirm = useConfirm();
    const wrapper = mount(ConfirmDialog);
    await flushPromises();

    const pendingPromise = confirm.ask({
      title: "发布规则",
      message: "将发布草稿版本并下发。",
      confirmLabel: "发布",
      danger: true,
    });
    await flushPromises();
    await nextTick();
    const dialog = wrapper.find("dialog");
    expect(dialog.attributes("open")).toBeDefined();
    expect(dialog.attributes("aria-modal")).toBe("true");
    expect(wrapper.text()).toContain("发布规则");

    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    await expect(pendingPromise).resolves.toEqual({});
    expect(wrapper.find("dialog").attributes("open")).toBeUndefined();
  });

  it("resolves null on cancel and unmounts the form afterwards", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const ui = useUiStore();
    const confirm = useConfirm();
    const wrapper = mount(ConfirmDialog);
    await flushPromises();

    const pendingPromise = confirm.ask({ title: "删除分组", message: "不可恢复。" });
    await flushPromises();
    await nextTick();
    await wrapper.get('[data-action="confirm-cancel"]').trigger("click");
    await flushPromises();
    await expect(pendingPromise).resolves.toBeNull();

    // 取消后待确认状态清空，表单随之卸载，不可能二次提交
    expect(ui.pending).toBeNull();
    expect(wrapper.find('[data-form="confirm"]').exists()).toBe(false);
  });

  it("requires filled reason fields before confirming", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const confirm = useConfirm();
    const wrapper = mount(ConfirmDialog);
    await flushPromises();

    const pendingPromise = confirm.ask({
      title: "禁用用户",
      message: "禁用会吊销全部会话。",
      fields: [{ key: "reason", label: "禁用原因", required: true, initial: "" }],
    });
    await flushPromises();
    await nextTick();
    // 动态字段的 name 按字段 key 绑定（原缺陷：缺 : 绑定，反引号作为字面量输出）
    expect(wrapper.get('[data-field="confirm-reason"]').attributes("name")).toBe("confirm-reason");
    // 必填字段为空时提交被拦下
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    await wrapper.get('[data-field="confirm-reason"]').setValue("违规账号");
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    await expect(pendingPromise).resolves.toEqual({ reason: "违规账号" });
  });

  it("replaces a pending ask with a null resolution for the older one", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const confirm = useConfirm();
    const wrapper = mount(ConfirmDialog);
    await flushPromises();

    const first = confirm.ask({ title: "第一个", message: "旧请求" });
    const second = confirm.ask({ title: "第二个", message: "新请求" });
    await flushPromises();
    await nextTick();

    await expect(first).resolves.toBeNull();
    expect(wrapper.text()).toContain("第二个");
    await wrapper.get('[data-action="confirm-cancel"]').trigger("click");
    await flushPromises();
    await expect(second).resolves.toBeNull();
  });
});
