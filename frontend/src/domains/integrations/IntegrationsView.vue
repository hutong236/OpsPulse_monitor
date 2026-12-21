<script setup lang="ts">
import { computed, inject, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import ConfirmDialog from "../../components/ConfirmDialog.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";
import PaginationBar from "../../components/PaginationBar.vue";
import { useConfirm } from "../../composables/useConfirm";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useUnsavedGuard } from "../../composables/useUnsavedGuard";
import { useSessionStore } from "../../stores/session";
import { SCOPE_DIRECTORY_MISSING_HINT, scopeChoicesFor } from "../../lib/scopes";

type IntegrationPage = components["schemas"]["IntegrationPage"];
type Integration = components["schemas"]["IntegrationModel"];
type Target = components["schemas"]["TargetModel"];
type AlertmanagerPage = components["schemas"]["AlertmanagerPage"];
type Alertmanager = components["schemas"]["AlertmanagerModel"];
type AlertmanagerCreated = components["schemas"]["AlertmanagerCreated"];
type RotateTokenResult = components["schemas"]["RotateTokenResult"];
type TestReceiptPage = components["schemas"]["TestReceiptPage"];
type TestReceipt = components["schemas"]["TestReceiptModel"];

const api = inject(apiClientKey, null);
const confirm = useConfirm();
const session = useSessionStore();
const clusters = ref<Integration[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const selected = ref<Integration | null>(null);
const targets = ref<Target[]>([]);

const scopeId = ref("");
// 登记集群/Alertmanager 与目标绑定的业务范围候选：integration.manage 授权范围，按名称展示
const integrationScopeChoices = computed(() => {
  if (session.snapshot.status !== "authenticated") return [];
  return scopeChoicesFor(session.snapshot.grants, session.snapshot.businessScopes, [
    "integration.manage",
  ]);
});
// 会话未返回范围目录（旧响应/降级）：提示刷新而不是回退裸 UUID
const directoryMissing = computed(
  () => session.snapshot.status === "authenticated" && session.snapshot.businessScopes === undefined,
);
const logicalSourceId = ref("");
const clusterName = ref("");
const queryEndpoint = ref("");
const scrapeInterval = ref("15");
const job = ref("node");
const instance = ref("");
const mapLabel = ref("unassigned");
const endpointDraft = ref("");
const alertmanagers = ref<Alertmanager[]>([]);
const selectedAm = ref<Alertmanager | null>(null);
const amName = ref("");
const amEndpoint = ref("");
const tokenOnce = ref("");
const receipts = ref<TestReceipt[]>([]);
const promToBind = ref("");
const clusterPage = ref(1);
const amPage = ref(1);
const clusterTotal = ref(0);
const amTotal = ref(0);
const checkBusy = ref<string | null>(null);
const busy = ref(false);
const route = useRoute();
const requestedClusterPage = Number(route?.query.cluster_page);
if (Number.isInteger(requestedClusterPage) && requestedClusterPage > 1) clusterPage.value = requestedClusterPage;
const requestedAmPage = Number(route?.query.am_page);
if (Number.isInteger(requestedAmPage) && requestedAmPage > 1) amPage.value = requestedAmPage;
useQueryWriteback({ cluster_page: clusterPage, am_page: amPage });

// 设计 06 IntegrationWizard：四步核验来自响应 checks[]（同一 config_epoch），就绪看 ready_epoch。
const CHECK_STEPS = [
  { key: "connectivity", label: "连通性" },
  { key: "mapping", label: "映射" },
  { key: "publish", label: "发布" },
  { key: "scrape_up", label: "采集 up" },
] as const;

const endpointDirty = computed(
  () => !!selected.value && endpointDraft.value !== selected.value.query_endpoint,
);
useUnsavedGuard(endpointDirty);

const stepStates = computed(() => {
  const current = selected.value;
  if (!current) return [];
  return CHECK_STEPS.map((step) => {
    const check = current.checks.find(
      (item) => item.epoch === current.config_epoch && item.step === step.key,
    );
    const done = check?.ok === true;
    const failed = check != null && check.ok === false;
    return {
      ...step,
      done,
      failed,
      state: done ? "通过" : failed ? `失败 ${check?.error_code ?? ""}` : "未核验",
    };
  });
});

const ready = computed(
  () => !!selected.value && selected.value.ready_epoch === selected.value.config_epoch,
);

async function load(): Promise<void> {
  if (!api) return;
  try {
    const page = await api.request<IntegrationPage>(
      `/api/v1/integrations/prometheus?page=${clusterPage.value}&page_size=20`,
    );
    clusters.value = [...page.items];
    clusterTotal.value = page.total ?? clusters.value.length;
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
    if (selected.value) {
      const fresh = clusters.value.find((item) => item.id === selected.value?.id) ?? null;
      selected.value = fresh;
      if (fresh) endpointDraft.value = fresh.query_endpoint;
    }
    await loadAlertmanagers();
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function loadAlertmanagers(): Promise<void> {
  if (!api) return;
  const page = await api.request<AlertmanagerPage>(
    `/api/v1/integrations/alertmanager?page=${amPage.value}&page_size=20`,
  );
  alertmanagers.value = page.items.filter(
    (item) => typeof item.api_endpoint === "string" && item.api_endpoint.length > 0,
  );
  amTotal.value = page.total ?? alertmanagers.value.length;
  if (selectedAm.value) {
    selectedAm.value =
      alertmanagers.value.find((item) => item.id === selectedAm.value?.id) ?? null;
    if (selectedAm.value) await loadReceipts(selectedAm.value.id);
  }
}

function changeClusterPage(next: number): void {
  clusterPage.value = Math.max(1, next);
  void load();
}

function changeAmPage(next: number): void {
  amPage.value = Math.max(1, next);
  void load();
}

async function createCluster(): Promise<void> {
  if (!api || busy.value) return;
  busy.value = true;
  try {
    await api.request("/api/v1/integrations/prometheus", {
      method: "POST",
      body: {
        scope_id: scopeId.value,
        logical_source_id: logicalSourceId.value,
        name: clusterName.value,
        query_endpoint: queryEndpoint.value,
        scrape_interval_seconds: Number(scrapeInterval.value),
      },
    });
    logicalSourceId.value = "";
    clusterName.value = "";
    queryEndpoint.value = "";
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function choose(cluster: Integration): Promise<void> {
  selected.value = cluster;
  endpointDraft.value = cluster.query_endpoint;
  targets.value = [];
  if (!api) return;
  try {
    const page = await api.request<{ items: Target[] }>(
      `/api/v1/integrations/prometheus/${cluster.id}/targets`,
    );
    targets.value = [...page.items];
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function saveEndpoint(): Promise<void> {
  if (!api || !selected.value || busy.value) return;
  busy.value = true;
  try {
    const updated = await api.request<Integration>(
      `/api/v1/integrations/prometheus/${selected.value.id}`,
      {
        method: "PATCH",
        headers: { "If-Match": String(selected.value.version) },
        body: { query_endpoint: endpointDraft.value },
      },
    );
    selected.value = updated;
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function addTarget(): Promise<void> {
  if (!api || !selected.value || busy.value) return;
  busy.value = true;
  try {
    const created = await api.request<Target>(
      `/api/v1/integrations/prometheus/${selected.value.id}/targets`,
      {
        method: "POST",
        body: { scope_id: scopeId.value, job: job.value, instance: instance.value },
      },
    );
    await api.request(
      `/api/v1/integrations/prometheus/${selected.value.id}/targets/${created.id}/mappings`,
      { method: "POST", body: { map_label: mapLabel.value } },
    );
    instance.value = "";
    failure.value = null;
    await load();
    if (selected.value) await choose(selected.value);
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function runCheck(step: string): Promise<void> {
  if (!api || !selected.value) return;
  checkBusy.value = step;
  try {
    await api.request(`/api/v1/integrations/prometheus/${selected.value.id}/check`, {
      method: "POST",
      body: { expected_epoch: selected.value.config_epoch, step },
    });
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    checkBusy.value = null;
  }
}

async function createAlertmanager(): Promise<void> {
  if (!api || busy.value) return;
  busy.value = true;
  try {
    const created = await api.request<AlertmanagerCreated>("/api/v1/integrations/alertmanager", {
      method: "POST",
      body: {
        scope_id: scopeId.value,
        name: amName.value,
        api_endpoint: amEndpoint.value,
      },
    });
    tokenOnce.value = created.token_once;
    amName.value = "";
    amEndpoint.value = "";
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function chooseAm(item: Alertmanager): Promise<void> {
  selectedAm.value = item;
  receipts.value = [];
  await loadReceipts(item.id);
}

async function loadReceipts(amId: string): Promise<void> {
  if (!api) return;
  try {
    const page = await api.request<TestReceiptPage>(
      `/api/v1/integrations/alertmanager/${amId}/test-receipts`,
    );
    receipts.value = [...page.items];
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function rotateToken(): Promise<void> {
  if (!api || !selectedAm.value || busy.value) return;
  const values = await confirm.ask({
    title: "轮换 Alertmanager token",
    message: "轮换会生成新 token，旧 token 在重叠期后失效；只显示一次，请立即保存。",
    confirmLabel: "轮换",
    danger: true,
    fields: [
      { key: "reason", label: "轮换原因", required: true, initial: "页面轮换" },
      { key: "overlap", label: "旧 token 重叠秒数", type: "number", initial: "300" },
    ],
  });
  if (!values) return;
  const overlapSeconds = Number(values.overlap);
  busy.value = true;
  try {
    const rotated = await api.request<RotateTokenResult>(
      `/api/v1/integrations/alertmanager/${selectedAm.value.id}/rotate-token`,
      {
        method: "POST",
        headers: { "If-Match": String(selectedAm.value.version) },
        body: {
          overlap_seconds: Number.isFinite(overlapSeconds) ? overlapSeconds : 300,
          reason: (values.reason ?? "").trim(),
        },
      },
    );
    tokenOnce.value = rotated.token_once;
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function setAmStatus(status: string): Promise<void> {
  if (!api || !selectedAm.value || busy.value) return;
  if (status !== "ACTIVE") {
    const label = status === "ISOLATED" ? "隔离" : "停用";
    const effect =
      status === "ISOLATED"
        ? "隔离后该 Alertmanager 不再接收 webhook，告警投递会被阻断。"
        : "停用后该 Alertmanager 不参与投递。";
    const values = await confirm.ask({
      title: `${label} Alertmanager`,
      message: `将${label}「${selectedAm.value.name}」。${effect}`,
      confirmLabel: label,
      danger: true,
    });
    if (!values) return;
  }
  busy.value = true;
  try {
    const updated = await api.request<Alertmanager>(
      `/api/v1/integrations/alertmanager/${selectedAm.value.id}`,
      {
        method: "PATCH",
        headers: { "If-Match": String(selectedAm.value.version) },
        body: { status },
      },
    );
    selectedAm.value = updated;
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function bindProm(): Promise<void> {
  if (!api || !selectedAm.value || promToBind.value === "" || busy.value) return;
  busy.value = true;
  try {
    const updated = await api.request<Alertmanager>(
      `/api/v1/integrations/alertmanager/${selectedAm.value.id}/prometheus`,
      {
        method: "PUT",
        headers: { "If-Match": String(selectedAm.value.version) },
        body: { prom_ids: [promToBind.value] },
      },
    );
    selectedAm.value = updated;
    promToBind.value = "";
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function sendTestReceipt(): Promise<void> {
  if (!api || !selectedAm.value || selectedAm.value.prom_ids.length === 0 || busy.value) return;
  const values = await confirm.ask({
    title: "发送测试回执",
    message: "将向 Alertmanager 发送一次测试投递并等待回执，用于验证 webhook 链路。",
    confirmLabel: "发送",
  });
  if (!values) return;
  busy.value = true;
  try {
    await api.request(`/api/v1/integrations/alertmanager/${selectedAm.value.id}/test`, {
      method: "POST",
      body: {
        expected_epoch: selectedAm.value.config_epoch,
        prom_id: selectedAm.value.prom_ids[0],
      },
    });
    tokenOnce.value = "";
    failure.value = null;
    await loadReceipts(selectedAm.value.id);
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

async function publish(): Promise<void> {
  if (!api || !selected.value || busy.value) return;
  const values = await confirm.ask({
    title: "发布接入配置",
    message: "将把最小 scrape 配置写入目标 Prometheus，并执行实际核验；失败会保留上一版制品。",
    confirmLabel: "发布",
    danger: true,
  });
  if (!values) return;
  busy.value = true;
  try {
    const updated = await api.request<Integration>(
      `/api/v1/integrations/prometheus/${selected.value.id}/publish`,
      {
        method: "POST",
        headers: { "If-Match": String(selected.value.version) },
        body: {
          expected_epoch: selected.value.config_epoch,
          expected_revision: selected.value.config_state.applied_revision,
        },
      },
    );
    selected.value = updated;
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section>
    <h1>Prometheus 接入</h1>
    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <ConflictState
      v-else-if="failure?.kind === 'conflict'"
      :message="failure.message"
      :code="failure.code"
      :request-id="failure.requestId"
      :current-version="null"
    />
    <p
      v-else-if="failure"
      role="alert"
    >
      {{ failure.code }} {{ failure.message }}
    </p>
    <form @submit.prevent="createCluster">
      <h2>登记集群</h2>
      <label>
        业务范围
        <select
          v-model="scopeId"
          name="scope_id"
          required
        >
          <option
            value=""
            disabled
          >
            请选择业务范围
          </option>
          <option
            v-for="choice in integrationScopeChoices"
            :key="choice.id"
            :value="choice.id"
          >
            {{ choice.label }}
          </option>
        </select>
      </label>
      <p
        v-if="directoryMissing"
        role="alert"
        data-field="scope-directory-missing"
      >
        {{ SCOPE_DIRECTORY_MISSING_HINT }}
      </p>
      <label>
        逻辑来源
        <input
          v-model="logicalSourceId"
          name="logical_source_id"
          autocomplete="off"
          required
        >
      </label>
      <label>
        名称
        <input
          v-model="clusterName"
          name="cluster_name"
          autocomplete="off"
          required
        >
      </label>
      <label>
        Query API
        <input
          v-model="queryEndpoint"
          name="query_endpoint"
          type="url"
          autocomplete="off"
          required
        >
      </label>
      <label>
        抓取间隔（秒）
        <input
          v-model="scrapeInterval"
          name="scrape_interval"
          inputmode="numeric"
          required
        >
      </label>
      <button
        type="submit"
        :disabled="busy"
      >
        登记
      </button>
    </form>
    <EmptyState
      v-if="loaded && clusters.length === 0"
      title="没有集群"
      description="还没有 Prometheus 集群"
    />
    <ul v-else>
      <li
        v-for="cluster in clusters"
        :key="cluster.id"
      >
        <button
          type="button"
          @click="choose(cluster)"
        >
          {{ cluster.name }}
        </button>
        <span>{{ cluster.status }}</span>
        <span>epoch {{ cluster.config_epoch }}</span>
        <span v-if="cluster.ready_epoch === null">未就绪</span>
        <span v-else>ready {{ cluster.ready_epoch }}</span>
      </li>
    </ul>
    <PaginationBar
      :page="clusterPage"
      :page-size="20"
      :total="clusterTotal"
      name-prefix="prom"
      @prev="changeClusterPage(clusterPage - 1)"
      @next="changeClusterPage(clusterPage + 1)"
    />
    <section v-if="selected">
      <h2>当前集群</h2>
      <p>{{ selected.query_endpoint }}</p>
      <p v-if="selected.config_state.blocked">
        发布已阻断，保留上一版制品。
      </p>
      <form @submit.prevent="saveEndpoint">
        <label>
          修改 Query API
          <input
            v-model="endpointDraft"
            name="endpoint_draft"
            autocomplete="off"
            required
          >
        </label>
        <button
          type="submit"
          :disabled="busy"
        >
          保存并失效检查
        </button>
      </form>
      <form @submit.prevent="addTarget">
        <h2>目标与映射</h2>
        <label>
          job
          <input
            v-model="job"
            name="job"
            autocomplete="off"
            required
          >
        </label>
        <label>
          instance
          <input
            v-model="instance"
            name="instance"
            autocomplete="off"
            required
          >
        </label>
        <label>
          映射标签
          <input
            v-model="mapLabel"
            name="map_label"
            autocomplete="off"
            required
          >
        </label>
        <button
          type="submit"
          :disabled="busy"
        >
          添加映射
        </button>
      </form>
      <ul>
        <li
          v-for="target in targets"
          :key="target.id"
        >
          {{ target.job }} {{ target.instance }}
          <span v-if="target.mapping">{{ target.mapping.source_key }}</span>
        </li>
      </ul>
      <div
        class="steps"
        data-section="check-steps"
        aria-live="polite"
      >
        <div
          v-for="step in stepStates"
          :key="step.key"
          :class="{ done: step.done }"
        >
          <span>{{ step.done ? "✓" : "·" }}</span>
          <b>{{ step.label }}：{{ step.state }}</b>
        </div>
      </div>
      <p
        v-if="ready"
        data-field="prom-ready"
        role="status"
      >
        当前配置已全部核验（epoch {{ selected?.config_epoch }}）。
      </p>
      <div class="filters">
        <button
          v-for="step in CHECK_STEPS"
          :key="step.key"
          type="button"
          class="btn"
          :data-action="`check-${step.key}`"
          :disabled="endpointDirty || checkBusy !== null"
          @click="runCheck(step.key)"
        >
          {{ checkBusy === step.key ? "核验中…" : `核验 ${step.label}` }}
        </button>
        <button
          type="button"
          class="btn primary"
          data-action="publish"
          :disabled="endpointDirty || checkBusy !== null || busy"
          @click="publish"
        >
          发布并核验
        </button>
      </div>
      <p
        v-if="endpointDirty"
        class="callout error"
        data-field="endpoint-dirty"
      >
        Query API 有未保存修改，保存后才能继续核验或发布。
      </p>
    </section>
    <section>
      <h2>Alertmanager</h2>
      <p>绑定 Prometheus，轮换 webhook token，并查看测试回执。202 只表示原始告警已入库。</p>
      <form
        aria-label="登记 Alertmanager"
        @submit.prevent="createAlertmanager"
      >
        <label>
          名称
          <input
            v-model="amName"
            name="am_name"
            autocomplete="off"
            required
          >
        </label>
        <label>
          API 地址
          <input
            v-model="amEndpoint"
            name="am_endpoint"
            type="url"
            autocomplete="off"
            required
          >
        </label>
        <button
          type="submit"
          :disabled="busy"
        >
          登记 Alertmanager
        </button>
      </form>
      <p
        v-if="tokenOnce"
        data-testid="token-once"
      >
        新 token 只显示这一次：{{ tokenOnce }}
      </p>
      <ul>
        <li
          v-for="item in alertmanagers"
          :key="item.id"
        >
          <button
            type="button"
            @click="chooseAm(item)"
          >
            {{ item.name }}
          </button>
          <span>{{ item.status }}</span>
          <span>am epoch {{ item.config_epoch }}</span>
        </li>
      </ul>
      <PaginationBar
        :page="amPage"
        :page-size="20"
        :total="amTotal"
        name-prefix="am"
        @prev="changeAmPage(amPage - 1)"
        @next="changeAmPage(amPage + 1)"
      />
      <section v-if="selectedAm">
        <h3>当前 Alertmanager</h3>
        <p>{{ selectedAm.status }}</p>
        <p>绑定 {{ selectedAm.prom_ids.length }} 个 Prometheus</p>
        <form @submit.prevent="bindProm">
          <label>
            Prometheus ID
            <input
              v-model="promToBind"
              name="prom_to_bind"
              autocomplete="off"
              required
            >
          </label>
          <button
            type="submit"
            :disabled="busy"
          >
            绑定 Prometheus
          </button>
        </form>
        <button
          type="button"
          :disabled="busy"
          @click="rotateToken"
        >
          轮换 token
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="setAmStatus('ISOLATED')"
        >
          隔离
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="setAmStatus('DISABLED')"
        >
          停用
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="setAmStatus('ACTIVE')"
        >
          启用
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="sendTestReceipt"
        >
          发送测试回执
        </button>
        <ul>
          <li
            v-for="receipt in receipts"
            :key="receipt.id"
            data-testid="test-receipt"
          >
            {{ receipt.status }}
          </li>
        </ul>
      </section>
    </section>
  </section>
  <ConfirmDialog />
</template>
