<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { useRoute } from "vue-router";
import WindowsPanel from "./WindowsPanel.vue";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import { useSessionStore } from "../../stores/session";

type Schema = components["schemas"];
type Channel = Schema["ChannelInfo"];
type Contact = Schema["ContactInfo"];
const kinds = ["WECOM","SMS","EMAIL"] as const;
const roles = ["FIRST_ONCALL","SECOND_OWNER","MANAGER","APP_OWNER"] as const;
const api = inject(apiClientKey, null);
const session = useSessionStore();
const route = useRoute();
const mode = computed(() => route.name);
const scopes = computed(() => {
  const user = session.snapshot;
  if (user.status !== "authenticated") return [];
  const code = mode.value === "settings-oncall" ? "contact.manage" : "policy.manage";
  return user.grants.filter(g=>g.permission===code).map(g=>g.scope);
});
const scope=ref("");
const page=ref(1);
const contacts=ref<Schema["ContactsPage"]|null>(null);
const channels=ref<readonly Channel[]>([]);
const report=ref<Schema["CheckResult"]|null>(null);
const busy=ref(false);
const error=ref("");
const success=ref("");
const kind=ref<Channel["kind"]>("SMS");
const user=ref("");
const credential=ref("");
const endpoint=ref("");
const enabled=ref(false);
const epoch=ref(0);
const selected=ref<Contact["roles"][number][]>([]);
const refs=ref<Record<string,string>>({});
let sequence=0;
function edit(contact?:Contact){
  user.value=contact?.user_id??"";
  selected.value=[...contact?.roles??[]];
  refs.value={...contact?.endpoint_refs};
  epoch.value=contact?.config_epoch??0;
  enabled.value=contact?.enabled??false;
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
  scope.value=scopes.value[0]??"";
  page.value=1;
  success.value="";
  void load();
},{immediate:true});
watch(kind,selectChannel);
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
        v-for="id in scopes"
        :key="id"
        :value="id"
      >
        {{ id }}
      </option>
    </select>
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
</template>
<style scoped>
fieldset { padding:1rem; margin-top:1rem; }
label { display:flex; gap:.5rem; margin:.7rem 0; align-items:center; }
input:not([type=checkbox]) { width:min(28rem,75%); }
</style>
