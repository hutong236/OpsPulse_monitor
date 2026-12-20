import { watch, type Ref } from "vue";
import { useRoute, useRouter } from "vue-router";

/**
 * 列表状态与 URL 查询参数双向同步：
 * - 组件挂载时从 route.query 读取初始值（syncFromQuery 在 onMounted 前调用）
 * - syncToQuery 把当前状态回写 URL（不触发导航守卫，replace 保持历史干净）
 * 查询参数名与后端字段一致；敏感值不进 URL（调用方自行保证）。
 */
export function useListQuery(
  fields: Readonly<Record<string, Ref<string | number>>>,
  options: { numberKeys?: readonly string[] } = {},
) {
  const route = useRoute();
  const router = useRouter();
  const numberKeys = new Set(options.numberKeys ?? []);

  function syncFromQuery(): void {
    for (const [key, target] of Object.entries(fields)) {
      const raw = route.query[key];
      if (typeof raw !== "string" || raw === "") continue;
      target.value = numberKeys.has(key) ? Number(raw) : raw;
    }
  }

  async function syncToQuery(): Promise<void> {
    const query: Record<string, string> = {};
    for (const [key, target] of Object.entries(fields)) {
      const value = String(target.value);
      if (value !== "" && !(numberKeys.has(key) && value === "1" && key === "page")) {
        query[key] = value;
      }
    }
    await router.replace({ query });
  }

  // 外部导航（浏览器前进/后退）带来的 query 变化同样回填
  watch(
    () => route.query,
    () => syncFromQuery(),
  );

  return { syncFromQuery, syncToQuery };
}
