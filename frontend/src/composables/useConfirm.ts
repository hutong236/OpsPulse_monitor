import { useUiStore, type ConfirmRequest } from "../stores/ui";

/** 全局确认弹窗入口：AppLayout 挂载唯一的 ConfirmDialog，任意组件可调用。 */
export function useConfirm() {
  const ui = useUiStore();
  return {
    ask: (request: ConfirmRequest) => ui.ask(request),
  };
}
