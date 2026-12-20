<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import type { components } from "../../api/generated/openapi";
import { apiClientKey } from "../../api/keys";
import { useQueryWriteback } from "../../composables/useListQuery";
import { useRefreshStore } from "../../stores/refresh";
import { useSessionStore } from "../../stores/session";
import { formatDateTime } from "../../lib/format";

type Inbox = components["schemas"]["InboxPage"];
const api = inject(apiClientKey, null);
const session = useSessionStore();
const refresh = useRefreshStore();
const route = useRoute();
const page = ref(1);
const unread = ref(false);
const unreadParam = computed(() => (unread.value ? "true" : ""));
const requestedPage = Number(route.query.page);
if (Number.isInteger(requestedPage) && requestedPage > 1) page.value = requestedPage;
useQueryWriteback({ page, unread: unreadParam });
const result = ref<Inbox|null>(null);
const busy = ref(false);
const error = ref("");
function canMark(scope:string) {
  const user = session.snapshot;
  return user.status === "authenticated" && user.grants.some(g =>
    g.scope === scope && g.permission === "inbox.mark_read");
}
watch([() => session.snapshot, () => refresh.tick,page,unread], async (_,__,invalidate) => {
  result.value = null;
  error.value = "";
  if (!api || session.snapshot.status !== "authenticated") return;
  const controller = new AbortController();
  invalidate(() => controller.abort());
  try {
    const params = new URLSearchParams({page:String(page.value)});
    if (unread.value) params.set("unread","true");
    const body = await api.request<Inbox>("/api/v1/inbox?"+params,{signal:controller.signal});
    if (controller.signal.aborted) return;
    if (page.value>1 && !body.items.length) page.value=1;
    else result.value=body;
  } catch {
    if (!controller.signal.aborted) error.value="消息加载失败，请确认访问权限后重试。";
  }
},{immediate:true});

async function mark(id:string) {
  if (!api || busy.value) return;
  busy.value=true;
  try {
    await api.request("/api/v1/inbox/"+id+"/read",{method:"PATCH",body:{read:true}});
    refresh.request();
  } catch {
    result.value=null;
    error.value="未能标记已读，请重新加载。";
  } finally {
    busy.value=false;
  }
}
</script>

<template>
  <section>
    <h1>消息中心</h1>
    <label><input
      v-model="unread"
      type="checkbox"
      @change="page=1"
    >仅看未读</label>
    <button
      type="button"
      @click="refresh.request()"
    >
      重新加载
    </button>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <p v-else-if="!result">
      正在加载消息…
    </p>
    <template v-else>
      <div class="card">
        <p>共 {{ result.total }} 条 · 未读 {{ result.unread_count }} 条</p>
        <p v-if="!result.items.length">
          暂无消息
        </p>
        <article
          v-for="item in result.items"
          :key="item.id"
        >
          <time>{{ formatDateTime(item.created_at) }}</time>
          <RouterLink :to="{name:'alert-detail', params:{eventId:item.event_id}}">
            {{ item.subject }}
          </RouterLink>
          <span v-if="item.read_at">已读</span>
          <button
            v-else-if="canMark(item.scope_id)"
            type="button"
            data-action="mark-read"
            :disabled="busy"
            @click="mark(item.id)"
          >
            标为已读
          </button>
          <span v-else>未读</span>
        </article>
        <button
          type="button"
          :disabled="page===1"
          @click="page--"
        >
          上一页
        </button>
        <button
          type="button"
          :disabled="page*result.page_size>=result.total"
          @click="page++"
        >
          下一页
        </button>
      </div>
    </template>
  </section>
</template>
<style scoped>
article { display:flex; align-items:center; gap:1rem; padding:.9rem .2rem; border-bottom:1px solid #d9e2ed; flex-wrap:wrap; }
article a { flex:1; overflow-wrap:anywhere; }
</style>
