<script setup lang="ts">
import { inject, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { formatDateTime } from "../../lib/format";

import { ApiError } from "../../api/errors";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import EmptyState from "../../components/EmptyState.vue";
import { useQueryWriteback } from "../../composables/useListQuery";

type RawPage = components["schemas"]["RawDeliveryPage"];
type RawItem = components["schemas"]["RawDeliveryItem"];

const BUCKETS = [
  "PENDING",
  "NEW_EVENT",
  "MERGED",
  "STALE",
  "CLOSED_ACTIVE",
  "RESOLVED",
  "DEAD_LETTER",
  "TEST",
];

const api = inject(apiClientKey, null);
const route = useRoute();
const props = defineProps<{
  scopeId: string;
  window: { start: string; end: string };
}>();
// bucket 支持 URL 还原；cursor 是会过期的服务端游标，有意不入 URL
const bucket = ref(typeof route.query.bucket === "string" ? route.query.bucket : "");
useQueryWriteback({ bucket });
// loadMore 追加上限：防止无界增长拖垮渲染；达到上限后提示缩小时间范围
const MAX_ROWS = 2000;
const items = ref<RawItem[]>([]);
const cursor = ref<string | null>(null);
const capped = ref(false);
const loaded = ref(false);
const failure = ref<string | null>(null);
let controller: AbortController | null = null;

onMounted(() => {
  void load();
});

watch([() => props.scopeId, () => props.window.start, () => props.window.end], () => {
  cursor.value = null;
  capped.value = false;
  void load();
});

watch(bucket, () => {
  cursor.value = null;
  capped.value = false;
  void load();
});

async function load(): Promise<void> {
  if (!api || !props.scopeId || !props.window.start) return;
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  try {
    const params = new URLSearchParams({
      scope_id: props.scopeId,
      start: props.window.start,
      end: props.window.end,
    });
    if (bucket.value) params.set("bucket", bucket.value);
    if (cursor.value) params.set("cursor", cursor.value);
    const body = await api.request<RawPage>(`/api/v1/reports/raw-deliveries?${params}`, {
      signal,
    });
    if (signal.aborted) return;
    items.value = cursor.value ? [...items.value, ...body.items] : [...body.items];
    if (items.value.length > MAX_ROWS) {
      items.value = items.value.slice(0, MAX_ROWS);
      cursor.value = null;
      capped.value = true;
    } else {
      cursor.value = body.cursor;
      capped.value = false;
    }
    loaded.value = true;
    failure.value = null;
  } catch (error) {
    if (signal.aborted) return;
    failure.value = error instanceof ApiError ? error.message : "原始投递加载失败";
  }
}

function loadMore(): void {
  void load();
}
</script>

<template>
  <section
    class="card"
    data-section="raw-deliveries"
  >
    <h2>原始投递明细</h2>
    <label>
      分桶
      <select
        v-model="bucket"
        data-field="raw-bucket"
        name="raw-bucket"
      >
        <option value="">
          全部
        </option>
        <option
          v-for="name in BUCKETS"
          :key="name"
          :value="name"
        >
          {{ name }}
        </option>
      </select>
    </label>
    <p
      v-if="failure"
      role="alert"
      data-field="raw-error"
    >
      {{ failure }}
    </p>
    <EmptyState
      v-else-if="loaded && items.length === 0"
      title="没有原始投递"
      description="当前窗口与筛选没有可显示的投递"
    />
    <div class="tablewrap">
      <table v-if="items.length > 0">
        <thead>
          <tr>
            <th>接收时间</th>
            <th>来源</th>
            <th>状态</th>
            <th>级别</th>
            <th>分桶</th>
            <th>关联事件</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in items"
            :key="item.id"
            :data-raw="item.id"
          >
            <td>{{ formatDateTime(item.received_at) }}</td>
            <td>{{ item.source_key }}</td>
            <td>{{ item.source_status }}</td>
            <td>{{ item.severity }}</td>
            <td>
              <span
                data-badge="bucket"
                :data-bucket="item.bucket"
              >{{ item.bucket }}</span>
            </td>
            <td>{{ item.event_id ?? "—" }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button
      v-if="cursor"
      type="button"
      data-action="raw-more"
      @click="loadMore"
    >
      加载更多
    </button>
    <p
      v-if="capped"
      role="status"
      data-field="raw-capped"
    >
      已展示前 {{ MAX_ROWS }} 条；请缩小时间范围或选择分桶后重试。
    </p>
  </section>
</template>
