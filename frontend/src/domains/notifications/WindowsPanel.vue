<script setup lang="ts">
import { computed, inject, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useUnsavedGuard } from "../../composables/useUnsavedGuard";
import { useSessionStore } from "../../stores/session";
import { formatDateTime } from "../../lib/format";

type Schema = components["schemas"];
type WindowInfo = Schema["WindowInfo"];
const props = defineProps<{ scope: string }>();
const api = inject(apiClientKey, null);
const session = useSessionStore();
const confirm = useConfirm();
const allowed = computed(() => session.snapshot.status === "authenticated" &&
  session.snapshot.grants.some(g => g.permission === "alert.read" && g.scope === props.scope));
const start = ref("");
const end = ref("");
const resource = ref("");
const severity = ref<Schema["WindowMatchers"]["severity"] | "">("");
const all = ref(false);
const selected = ref<WindowInfo|null>(null);
const page = ref(1);
const route = useRoute();
const requestedWindowPage = Number(route?.query.window_page);
if (Number.isInteger(requestedWindowPage) && requestedWindowPage > 1) page.value = requestedWindowPage;
useQueryWriteback({ window_page: page });
const list = ref<Schema["WindowsPage"] | null>(null);
const busy = ref(false);
const error = ref("");
const event = ref("");
const report = ref<Schema["StagePreview"] | null>(null);
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const valid = computed(() => (new Date(end.value) > new Date(start.value) ||
  (selected.value && local(selected.value.starts_at)===start.value && local(selected.value.ends_at)===end.value)) &&
  Boolean(all.value || severity.value || resource.value.trim()));
const validId = computed(() => /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(event.value.trim()));
let previous = "";
let key = "";

function local(input: string) {
  const date = new Date(input);
  return new Date(date.valueOf()-date.getTimezoneOffset()*60000).toISOString().slice(0,23);
}
// 窗口表单快照：与当前输入不一致即视为有未保存修改
const formSnapshot = ref("");
function formStateJson() {
  return JSON.stringify([start.value, end.value, severity.value, resource.value, all.value]);
}
const formDirty = computed(() => formSnapshot.value !== "" && formSnapshot.value !== formStateJson());
useUnsavedGuard(formDirty);
function edit(item: WindowInfo | null) {
  selected.value = item;
  start.value = item ? local(item.starts_at) : "";
  end.value = item ? local(item.ends_at) : "";
  severity.value = item?.matchers.severity ?? "";
  resource.value = item?.matchers.resource_id ?? "";
  all.value = item?.matchers.all_scope ?? false;
  formSnapshot.value = formStateJson();
}
async function run(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  report.value = null;
  try {
    await fn();
  } catch {
    list.value = null;
    error.value = "请求失败，请核对业务范围、权限和版本后重试。";
  } finally {
    busy.value = false;
  }
}
async function load(number: number) {
  if (!api) return;
  const params = new URLSearchParams({scope_id:props.scope,page:String(number)});
  list.value = await api.request<Schema["WindowsPage"]>("/api/v1/notification-windows?"+params);
  page.value = number;
}
function submit() {
  if (!valid.value || !api) return;
  const item = selected.value;
  const changes = {
    starts_at:item && local(item.starts_at)===start.value ? item.starts_at : new Date(start.value).toISOString(),
    ends_at:item && local(item.ends_at)===end.value ? item.ends_at : new Date(end.value).toISOString(),
    matchers:{all_scope:all.value,resource_id:all.value?null:resource.value.trim()||null,
      severity:all.value?null:severity.value||null},
  };
  void run(async () => {
    if (item) {
      await api.request("/api/v1/notification-windows/"+item.id, {
        method:"PATCH",headers:{"If-Match":String(item.version)},body:changes,
      });
    } else {
      const body = {...changes,scope_id:props.scope,enabled:true};
      const digest = JSON.stringify(body);
      if (previous !== digest) {
        key = Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
        previous = digest;
      }
      await api.request("/api/v1/notification-windows",{method:"POST",body,idempotencyKey:key});
      previous = "";
    }
    edit(null);
    await load(1);
  });
}
async function toggle(item:WindowInfo) {
  if (!api) return;
  // 停用/启用立即改变通知静默效果，须二次确认
  const values = await confirm.ask({
    title: item.enabled ? "停用静默窗口" : "启用静默窗口",
    message: item.enabled
      ? "停用后窗口立即失效，期间匹配的告警将正常发送通知。"
      : "启用后窗口立即生效，匹配的告警通知将被静默降级。",
    confirmLabel: item.enabled ? "停用" : "启用",
    danger: !item.enabled,
  });
  if (!values) return;
  void run(async () => {
    await api.request("/api/v1/notification-windows/"+item.id, {
      method:"PATCH",headers:{"If-Match":String(item.version)},body:{enabled:!item.enabled},
    });
    edit(null);
    await load(page.value);
  });
}
function preview(){
  if (!api || !validId.value) return;
  void run(async () => {
    report.value = await api.request<Schema["StagePreview"]>(
      "/api/v1/alerts/"+event.value.trim()+"/notification-preview?scope_id="+props.scope,
      {method:"POST"});
  });
}
onMounted(() => run(() => load(page.value)));
</script>
<template>
  <section>
    <h2>通知静默窗口</h2>
    <p>仅供阶段预演，不更改告警或 Alertmanager。时间按 {{ timezone }} 显示。</p>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <fieldset :disabled="busy">
      <legend>{{ selected ? '编辑窗口' : '新建窗口' }}</legend>
      <label>开始<input
        v-model="start"
        type="datetime-local"
        step="0.001"
      ></label>
      <label>结束<input
        v-model="end"
        type="datetime-local"
        step="0.001"
      ></label>
      <label>级别<select
        v-model="severity"
        :disabled="all"
      >
        <option value="">不限</option>
        <option
          v-for="level in ['P1','P2','P3','P4']"
          :key="level"
        >{{ level }}</option>
      </select></label>
      <label>资源 ID<input
        v-model="resource"
        :disabled="all"
        placeholder="可选…"
      ></label>
      <label><input
        v-model="all"
        type="checkbox"
      >确认覆盖整个业务域</label>
      <button
        type="button"
        data-action="create-window"
        :disabled="busy"
        @click="submit"
      >
        {{ selected ? '保存修改' : '新建窗口' }}
      </button>
      <button
        type="button"
        @click="edit(null)"
      >
        清空
      </button>
    </fieldset>
    <button
      type="button"
      :disabled="busy"
      @click="run(()=>load(1))"
    >
      刷新窗口
    </button>
    <template v-if="list">
      <p v-if="!list.items.length">
        当前业务域暂无窗口
      </p>
      <article
        v-for="item in list.items"
        :key="item.id"
      >
        {{ formatDateTime(item.starts_at) }} 至 {{ formatDateTime(item.ends_at) }}
        · {{ item.matchers.all_scope?'全域':item.matchers.severity }} {{ item.matchers.resource_id }}
        · {{ item.enabled?'已启用':'已停用' }}
        <button
          type="button"
          :disabled="busy"
          data-action="edit-window"
          @click="edit(item)"
        >
          编辑
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="toggle(item)"
        >
          {{ item.enabled?'停用':'启用' }}
        </button>
      </article>
      <button
        type="button"
        :disabled="busy || page<=1"
        @click="run(()=>load(page-1))"
      >
        上页
      </button>
      <button
        type="button"
        :disabled="busy || page*list.page_size>=list.total"
        @click="run(()=>load(page+1))"
      >
        下页
      </button>
    </template>
    <template v-if="allowed">
      <h2>通知阶段预演</h2>
      <label>事件 ID<input
        v-model="event"
        data-field="preview-event"
        name="preview-event"
        :disabled="busy"
        @input="report=null"
      ></label>
      <button
        type="button"
        data-action="preview-stages"
        :disabled="busy || !validId"
        @click="preview"
      >
        预演
      </button>
      <template v-if="report">
        <p
          role="status"
        >
          {{ report.muted?'当前静默降级':'当前未静默' }} · 本次符合条件 {{ report.eligible.join('、') || '无' }}
        </p>
        <p v-if="report.gaps">
          存在未观察到的历史区间，不补发通知。
        </p>
        <h3>首次预演记录（最近 100 条）</h3>
        <article
          v-for="item in report.stages"
          :key="item.stage+item.interval_key"
        >
          {{ item.stage }} · 到期 {{ formatDateTime(item.due_at) }} · {{ item.channels.join(' + ') }}
          {{ item.muted?'静默降级':'' }}
        </article>
      </template>
    </template>
    <ConfirmDialog />
  </section>
</template>
<style scoped>
fieldset { display:flex; gap:1rem; flex-wrap:wrap; align-items:center; padding:1rem; }
label { max-width:100%; }
article { padding:.7rem; border-bottom:1px solid #dce3ef; }
</style>
