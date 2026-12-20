import { onBeforeUnmount, watch, type Ref } from "vue";
import { onBeforeRouteLeave, useRoute } from "vue-router";

/**
 * 未保存更改离开警告：dirty 期间拦截路由离开与页面刷新/关闭。
 * 路由离开用原生 confirm；无 router 环境（部分组件级测试）只挂 beforeunload。
 */
export function useUnsavedGuard(dirty: Ref<boolean>): void {
  const route = useRoute();
  if (route) {
    onBeforeRouteLeave(() => {
      if (!dirty.value) return true;
      return globalThis.confirm("有未保存的修改，确定要离开吗？");
    });
  }

  const onBeforeUnload = (event: BeforeUnloadEvent): void => {
    if (!dirty.value) return;
    event.preventDefault();
    event.returnValue = "";
  };

  watch(
    dirty,
    (value) => {
      if (value) globalThis.addEventListener("beforeunload", onBeforeUnload);
      else globalThis.removeEventListener("beforeunload", onBeforeUnload);
    },
    { immediate: true },
  );

  onBeforeUnmount(() => {
    globalThis.removeEventListener("beforeunload", onBeforeUnload);
  });
}
