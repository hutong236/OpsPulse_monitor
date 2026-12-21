<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { useRoute } from "vue-router";
import WindowsPanel from "./WindowsPanel.vue";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useUnsavedGuard } from "../../composables/useUnsavedGuard";
import { useSessionStore } from "../../stores/session";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type Schema = components["schemas"];
type Channel = Schema["ChannelInfo"];
type Contact = Schema["ContactInfo"];
const policy = ref<{
  id: string;
  enabled: boolean;
  active_number: number | null;
  latest_number: number | null;
  issues?: string[];
  can_enable?: boolean;
} | null>(null);
const policyNotice = ref("");
const policyBusy = ref(false);

async function loadPolicy(): Promise<void> {
  // 只读加载：不在此创建草稿（空路由策略违背"无收件人不显示就绪"语义）。
  if (!api || !scope.value) return;
  try {
    const items = await api.request<
      { id: string; enabled: boolean; active_number: number | null; latest_number: number | null }[]
    >(`/api/v1/notification-policies?scope_id=${scope.value}`);
    policy.value = items[0] ?? null;
    policyNotice.value = policy.value ? "" : "当前业务域没有策略草稿。";
  } catch (error) {
    policyNotice.value = error instanceof Error ? error.message : "策略加载失败";
  }
}

async function policyAction(action: "validate" | "enable" | "disable"): Promise<void> {
  if (!api || !policy.value || policyBusy.value) return;
  policyBusy.value = true;
  policyNotice.value = "";
  try {
    if (action === "validate") {
      const result = await api.request<{ issues: string[]; can_enable: boolean }>(
        `/api/v1/notification-policies/${policy.value.id}/validate`,
        { method: "POST" },
      );
      policy.value.issues = result.issues;
      policy.value.can_enable = result.can_enable;
      policyNotice.value = result.can_enable ? "可启用。" : "存在未决问题，暂不能启用。";
      return;
    }
    const label = action === "enable" ? "启用" : "停用";
    const values = await confirm.ask({
      title: `${label}通知策略`,
      message:
        action === "enable"
          ? "启用后按当前路由策略投递通知，请确认预检已通过。"
          : "停用后该业务域的告警通知将不再投递，仅保留站内消息。",
      confirmLabel: label,
      danger: action === "disable",
    });
    if (!values) return;
    policy.value = await api.request(`/api/v1/notification-policies/${policy.value.id}/${action}`, {
      method: "POST",
    });
    policyNotice.value = action === "enable" ? "策略已启用。" : "策略已停用。";
  } catch (error) {
    policyNotice.value = error instanceof Error ? error.message : "操作失败";
  } finally {
    policyBusy.value = false;
  }
}

const kinds = ["WECOM","SMS","EMAIL","FEISHU"] as const;
const roles = ["FIRST_ONCALL","SECOND_OWNER","MANAGER","APP_OWNER"] as const;
const api = inject(apiClientKey, null);
const session = useSessionStore();
const route = useRoute();
const confirm = useConfirm();
const mode = computed(() => route.name);
const scopeChoices = computed(() => {
  const user = session.snapshot;
  if (user.status !== "authenticated") return [];
  const code = mode.value === "settings-oncall" ? "contact.manage" : "policy.manage";
  return scopeChoicesFor(user.grants, user.businessScopes, [code]);
});
// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () => session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);
const scope=ref("");
useQueryWriteback({ scope_id: scope });
const page=ref(1);
const contacts=ref<Schema["ContactsPage"]|null>(null);
const channels=ref<readonly Channel[]>([]);
const report=ref<Schema["CheckResult"]|null>(null);
const busy=ref(false);
const error=ref("");
const success=ref("");
const kind=ref<Channel["kind"]>("SMS");
const testContact=ref("");
const testResult=ref("");
const user=ref("");
const credential=ref("");
const endpoint=ref("");
const enabled=ref(false);
const epoch=ref(0);
const selected=ref<Contact["roles"][number][]>([]);
const refs=ref<Record<string,string>>({});
let sequence=0;
// 联系人/渠道表单快照：与当前输入不一致即视为有未保存修改
const formSnapshot=ref("");
function formStateJson():string{
  return JSON.stringify([user.value, selected.value, refs.value, enabled.value]);
}
const formDirty=computed(() => formSnapshot.value !== "" && formSnapshot.value !== formStateJson());
useUnsavedGuard(formDirty);
function edit(contact?:Contact){
  user.value=contact?.user_id??"";
  selected.value=[...contact?.roles??[]];
  refs.value={...contact?.endpoint_refs};
  epoch.value=contact?.config_epoch??0;
  enabled.value=contact?.enabled??false;
  formSnapshot.value=formStateJson();
}
function selectChannel(){
  const channel=channels.value.find(c=>c.kind===kind.value);
  credential.value=channel?.credential_ref??"";
  endpoint.value=channel?.endpoint_ref??"";
  enabled.value=channel?.enabled??false;
  epoch.value=channel?.config_epoch??0;
}
async function load(){
  const run=++sequence;
  channels.value=[];
  contacts.value=null;
  report.value=null;
  edit();
  selectChannel();
  error.value="";
  if (!api) return;
  busy.value=true;
  try {
    if (mode.value==="settings-channels") {
      const result=await api.request<Channel[]>("/api/v1/channels");
      if(run===sequence){channels.value=result;selectChannel();}
    } else if (scope.value && mode.value==="settings-oncall") {
      const result=await api.request<Schema["ContactsPage"]>(
        "/api/v1/contacts?scope_id="+scope.value+"&page="+page.value);
      if(run===sequence) contacts.value=result;
    } else if (scope.value) {
      const result=await api.request<Schema["CheckResult"]>("/api/v1/notification-policies/preflight",
        {method:"POST",body:{scope_id:scope.value}});
      if(run===sequence) report.value=result;
    }
  } catch {
    if(run===sequence) error.value="配置读取失败，请检查权限。";
  } finally {
    if(run===sequence) busy.value=false;
  }
}
watch([mode,()=>session.snapshot],()=>{
  scope.value=scopeChoices.value[0]?.id??"";
  page.value=1;
  success.value="";
  void load();
},{immediate:true});
watch(kind,()=>{
  testResult.value="";
  selectChannel();
});
// FR-NOTIFY-06 测试发送（设计 02:133）：显式联系人 + 当前 epoch；Idempotency-Key 显式传入。
async function sendTest(){
  if (!api || busy.value || !testContact.value.trim()) return;
  const values = await confirm.ask({
    title: "发送测试通知",
    message: "将向所选联系人发送一次显式测试投递，用于验证渠道配置。",
    confirmLabel: "发送",
  });
  if (!values) return;
  busy.value=true;
  error.value="";
  testResult.value="";
  try {
    const body=await api.request<{job_id:string}>(`/api/v1/channels/${kind.value}/test`,{
      method:"POST",
      body:{expected_epoch:epoch.value,test_contact_id:testContact.value.trim()},
      idempotencyKey:crypto.randomUUID(),
    });
    testResult.value=body.job_id;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "测试发送失败。";
  } finally {
    busy.value=false;
  }
}
async function draft(){
  if (!api || busy.value || !report.value) return;
  const run=sequence;
  busy.value=true;
  try {
    await api.request("/api/v1/notification-policies", {
      method:"POST",
      headers:{"If-Match":String(report.value.version)},
      body:{scope_id:scope.value},
    });
    if (run===sequence) await load();
  } catch {
    if (run===sequence) {
      busy.value=false;
      error.value="草稿保存失败，请重新加载并确认版本。";
    }
  }
}
async function save(){
  if(!api || busy.value) return;
  const channel=mode.value==="settings-channels";
  const run=sequence;
  const body=channel ? {
    kind:kind.value,credential_ref:credential.value,endpoint_ref:endpoint.value,enabled:enabled.value,
  } : {
    user_id:user.value,scope_id:scope.value,enabled:enabled.value,roles:selected.value,
    endpoint_refs:Object.fromEntries(Object.entries(refs.value).filter(([,value])=>value)),
  };
  busy.value=true;
  error.value="";
  success.value="";
  try {
    await api.request(channel?"/api/v1/channels":"/api/v1/contacts",{
      method:"PUT",body,headers:{"If-Match":String(epoch.value)},
    });
    if(run!==sequence) return;
    success.value="已保存，须重新预检。";
    await load();
  } catch {
    if(run===sequence){
      error.value="保存失败，请检查授权、引用格式和版本。";
      busy.value=false;
    }
  }
}
</script>

<template>
  <section>
    <h1>{{ route.meta.title }}</h1>
    <p>真实投递未启用。仅填写 secret:// 开头的引用，禁止输入凭证或联系方式。</p>
    <select
      v-if="mode!=='settings-channels'"
      v-model="scope"
      aria-label="业务域"
      :disabled="busy"
      @change="page=1;load()"
    >
      <option
        v-for="choice in scopeChoices"
        :key="choice.id"
        :value="choice.id"
      >
        {{ choice.label }}
      </option>
    </select>
    <p
      v-if="directoryMissing && mode!=='settings-channels'"
      role="alert"
      data-field="scope-directory-missing"
    >
      {{ SCOPE_DIRECTORY_MISSING_HINT }}
    </p>
    <button
      type="button"
      :disabled="busy"
      @click="load"
    >
      重新加载
    </button>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-if="success"
      role="status"
    >
      {{ success }}
    </p>
    <template v-if="mode==='settings-notifications'">
      <WindowsPanel
        v-if="scope"
        :key="scope"
        :scope="scope"
      />
      <section
        v-if="scope"
        data-section="policy-routing"
      >
        <h2>业务路由策略</h2>
        <button
          type="button"
          data-action="load-policy"
          :disabled="busy"
          @click="loadPolicy"
        >
          加载策略
        </button>
        <p
          v-if="policy"
          data-field="policy-state"
        >
          策略 {{ policy.id.slice(0, 8) }} ·
          {{ policy.enabled ? `已启用（v${policy.active_number}）` : "未启用" }} ·
          最新草稿 v{{ policy.latest_number ?? "—" }}
        </p>
        <div
          v-if="policy"
          class="filters"
        >
          <button
            type="button"
            data-action="policy-validate"
            :disabled="policyBusy"
            @click="policyAction('validate')"
          >
            预检
          </button>
          <button
            v-if="policy && !policy.enabled"
            type="button"
            data-action="policy-enable"
            :disabled="policyBusy || policy.latest_number == null"
            @click="policyAction('enable')"
          >
            启用
          </button>
          <button
            v-if="policy && policy.enabled"
            type="button"
            data-action="policy-disable"
            :disabled="policyBusy"
            @click="policyAction('disable')"
          >
            停用
          </button>
        </div>
        <ul
          v-if="policy && policy.issues && policy.issues.length"
          data-field="policy-issues"
        >
          <li
            v-for="issue in policy.issues"
            :key="issue"
          >
            {{ issue }}
          </li>
        </ul>
        <p
          v-if="policyNotice"
          role="status"
          data-field="policy-notice"
        >
          {{ policyNotice }}
        </p>
      </section>
      <div v-if="report">
        <p
          v-for="(values,level) in report.routes"
          :key="level"
        >
          {{ level }} · {{ values.join(' + ') }}
        </p>
        <p>草稿版本 {{ report.version }} · {{ report.current ? "与当前配置一致" : "尚未保存当前配置" }}</p>
        <button
          type="button"
          :disabled="busy || report.current"
          @click="draft"
        >
          保存策略草稿
        </button>
        <h2>预检问题</h2>
        <ul>
          <li
            v-for="issue in report.issues"
            :key="issue"
          >
            {{ issue }}
          </li>
        </ul>
      </div>
    </template>
    <form
      v-else
      autocomplete="off"
      @submit.prevent="save"
    >
      <fieldset :disabled="busy">
        <template v-if="mode==='settings-channels'">
          <label>渠道<select v-model="kind"><option
            v-for="k in kinds"
            :key="k"
          >{{ k }}</option></select></label>
          <label>凭证引用<input
            v-model="credential"
            required
          ></label>
          <label>端点引用<input
            v-model="endpoint"
            required
          ></label>
          <label>测试联系人 ID<input
            v-model="testContact"
            data-field="test-contact"
            name="test-contact"
            placeholder="用户 UUID…"
          ></label>
          <button
            type="button"
            data-action="test-send"
            :disabled="busy||!testContact.trim()"
            @click="sendTest"
          >
            测试发送
          </button>
          <p
            v-if="testResult"
            role="status"
            data-field="test-result"
          >
            测试任务已创建：{{ testResult }}
          </p>
        </template>
        <template v-else>
          <div v-if="contacts">
            <button
              v-for="item in contacts.items"
              :key="item.user_id"
              type="button"
              @click="edit(item)"
            >
              {{ item.user_id }} · {{ item.enabled?'启用':'停用' }}
            </button>
            <button
              type="button"
              @click="edit()"
            >
              新增联系人
            </button>
            <button
              type="button"
              :disabled="page===1"
              @click="page--;load()"
            >
              上一页
            </button>
            <button
              type="button"
              :disabled="page*contacts.page_size>=contacts.total"
              @click="page++;load()"
            >
              下一页
            </button>
          </div>
          <label>用户 ID<input
            v-model="user"
            required
            :readonly="epoch>0"
          ></label>
          <label
            v-for="role in roles"
            :key="role"
          ><input
            v-model="selected"
            type="checkbox"
            :value="role"
          >{{ role }}</label>
          <label
            v-for="k in kinds"
            :key="k"
          >{{ k }} 引用<input v-model="refs[k]"></label>
        </template>
        <label><input
          v-model="enabled"
          type="checkbox"
        >启用配置</label>
        <button type="submit">
          保存配置（当前版本 {{ epoch }}）
        </button>
      </fieldset>
    </form>
  </section>
  <ConfirmDialog />
</template>
<style scoped>
fieldset { padding:0; border:0; }
form { margin-top: 1rem; }
label { max-width: 32rem; }
label { margin:.7rem 0; }
</style>
