<script setup lang="ts">
import { computed } from "vue";

import { formatNumber } from "../lib/format";

const props = defineProps<{
  page: number;
  pageSize: number;
  total: number;
  /** 生成 data-action：`${namePrefix}-prev` / `${namePrefix}-next` */
  namePrefix: string;
}>();
const emit = defineEmits<{ prev: []; next: [] }>();

const lastPage = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
</script>

<template>
  <nav
    v-if="total > 0"
    class="pagination"
    aria-label="分页"
  >
    <button
      type="button"
      class="btn small"
      :data-action="`${namePrefix}-prev`"
      :disabled="page <= 1"
      @click="emit('prev')"
    >
      上一页
    </button>
    <span class="pagination-info">
      <slot>共 {{ formatNumber(total) }} 条，第 {{ page }} / {{ lastPage }} 页</slot>
    </span>
    <button
      type="button"
      class="btn small"
      :data-action="`${namePrefix}-next`"
      :disabled="page >= lastPage"
      @click="emit('next')"
    >
      下一页
    </button>
  </nav>
</template>

<style scoped>
.pagination {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin: 10px 0;
}

.pagination-info {
  color: var(--muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
</style>
