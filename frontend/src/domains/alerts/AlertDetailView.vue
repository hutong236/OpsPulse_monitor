<script setup lang="ts">
import { inject, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import { useRefreshStore } from "../../stores/refresh";

type Detail = components["schemas"]["AlertEventDetail"];
type MemberPage = components["schemas"]["AlertMemberPage"];
type TimelinePage = components["schemas"]["AlertTimelinePage"];
type Annotation = components["schemas"]["AlertAnnotationModel"];

const STATUS_LABEL: Record<Detail["lifecycle_status"], string> = {
  FIRING: "触发中",
  PROCESSING: "处理中",
  RECOVERED: "已恢复",
  CLOSED: "已关闭",
};

const MAPPING_LABEL: Record<Detail["mapping_state"], string> = {
  BOUND: "已绑定",
  PENDING_BIND: "待绑定",
  QUARANTINE: "隔离",
};

const api = inject(apiClientKey, null);
const route = useRoute();
const router = useRouter();
const refresh = useRefreshStore();
const detail = ref<Detail | null>(null);
const annotations = ref<Annotation | null>(null);
const members = ref<MemberPage["items"]>([]);
const timeline = ref<TimelinePage["items"]>([]);
const failure = ref<ApiError | null>(null);

async function load(): Promise<void> {
  if (!api) return;
  const eventId = String(route.params.eventId ?? "");
  refresh.inflight = true;
  try {
    const [eventBody, noteBody, memberBody, timelineBody] = await Promise.all([
      api.request<Detail>(`/api/v1/alerts/${eventId}`),
      api.request<Annotation>(`/api/v1/alerts/${eventId}/annotations`),
      api.request<MemberPage>(`/api/v1/alerts/${eventId}/members`),
      api.request<TimelinePage>(`/api/v1/alerts/${eventId}/timeline`),
    ]);
    detail.value = eventBody;
    annotations.value = noteBody;
    members.value = memberBody.items.map((item) => item);
    timeline.value = timelineBody.items.map((item) => item);
    failure.value = null;
    refresh.lastSuccessAt = eventBody.created_at;
  } catch (error) {
    failure.value = error instanceof ApiError ? error : null;
    refresh.error = failure.value?.message ?? "告警详情加载失败";
  } finally {
    refresh.inflight = false;
  }
}

onMounted(() => {
  void load();
});

watch(
  () => route.params.eventId,
  () => {
    void load();
  },
);

watch(
  () => refresh.tick,
  (value, previous) => {
    if (value === previous) return;
    void load();
  },
);

function labelText(labels: Record<string, string>): string {
  return Object.entries(labels)
    .map(([key, value]) => `${key}=${value}`)
    .join(", ");
}
</script>

<template>
  <section data-page="alert-detail">
    <button
      type="button"
      data-action="back-alerts"
      @click="router.push('/alerts')"
    >
      返回列表
    </button>
    <p
      v-if="failure"
      role="alert"
      data-field="page-error"
    >
      {{ failure.message }}
    </p>
    <template v-if="detail">
      <h1>{{ detail.title }}</h1>
      <p>
        <span
          data-badge="severity"
          :data-severity="detail.severity"
        >{{ detail.severity }}</span>
        <span
          data-badge="status"
          :data-status="detail.lifecycle_status"
        >{{ STATUS_LABEL[detail.lifecycle_status] }}</span>
        <span
          data-badge="mapping"
          :data-mapping="detail.mapping_state"
        >{{ MAPPING_LABEL[detail.mapping_state] }}</span>
      </p>
      <dl>
        <dt>创建级别</dt>
        <dd data-field="created-severity">
          {{ detail.created_severity }}
        </dd>
        <dt>重复次数</dt>
        <dd data-field="repeat-count">
          {{ detail.repeat_count }}
        </dd>
        <dt>alertname</dt>
        <dd>{{ detail.alertname ?? "未命名告警" }}</dd>
        <dt>fingerprint</dt>
        <dd data-field="fingerprint">
          {{ detail.fingerprint ?? detail.identity_key }}
        </dd>
        <dt>标签</dt>
        <dd data-field="labels">
          {{ labelText(detail.labels) || "无" }}
        </dd>
        <dt>资源</dt>
        <dd>{{ detail.resource_name ?? "未绑定" }}</dd>
        <dt>最近触发</dt>
        <dd>{{ detail.last_firing_at ?? "无" }}</dd>
      </dl>
      <h2>触发原因</h2>
      <p data-field="annotations">
        {{ annotations ? labelText(annotations.annotations) || "无注解" : "无注解" }}
      </p>
      <p
        data-field="expr-status"
        :data-expr="detail.rule_snapshot.status"
      >
        <template v-if="detail.rule_snapshot.status === 'VERIFIED' && detail.expr">
          {{ detail.expr }}
          <span data-field="rule-version">{{ detail.rule_snapshot.version_id }}</span>
          <span data-field="rule-severity">{{ detail.rule_snapshot.severity }}</span>
          <span data-field="rule-for">{{ detail.rule_snapshot.for_seconds }} 秒</span>
        </template>
        <template v-else>
          历史表达式未验证，不可用
        </template>
      </p>
      <h2>成员</h2>
      <ul>
        <li
          v-for="member in members"
          :key="member.id"
          data-field="member"
        >
          {{ member.source_state }} · {{ member.severity }} · {{ member.starts_at_exact }}
        </li>
      </ul>
      <h2>时间线</h2>
      <ol>
        <li
          v-for="item in timeline"
          :key="item.id"
          data-field="timeline"
        >
          {{ item.seq }}. {{ item.action }} · {{ item.occurred_at }}
        </li>
      </ol>
    </template>
  </section>
</template>
