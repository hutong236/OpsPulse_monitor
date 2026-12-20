import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";

import App from "../src/App.vue";
import { createApiClient } from "../src/api/client";
import { apiClientKey } from "../src/api/keys";
import { createAppRouter } from "../src/app/router";
import { useSessionStore } from "../src/stores/session";

const REQUEST_ID = "c869a915-e8e6-40a2-91ea-329e753da934";
const HOOK_MASKED = "****eeee";
const CONTACT = "00000000-0000-4000-8000-0000000000f1";
const JOB = "00000000-0000-4000-8000-0000000000e1";

function channelsBody() {
  return [
    {
      kind: "FEISHU",
      enabled: true,
      credential_ref: "****9876",
      endpoint_ref: HOOK_MASKED,
      config_epoch: 1,
      verified_epoch: 1,
    },
    {
      kind: "SMS",
      enabled: false,
      credential_ref: "****4321",
      endpoint_ref: "****smtp",
      config_epoch: 3,
      verified_epoch: null,
    },
  ] as const;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": REQUEST_ID },
  });
}

async function mountChannels(fetchImpl: typeof fetch) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const session = useSessionStore();
  session.snapshot = {
    status: "authenticated",
    subject: "管理员",
    grants: [],
    globalPermissions: ["channel.manage"],
    csrfToken: "csrf-token",
  };
  const api = createApiClient({ csrfToken: () => "csrf-token", fetchImpl });
  const router = createAppRouter({
    history: createMemoryHistory(),
    getSession: () => session.snapshot,
  });
  await router.push("/settings/channels");
  const wrapper = mount(App, {
    global: { plugins: [pinia, router], provide: { [apiClientKey as symbol]: api } },
  });
  await flushPromises();
  return { wrapper };
}

async function selectFeishu(wrapper: Awaited<ReturnType<typeof mountChannels>>["wrapper"]) {
  // 切到 FEISHU 后表单回填该渠道的掩码引用与 epoch
  await wrapper.find("form select").setValue("FEISHU");
  await flushPromises();
}

describe("channels ui", () => {
  it("lists FEISHU with masked refs only", async () => {
    const fetchMock = vi.fn(async () => json(channelsBody()));
    const { wrapper } = await mountChannels(fetchMock as unknown as typeof fetch);
    const text = wrapper.text();
    expect(text).toContain("FEISHU");
    await selectFeishu(wrapper);
    const inputs = wrapper.findAll("input").map((node) => node.element.value);
    expect(inputs.join("|")).toContain("****9876");
    expect(inputs.join("|")).toContain("****eeee");
    expect(inputs.join("|")).not.toContain("secret://");
    expect(inputs.join("|")).not.toContain("https://open.feishu.cn");
  });

  it("sends a test notification with the explicit contact and shows the job id", async () => {
    const bodies: Array<Record<string, unknown>> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/channels/FEISHU/test") && (init?.method ?? "GET") === "POST") {
        bodies.push(JSON.parse(String(init?.body)));
        return json({ job_id: JOB }, 202);
      }
      return json(channelsBody());
    });
    const { wrapper } = await mountChannels(fetchMock as unknown as typeof fetch);
    await selectFeishu(wrapper);

    await wrapper.find('[data-field="test-contact"]').setValue(CONTACT);
    await wrapper.find('[data-action="test-send"]').trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();

    expect(bodies).toEqual([{ expected_epoch: 1, test_contact_id: CONTACT }]);
    expect(wrapper.find('[data-field="test-result"]').text()).toContain(JOB);
  });

  it("shows the failure message when the test send is rejected", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/channels/FEISHU/test") && (init?.method ?? "GET") === "POST") {
        return json(
          {
            code: "INVALID_STATE",
            message: "渠道已停用，不能测试发送",
            request_id: REQUEST_ID,
            details: {},
          },
          409,
        );
      }
      return json(channelsBody());
    });
    const { wrapper } = await mountChannels(fetchMock as unknown as typeof fetch);
    await selectFeishu(wrapper);
    await wrapper.find('[data-field="test-contact"]').setValue(CONTACT);
    await wrapper.find('[data-action="test-send"]').trigger("click");
    await flushPromises();
    await wrapper.get('[data-form="confirm"]').trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("渠道已停用，不能测试发送");
  });
});
