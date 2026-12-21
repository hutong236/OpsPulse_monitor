<script setup lang="ts">
import { computed, inject, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useUnsavedGuard } from "../../composables/useUnsavedGuard";
import { useSessionStore } from "../../stores/session";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type RulePage = components["schemas"]["RulePage"];
type Rule = components["schemas"]["RuleModel"];
type RulePreview = components["schemas"]["RulePreviewModel"];
type VersionPage = components["schemas"]["RuleVersionPage"];
type RuleVersion = components["schemas"]["RuleVersionModel"];
type RuleDiff = components["schemas"]["RuleDiffModel"];
type Release = components["schemas"]["ReleaseModel"];
type ReleasePage = components["schemas"]["ReleasePage"];

const api = inject(apiClientKey, null);
const session = useSessionStore();
const confirm = useConfirm();
const items = ref<Rule[]>([]);
const total = ref(0);
const page = ref(1);
const route = useRoute();
const requestedPage = Number(route.query.page);
if (Number.isInteger(requestedPage) && requestedPage > 1) page.value = requestedPage;
useQueryWriteback({ page });
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const selectedId = ref("");
const matchVersion = ref(0);
const versions = ref<RuleVersion[]>([]);
const preview = ref<RulePreview | null>(null);
const diffText = ref("");
const leftVersion = ref("");
const rightVersion = ref("");

const scopeId = ref("");
const name = ref("");
const mode = ref<"THRESHOLD" | "PROMQL" | "COMPOUND">("THRESHOLD");
const conditions = ref<{ metric: string; operator: string; threshold: string }[]>([
  { metric: "cpu", operator: ">", threshold: "90" },
  { metric: "memory", operator: ">", threshold: "85" },
]);
const metric = ref("cpu");
const operator = ref(">");
const threshold = ref("90");
const expr = ref("");
const forSeconds = ref(60);
const severity = ref<"P1" | "P2" | "P3" | "P4">("P2");
const enabled = ref(true);
const promIds = ref("");
const resourceIds = ref("");
const labels = ref<Record<string, string>>({});
const annotations = ref<Record<string, string>>({});

const canManage = computed(() => hasPermission("rule.manage"));
const canPromql = computed(() => hasPermission("rule.promql"));
const canRelease = computed(() => hasPermission("release.manage"));
const release = ref<Release | null>(null);
const rollbackVersion = ref("");
const busy = ref(false);

// 新建草稿的业务范围候选：rule.manage 授权范围，按名称展示；编辑态锁定不可改
const ruleScopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(session.snapshot.grants, session.snapshot.businessScopes, [
    "rule.manage",
  ]);
});

// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () => session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);

function hasPermission(permission: string): boolean {
  if (session.snapshot.status !== "authenticated") return false;
  return session.snapshot.grants.some((grant) => grant.permission === permission);
}

function changePage(next: number): void {
  page.value = Math.max(1, next);
  void load();
}

onMounted(() => {
  void load();
});

async function load(): Promise<void> {
  if (!api) return;
  try {
    const body = await api.request<RulePage>(
      `/api/v1/rules?page=${page.value}&page_size=20`,
    );
    items.value = [...body.items];
    total.value = body.total;
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

function splitIds(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item !== "");
}

function fieldBody(): Record<string, unknown> {
  const body: Record<string, unknown> = {
    name: name.value,
    target_prom_ids: splitIds(promIds.value),
    resource_ids: splitIds(resourceIds.value),
    mode: mode.value,
    for_seconds: Number(forSeconds.value),
    severity: severity.value,
    enabled: enabled.value,
    labels: { ...labels.value },
    annotations: { ...annotations.value },
  };
  if (mode.value === "THRESHOLD") {
    body.metric = metric.value;
    body.operator = operator.value;
    body.threshold = threshold.value;
  } else if (mode.value === "COMPOUND") {
    body.conditions = conditions.value.map((item) => ({ ...item }));
  } else {
    body.expr = expr.value;
  }
  return body;
}

function previewBody(): Record<string, unknown> {
  const body = fieldBody();
  body.scope_id = scopeId.value;
  if (selectedId.value) body.rule_id = selectedId.value;
  return body;
}

// 编辑器状态快照：与当前表单不一致即视为有未保存修改
function editorStateJson(): string {
  return JSON.stringify([
    scopeId.value, name.value, mode.value, metric.value, operator.value, threshold.value,
    expr.value, conditions.value, forSeconds.value, severity.value, enabled.value,
    promIds.value, resourceIds.value, labels.value, annotations.value,
  ]);
}
const editorSnapshot = ref("");
const editorDirty = computed(() => editorSnapshot.value !== "" && editorSnapshot.value !== editorStateJson());
useUnsavedGuard(editorDirty);

async function selectRule(rule: Rule): Promise<void> {
  selectedId.value = rule.id;
  matchVersion.value = rule.version;
  scopeId.value = rule.scope_id;
  name.value = rule.name;
  mode.value = rule.mode;
  metric.value = rule.metric ?? "cpu";
  operator.value = rule.operator ?? ">";
  threshold.value = rule.threshold ?? "";
  expr.value = rule.mode === "PROMQL" ? rule.expr : "";
  conditions.value =
    rule.mode === "COMPOUND" && rule.conditions && rule.conditions.length
      ? rule.conditions.map((item) => ({ ...item }))
      : [
          { metric: "cpu", operator: ">", threshold: "90" },
          { metric: "memory", operator: ">", threshold: "85" },
        ];
  forSeconds.value = rule.for_seconds;
  severity.value = rule.severity;
  enabled.value = rule.enabled;
  promIds.value = rule.target_prom_ids.join(",");
  resourceIds.value = rule.resource_ids.join(",");
  labels.value = { ...rule.labels };
  annotations.value = { ...rule.annotations };
  editorSnapshot.value = editorStateJson();
  preview.value = null;
  diffText.value = "";
  if (!api) return;
  try {
    const page = await api.request<VersionPage>(`/api/v1/rules/${rule.id}/versions?page=1&page_size=20`);
    versions.value = [...page.items];
    leftVersion.value = page.items[1]?.id ?? page.items[0]?.id ?? "";
    rightVersion.value = page.items[0]?.id ?? "";
    rollbackVersion.value = page.items[1]?.id ?? "";
    if (canRelease.value) {
      const releases = await api.request<ReleasePage>(
        `/api/v1/rules/${rule.id}/releases?page=1&page_size=5`,
      );
      release.value = releases.items[0] ?? null;
    }
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  }
}

async function save(): Promise<void> {
  if (!api || busy.value) return;
  busy.value = true;
  try {
    let savedId = selectedId.value;
    if (selectedId.value) {
      const saved = await api.request<Rule>(`/api/v1/rules/${selectedId.value}`, {
        method: "PATCH",
        csrfToken: session.csrfToken(),
        headers: { "If-Match": String(matchVersion.value) },
        body: fieldBody(),
      });
      savedId = saved.id;
      matchVersion.value = saved.version;
    } else {
      const saved = await api.request<Rule>("/api/v1/rules", {
        method: "POST",
        csrfToken: session.csrfToken(),
        body: { ...fieldBody(), scope_id: scopeId.value },
      });
      savedId = saved.id;
      matchVersion.value = saved.version;
    }
    failure.value = null;
    await load();
    const fresh = items.value.find((item) => item.id === savedId);
    if (fresh) {
      await selectRule(fresh);
    }
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  } finally {
    busy.value = false;
  }
}

async function runPreview(): Promise<void> {
  if (!api || busy.value) return;
  busy.value = true;
  try {
    preview.value = await api.request<RulePreview>("/api/v1/rules/preview", {
      method: "POST",
      csrfToken: session.csrfToken(),
      body: previewBody(),
    });
    failure.value = null;
  } catch (error) {
    preview.value = null;
    failure.value = error instanceof ApiError ? error : null;
  } finally {
    busy.value = false;
  }
}

function showFailure(error: unknown): void {
  failure.value = error instanceof ApiError ? error : null;
  const releaseId = failure.value?.details.release_id;
  if (typeof releaseId === "string") {
    void loadRelease(releaseId);
  }
}

async function loadRelease(releaseId: string): Promise<void> {
  if (!api) return;
  release.value = await api.request<Release>(`/api/v1/releases/${releaseId}`);
}

async function refreshMatch(ruleId: string): Promise<void> {
  await load();
  const fresh = items.value.find((item) => item.id === ruleId);
  if (fresh) matchVersion.value = fresh.version;
}

async function publishRule(): Promise<void> {
  if (!api || !selectedId.value || busy.value) return;
  const current = items.value.find((item) => item.id === selectedId.value);
  if (!current) return;
  const values = await confirm.ask({
    title: "发布规则",
    message: `将发布「${current.name}」的草稿版本并下发到目标 Prometheus，发布经过外部栅栏、reload 与逐目标核验。`,
    confirmLabel: "发布",
    danger: true,
  });
  if (!values) return;
  busy.value = true;
  try {
    release.value = await api.request<Release>(`/api/v1/rules/${current.id}/publish`, {
      method: "POST",
      csrfToken: session.csrfToken(),
      headers: { "If-Match": String(matchVersion.value) },
      body: {
        version_id: current.draft_version_id,
        preview_hash: current.preview_hash,
      },
    });
    failure.value = null;
    await load();
    const fresh = items.value.find((item) => item.id === current.id);
    if (fresh) await selectRule(fresh);
  } catch (error) {
    showFailure(error);
    await refreshMatch(current.id);
  } finally {
    busy.value = false;
  }
}

async function rollbackRule(): Promise<void> {
  if (!api || !selectedId.value || !rollbackVersion.value || busy.value) return;
  const values = await confirm.ask({
    title: "回滚规则",
    message: "将把已生效版本切换为所选历史版本，并逐目标核验。",
    confirmLabel: "回滚",
    danger: true,
  });
  if (!values) return;
  busy.value = true;
  try {
    release.value = await api.request<Release>(`/api/v1/rules/${selectedId.value}/rollback`, {
      method: "POST",
      csrfToken: session.csrfToken(),
      headers: { "If-Match": String(matchVersion.value) },
      body: { version_id: rollbackVersion.value },
    });
    failure.value = null;
    await load();
    const fresh = items.value.find((item) => item.id === selectedId.value);
    if (fresh) await selectRule(fresh);
  } catch (error) {
    showFailure(error);
    await refreshMatch(selectedId.value);
  } finally {
    busy.value = false;
  }
}

async function reconcileRelease(): Promise<void> {
  if (!api || !release.value || busy.value) return;
  const values = await confirm.ask({
    title: "对账 UNKNOWN 目标",
    message: "将对 UNKNOWN 状态的目标重新核验外部实际状态。",
    confirmLabel: "对账",
  });
  if (!values) return;
  busy.value = true;
  try {
    release.value = await api.request<Release>(`/api/v1/releases/${release.value.id}/reconcile`, {
      method: "POST",
      csrfToken: session.csrfToken(),
      body: {},
    });
    failure.value = null;
  } catch (error) {
    showFailure(error);
  } finally {
    busy.value = false;
  }
}

async function compare(): Promise<void> {
  if (!api || busy.value || !selectedId.value || !leftVersion.value || !rightVersion.value) return;
  busy.value = true;
  try {
    const params = new URLSearchParams({ left: leftVersion.value, right: rightVersion.value });
    const body = await api.request<RuleDiff>(
      `/api/v1/rules/${selectedId.value}/diff?${params.toString()}`,
    );
    diffText.value = body.changes
      .map((change) => `${change.field}: ${change.left ?? "空"} -> ${change.right ?? "空"}`)
      .join("\n");
    failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section>
    <h1>规则草稿</h1>
    <p>保存只产生新版本。已生效版本不会在这里改变。预览不会发布规则。</p>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <EmptyState
      v-if="loaded && items.length === 0"
      title="没有规则"
      description="当前范围没有可显示的规则草稿"
    />
    <div class="tablewrap">
      <table v-if="items.length > 0">
        <thead>
          <tr>
            <th>名称</th>
            <th>alertname</th>
            <th>级别</th>
            <th>持续</th>
            <th>草稿启停</th>
            <th>版本</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="rule in items"
            :key="rule.id"
            :data-rule="rule.id"
          >
            <td>
              <button
                type="button"
                :data-action="`open-${rule.id}`"
                @click="selectRule(rule)"
              >
                {{ rule.name }}
              </button>
            </td>
            <td>{{ rule.stable_alertname }}</td>
            <td>{{ rule.severity }}</td>
            <td>{{ rule.for_seconds }} 秒</td>
            <td>{{ rule.enabled ? "启用" : "停用" }}</td>
            <td>{{ rule.latest_version }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <PaginationBar
      :page="page"
      :page-size="20"
      :total="total"
      name-prefix="rules"
      @prev="changePage(page - 1)"
      @next="changePage(page + 1)"
    >
      <span data-field="page-total">共 {{ total }} 条，第 {{ page }} 页</span>
    </PaginationBar>
    <form
      v-if="canManage"
      data-form="rule-editor"
      autocomplete="off"
      @submit.prevent="save"
    >
      <h2>{{ selectedId ? "编辑草稿" : "新建草稿" }}</h2>
      <p
        v-if="directoryMissing"
        role="alert"
        data-field="scope-directory-missing"
      >
        {{ SCOPE_DIRECTORY_MISSING_HINT }}
      </p>
      <label>
        业务范围
        <select
          v-model="scopeId"
          data-field="scope-id"
          name="scope-id"
          required
          :disabled="!!selectedId"
        >
          <option
            value=""
            disabled
          >
            请选择业务范围
          </option>
          <option
            v-for="choice in ruleScopeChoices"
            :key="choice.id"
            :value="choice.id"
          >
            {{ choice.label }}
          </option>
        </select>
      </label>
      <label>
        名称
        <input
          v-model="name"
          data-field="name"
          name="name"
          required
        >
      </label>
      <label>
        模式
        <select
          v-model="mode"
          data-field="mode"
          name="mode"
        >
          <option value="THRESHOLD">
            阈值模板
          </option>
          <option
            value="PROMQL"
            :disabled="!canPromql"
          >
            高级 PromQL
          </option>
          <option value="COMPOUND">
            组合条件
          </option>
        </select>
      </label>
      <p
        v-if="!canPromql"
        data-field="promql-gate"
      >
        高级 PromQL 需要单独授权
      </p>
      <template v-if="mode === 'THRESHOLD'">
        <label>
          指标
          <select
            v-model="metric"
            data-field="metric"
            name="metric"
          >
            <option value="cpu">
              CPU
            </option>
            <option value="memory">
              内存
            </option>
          </select>
        </label>
        <label>
          比较符
          <select
            v-model="operator"
            data-field="operator"
            name="operator"
          >
            <option value=">">
              &gt;
            </option>
            <option value=">=">
              &gt;=
            </option>
            <option value="<">
              &lt;
            </option>
            <option value="<=">
              &lt;=
            </option>
            <option value="==">
              ==
            </option>
          </select>
        </label>
        <label>
          阈值（百分比）
          <input
            v-model="threshold"
            data-field="threshold"
            name="threshold"
            inputmode="decimal"
          >
        </label>
      </template>
      <template v-if="mode === 'COMPOUND'">
        <p data-field="compound-hint">
          组合条件按同一资源（instance）取 AND；2–4 个子句。动态基线属 V1.1，暂未提供。
        </p>
        <div
          v-for="(item, index) in conditions"
          :key="index"
          :data-compound="index"
        >
          <label>
            指标
            <select
              v-model="item.metric"
              :data-field="`compound-metric-${index}`"
            >
              <option value="cpu">
                CPU
              </option>
              <option value="memory">
                内存
              </option>
            </select>
          </label>
          <label>
            比较符
            <select
              v-model="item.operator"
              :data-field="`compound-operator-${index}`"
            >
              <option value=">">
                &gt;
              </option>
              <option value=">=">
                &ge;
              </option>
              <option value="<">
                &lt;
              </option>
              <option value="<=">
                &le;
              </option>
              <option value="==">
                =
              </option>
            </select>
          </label>
          <label>
            阈值
            <input
              v-model="item.threshold"
              :data-field="`compound-threshold-${index}`"
              required
            >
          </label>
          <button
            v-if="conditions.length > 2"
            type="button"
            :data-action="`remove-condition-${index}`"
            @click="conditions.splice(index, 1)"
          >
            移除
          </button>
        </div>
        <button
          v-if="conditions.length < 4"
          type="button"
          data-action="add-condition"
          @click="conditions.push({ metric: 'cpu', operator: '>', threshold: '90' })"
        >
          添加条件
        </button>
      </template>
      <label v-else>
        PromQL
        <textarea
          v-model="expr"
          data-field="expr"
          name="expr"
          :disabled="!canPromql"
          rows="4"
        />
      </label>
      <label>
        级别
        <select
          v-model="severity"
          data-field="severity"
          name="severity"
        >
          <option value="P1">
            P1
          </option>
          <option value="P2">
            P2
          </option>
          <option value="P3">
            P3
          </option>
          <option value="P4">
            P4
          </option>
        </select>
      </label>
      <label>
        for 秒
        <input
          v-model.number="forSeconds"
          data-field="for-seconds"
          name="for-seconds"
          type="number"
          min="0"
          max="86400"
        >
      </label>
      <label>
        Prometheus
        <input
          v-model="promIds"
          data-field="prom-ids"
          name="prom-ids"
        >
      </label>
      <label>
        资源
        <input
          v-model="resourceIds"
          data-field="resource-ids"
          name="resource-ids"
        >
      </label>
      <label>
        草稿启用
        <input
          v-model="enabled"
          data-field="enabled"
          name="enabled"
          type="checkbox"
        >
      </label>
      <button
        type="submit"
        data-action="save-rule"
        :disabled="busy"
      >
        保存草稿
      </button>
      <button
        type="button"
        data-action="preview-rule"
        :disabled="busy"
        @click="runPreview"
      >
        预览
      </button>
    </form>
    <section
      v-if="preview"
      data-panel="preview"
    >
      <h2>预览</h2>
      <p
        role="status"
        data-field="sample-state"
      >
        {{ preview.sample_state }}
      </p>
      <p data-field="preview-hash">
        {{ preview.preview_hash }}
      </p>
      <p data-field="canonical-expr">
        {{ preview.canonical_expr }}
      </p>
      <p
        v-if="preview.sample_state === 'NO_DATA'"
        data-field="no-data"
      >
        无样本。Prometheus 没有返回样本，这不是正常值。
      </p>
      <ul>
        <li
          v-for="(sample, index) in preview.samples"
          :key="`${sample.prom_id}-${index}`"
          data-field="sample"
        >
          {{ sample.value }}
        </li>
      </ul>
    </section>
    <section v-if="versions.length > 0">
      <h2>版本</h2>
      <ul data-field="versions">
        <li
          v-for="version in versions"
          :key="version.id"
        >
          {{ version.number }} {{ version.expr }}
        </li>
      </ul>
      <label>
        左侧版本
        <select
          v-model="leftVersion"
          data-field="diff-left"
          name="diff-left"
        >
          <option
            v-for="version in versions"
            :key="`left-${version.id}`"
            :value="version.id"
          >
            {{ version.number }}
          </option>
        </select>
      </label>
      <label>
        右侧版本
        <select
          v-model="rightVersion"
          data-field="diff-right"
          name="diff-right"
        >
          <option
            v-for="version in versions"
            :key="`right-${version.id}`"
            :value="version.id"
          >
            {{ version.number }}
          </option>
        </select>
      </label>
      <button
        type="button"
        data-action="compare-versions"
        :disabled="busy"
        @click="compare"
      >
        对比
      </button>
      <pre data-field="diff">{{ diffText }}</pre>
    </section>
    <section
      v-if="canRelease && selectedId"
      data-panel="release"
    >
      <h2>发布</h2>
      <p>发布和回滚都要经过外部栅栏、reload 和规则核验。UNKNOWN 会阻断下一次写入。</p>
      <button
        type="button"
        data-action="publish-rule"
        :disabled="busy"
        @click="publishRule"
      >
        发布已保存版本
      </button>
      <label>
        回滚到版本
        <select
          v-model="rollbackVersion"
          data-field="rollback-version"
          name="rollback-version"
        >
          <option
            v-for="version in versions"
            :key="`rollback-${version.id}`"
            :value="version.id"
          >
            {{ version.number }}
          </option>
        </select>
      </label>
      <button
        type="button"
        data-action="rollback-rule"
        :disabled="busy"
        @click="rollbackRule"
      >
        回滚
      </button>
      <button
        v-if="release && release.targets.some((target) => target.status === 'UNKNOWN')"
        type="button"
        data-action="reconcile-release"
        :disabled="busy"
        @click="reconcileRelease"
      >
        对账 UNKNOWN
      </button>
      <p
        v-if="release"
        role="status"
        data-field="release-status"
      >
        {{ release.release_type }} {{ release.status }}
      </p>
      <ul
        v-if="release"
        data-field="release-targets"
      >
        <li
          v-for="target in release.targets"
          :key="target.prom_id"
          data-field="release-target"
          :data-status="target.status"
        >
          {{ target.prom_id }} {{ target.status }} {{ target.error_code ?? "" }}
        </li>
      </ul>
    </section>
  </section>
  <ConfirmDialog />
</template>
