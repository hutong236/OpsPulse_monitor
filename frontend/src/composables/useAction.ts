import { ref } from "vue";

/** 写操作的进行中标记与单飞：重复触发直接忽略。 */
export function useAction() {
  const inflight = ref(false);

  async function run<T>(fn: () => Promise<T>): Promise<T | null> {
    if (inflight.value) return null;
    inflight.value = true;
    try {
      return await fn();
    } finally {
      inflight.value = false;
    }
  }

  return { inflight, run };
}
