<script setup lang="ts">
import { inject, onMounted, ref } from "vue";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";

type IntegrationPage = components["schemas"]["IntegrationPage"];
type Integration = components["schemas"]["IntegrationModel"];
type Target = components["schemas"]["TargetModel"];

const api = inject(apiClientKey, null);
const clusters = ref<Integration[]>([]);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const selected = ref<Integration | null>(null);
const targets = ref<Target[]>([]);

const scopeId = ref("");
const logicalSourceId = ref("");
const clusterName = ref("");
const queryEndpoint = ref("");
const scrapeInterval = ref("15");
const job = ref("node");
const instance = ref("");
const mapLabel = ref("unassigned");
const endpointDraft = ref("");

async function load(): Promise<void> {
  if (!api) return;
  try {
    const page = await api.request<IntegrationPage>("/api/v1/integrations/prometheus");
    clusters.value = [...page.items];
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
    if (selected.value) {
      const fresh = clusters.value.find((item) => item.id === selected.value?.id) ?? null;
      selected.value = fresh;
      if (fresh) endpointDraft.value = fresh.query_endpoint;
    }
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function createCluster(): Promise<void> {
  if (!api) return;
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
  if (!api || !selected.value) return;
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
  }
}

async function addTarget(): Promise<void> {
  if (!api || !selected.value) return;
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
  }
}

async function runCheck(step: string): Promise<void> {
  if (!api || !selected.value) return;
  try {
    await api.request(`/api/v1/integrations/prometheus/${selected.value.id}/check`, {
      method: "POST",
      body: { expected_epoch: selected.value.config_epoch, step },
    });
    failure.value = null;
    await load();
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  }
}

async function publish(): Promise<void> {
  if (!api || !selected.value) return;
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
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section>
    <h1>Prometheus 接入</h1>
    <p>登记集群、目标映射，并发布最小 scrape 配置。规则编排不在此页。</p>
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
        <input
          v-model="scopeId"
          name="scope_id"
          autocomplete="off"
          required
        >
      </label>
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
      <button type="submit">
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
        <button type="submit">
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
        <button type="submit">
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
      <button
        type="button"
        @click="runCheck('connectivity')"
      >
        连通检查
      </button>
      <button
        type="button"
        @click="publish"
      >
        发布并核验
      </button>
    </section>
  </section>
</template>
