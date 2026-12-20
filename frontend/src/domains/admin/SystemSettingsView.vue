<script setup lang="ts">
import { inject, onMounted, ref } from "vue";

import { ApiError, readCurrentVersion } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import ConflictState from "../../components/ConflictState.vue";
import EmptyState from "../../components/EmptyState.vue";
import ForbiddenState from "../../components/ForbiddenState.vue";

type SettingsView = components["schemas"]["AdminSettingsView"];
type SettingsImpact = components["schemas"]["SettingsImpact"];

const api = inject(apiClientKey, null);
const view = ref<SettingsView | null>(null);
const impact = ref<SettingsImpact | null>(null);
const loaded = ref(false);
const failure = ref<ApiError | null>(null);
const impactBusy = ref(false);
const threshold = ref("0.8");
const retention = ref("90");
const saving = ref(false);

async function load(): Promise<void> {
  if (!api) return;
  try {
    const body = await api.request<SettingsView>("/api/v1/admin/settings");
    view.value = body;
    threshold.value = String(body.settings.low_health_threshold);
    retention.value = String(body.settings.retention_days);
    loaded.value = true;
    if (failure.value?.kind !== "conflict") failure.value = null;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : failure.value;
  }
}

async function save(): Promise<void> {
  if (!api || !view.value) return;
  saving.value = true;
  try {
    const body = await api.request<SettingsView>("/api/v1/admin/settings", {
      method: "PATCH",
      headers: { "If-Match": String(view.value.version) },
      body: {
        low_health_threshold: Number(threshold.value),
        retention_days: Number(retention.value),
      },
    });
    view.value = body;
    threshold.value = String(body.settings.low_health_threshold);
    retention.value = String(body.settings.retention_days);
    impact.value = null;
    failure.value = null;
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    saving.value = false;
  }
}

async function loadImpact(): Promise<void> {
  if (!api) return;
  impactBusy.value = true;
  try {
    const params = new URLSearchParams({
      low_health_threshold: threshold.value,
      retention_days: retention.value,
    });
    impact.value = await api.request<SettingsImpact>(
      `/api/v1/admin/settings/impact?${params.toString()}`,
    );
  } catch (error) {
    if (error instanceof ApiError) failure.value = error;
  } finally {
    impactBusy.value = false;
  }
}

function percentText(value: number | null | undefined): string {
  if (value == null) return "暂无数据";
  return `${Math.round(value * 10000) / 100}%`;
}

onMounted(() => {
  void load();
});
</script>

<template>
  <section data-page="settings-system">
    <h1>系统配置</h1>
    <ForbiddenState v-if="failure?.kind === 'forbidden'" />
    <ConflictState
      v-else-if="failure?.kind === 'conflict'"
      :message="failure.message"
      :code="failure.code"
      :request-id="failure.requestId"
      :current-version="readCurrentVersion(failure.details)"
    />
    <p
      v-else-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <EmptyState
      v-else-if="loaded && !view"
      title="暂无配置"
      description="当前账号没有可显示的系统配置"
    />
    <template v-if="view">
      <form
        data-section="settings-form"
        @submit.prevent="save"
      >
        <label>
          低健康率阈值（0–1）
          <input
            v-model="threshold"
            data-field="threshold"
            name="low_health_threshold"
            type="number"
            min="0"
            max="1"
            step="0.01"
            required
          >
        </label>
        <label>
          告警保留天数（建议值，未生效）
          <input
            v-model="retention"
            data-field="retention"
            name="retention_days"
            type="number"
            min="90"
            step="1"
            required
          >
        </label>
        <button
          type="submit"
          data-action="save-settings"
          :disabled="saving"
        >
          保存配置
        </button>
        <button
          type="button"
          data-action="load-impact"
          :disabled="impactBusy"
          @click="loadImpact"
        >
          查看影响预览
        </button>
      </form>
      <p
        data-field="evaluation-note"
        data-readonly="true"
      >
        评估口径：{{ view.evaluation.note }}
      </p>
      <p data-field="retention-state">
        保留策略：建议 {{ view.retention.proposed_days }} 天 ·
        {{ view.retention.effective ? "已生效" : "未生效（" + view.retention.status + "）" }}
        · {{ view.retention.note }}
      </p>
      <section
        class="card"
        data-section="channel-secrets"
      >
        <h2>通知渠道密钥引用</h2>
        <p
          v-if="view.channel_secrets.length === 0"
          data-field="no-channels"
        >
          没有已配置的渠道
        </p>
        <ul
          v-else
          data-list="channel-secrets"
        >
          <li
            v-for="channel in view.channel_secrets"
            :key="channel.kind"
            :data-channel="channel.kind"
          >
            {{ channel.kind }} ·
            {{ channel.enabled ? "已启用" : "已停用" }} ·
            凭据引用 <code data-field="credential-ref">{{ channel.credential_ref_masked ?? "未配置" }}</code>
          </li>
        </ul>
      </section>
      <section
        v-if="impact"
        class="card"
        data-section="settings-impact"
      >
        <h2>影响预览（只读，不删除任何数据）</h2>
        <p data-field="impact-low-health">
          低健康阈值 {{ percentText(impact.low_health.threshold) }}：
          {{ impact.low_health.scopes_below.length }}/{{ impact.low_health.scope_total }}
          个范围会触发引导
        </p>
        <ul
          v-if="impact.low_health.scopes_below.length > 0"
          data-list="scopes-below"
        >
          <li
            v-for="scope in impact.low_health.scopes_below"
            :key="scope.scope_id"
            :data-scope="scope.scope_id"
          >
            {{ scope.scope_name }} · {{ percentText(scope.health_rate) }}
          </li>
        </ul>
        <p data-field="impact-retention">
          保留建议 {{ impact.retention.proposed_days }} 天（未生效）：
          若未来生效，将触及 {{ impact.retention.closed_events_older }} 条已关闭事件、
          {{ impact.retention.raw_received_older }} 条原始投递；
          {{ impact.retention.active_events_in_range }} 条活动事件不受影响。
        </p>
      </section>
    </template>
  </section>
</template>
