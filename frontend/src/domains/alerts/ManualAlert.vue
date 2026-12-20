<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import DetailDrawer from "../../components/DetailDrawer.vue";
import { useSessionStore } from "../../stores/session";
import { scopeLabelById } from "../../lib/scopes";

type Target = components["schemas"]["ManualTarget"];
type Manual = components["schemas"]["ManualInput"];
const api = inject(apiClientKey, null);
const session = useSessionStore();
const emit = defineEmits<{ created: [id: string] }>();
const allowed = computed(() => {
  const user = session.snapshot;
  return user.status === "authenticated" && user.grants.some(g =>
    g.permission === "alert.manual" && user.grants.some(r =>
      r.scope === g.scope && r.permission === "alert.read"));
});
// 目标旁的业务范围以名称展示；目录缺失（旧响应）回退原 ID
function scopeLabel(scopeId: string): string {
  const user = session.snapshot;
  if (user.status !== "authenticated") return scopeId;
  return scopeLabelById(user.businessScopes, scopeId) ?? scopeId;
}
const open = ref(false);
const busy = ref(false);
function closeManual(): void {
  open.value = false;
}
const error = ref("");
const title = ref("");
const description = ref("");
const severity = ref<Manual["severity"]>("P2");
const search = ref("");
const options = ref<Target[]>([]);
const page = ref(1);
const selected = ref<Target[]>([]);
const nodeCount = computed(() => selected.value.filter(t => t.kind === "node").length);
const valid = computed(() => title.value.trim() && selected.value.length > 0);
let lastRequest = "";
let key = "";

const route = useRoute();
const router = useRouter();
watch(() => route.query.manual, (manual) => {
  if (manual === "1" && allowed.value) {
    void load(1);
    void router.replace({query: {...route.query, manual: undefined}});
  }
}, {immediate: true});

async function load(next: number) {
  if (!api || busy.value) return;
  busy.value = true;
  open.value = true;
  error.value = "";
  try {
    const params = new URLSearchParams({ search: search.value, page: String(next) });
    options.value = await api.request<Target[]>("/api/v1/alerts/manual/targets?" + params);
    page.value = next;
  } catch {
    error.value = "关联目标加载失败，请重新查询。";
  } finally {
    busy.value = false;
  }
}

function contains(target: Target) {
  return selected.value.some(t => t.id === target.id && t.kind === target.kind);
}

function toggle(target: Target) {
  if (contains(target)) {
    selected.value = selected.value.filter(t => t.kind !== target.kind || t.id !== target.id);
  } else {
    if (target.kind === "resource") selected.value = selected.value.filter(t => t.kind !== "resource");
    selected.value.push(target);
  }
}

async function register() {
  if (!api || !valid.value || busy.value) return;
  const body: Manual = {
    title: title.value.trim(), severity: severity.value,
    description: description.value.trim() || null,
    resource_id: selected.value.find(t => t.kind === "resource")?.id ?? null,
    node_ids: selected.value.filter(t => t.kind === "node").map(t => t.id).sort(),
  };
  busy.value = true;
  error.value = "";
  try {
    const payload = JSON.stringify(body);
    if (lastRequest !== payload) {
      key = Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
      lastRequest = payload;
    }
    const event = await api.request<components["schemas"]["AlertEventDetail"]>(
      "/api/v1/alerts/manual", { method: "POST", body, idempotencyKey: key });
    closeManual();
    emit("created", event.id);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "登记失败，请重试。";
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section v-if="allowed">
    <button
      type="button"
      data-action="manual"
      :disabled="busy"
      :aria-expanded="open"
      @click="open ? (open = false) : load(1)"
    >
      {{ open ? "收起登记" : "人工登记告警" }}
    </button>
    <DetailDrawer
      :open="open"
      @close="closeManual"
    >
      <form
        v-if="open"
        data-manual
        @submit.prevent="register"
      >
        <div class="cardhead">
          <h2>人工登记告警</h2>
          <button
            type="button"
            data-action="close-manual"
            :disabled="busy"
            @click="closeManual"
          >
            关闭
          </button>
        </div>
        <fieldset :disabled="busy">
          <legend class="visually-hidden">
            人工告警
          </legend>
          <label>标题 <input
            v-model="title"
            required
            maxlength="256"
            data-field="manual-title"
            name="manual-title"
          ></label>
          <label>级别 <select v-model="severity">
            <option
              v-for="level in ['P1','P2','P3','P4']"
              :key="level"
            >{{ level }}</option>
          </select></label>
          <label>描述 <textarea
            v-model="description"
            maxlength="4096"
          /></label>
          <p>至少选择一个资源或节点，所有目标须属于同一业务域，最多选择 100 个节点。</p>
          <div class="filters target-controls">
            <input
              v-model="search"
              aria-label="目标名称"
              name="target-search"
              autocomplete="off"
              maxlength="128"
              @keydown.enter.prevent="load(1)"
            >
            <button
              type="button"
              @click="load(1)"
            >
              查询
            </button>
            <div class="target-pages">
              <button
                type="button"
                :disabled="page === 1"
                @click="load(page-1)"
              >
                上一页
              </button>
              <button
                type="button"
                :disabled="options.length < 100"
                @click="load(page+1)"
              >
                下一页
              </button>
            </div>
          </div>
          <p v-if="!busy && !options.length">
            没有可选目标
          </p>
          <div class="targets">
            <label
              v-for="target in options"
              :key="target.kind+target.id"
            >
              <input
                type="checkbox"
                :data-field="'manual-'+target.kind"
                :name="'manual-'+target.kind"
                :checked="contains(target)"
                :disabled="(!!selected.length && selected[0]?.scope_id !== target.scope_id) || (target.kind === 'node' && nodeCount >= 100 && !contains(target))"
                @change="toggle(target)"
              >
              {{ target.kind === 'node' ? '节点' : '资源' }} · {{ target.name }}（{{ scopeLabel(target.scope_id) }}）
            </label>
          </div>
          <button
            v-for="item in selected"
            :key="item.kind+item.id"
            type="button"
            @click="toggle(item)"
          >
            移除 {{ item.name }}
          </button>
          <p
            v-if="error"
            role="alert"
          >
            {{ error }}
          </p>
          <button
            type="submit"
            data-action="register"
            :disabled="busy"
          >
            提交登记
          </button>
        </fieldset>
      </form>
    </DetailDrawer>
  </section>
</template>

<style scoped>
fieldset { padding: 0; border: 0; }
label { margin-bottom: .75rem; }
.target-controls input { flex: 1 1 150px; }
.target-pages { display: flex; gap: 8px; margin-left: auto; }
.targets { display: grid; max-height: 16rem; overflow: auto; margin-block: .6rem; }
</style>
