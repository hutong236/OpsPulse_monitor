import { defineStore } from "pinia";
import { ref } from "vue";

export type Grant = {
  permission: string;
  scope: string;
};

export type SessionState =
  | { status: "anonymous" }
  | { status: "authenticated"; subject: string; grants: readonly Grant[] };

export interface SessionSource {
  load(): Promise<SessionState>;
}

export const anonymousSessionSource: SessionSource = {
  async load() {
    return { status: "anonymous" };
  },
};

export const useSessionStore = defineStore("session", () => {
  const snapshot = ref<SessionState>({ status: "anonymous" });
  const ready = ref(false);

  async function load(source: SessionSource = anonymousSessionSource): Promise<void> {
    snapshot.value = await source.load();
    ready.value = true;
  }

  return { snapshot, ready, load };
});
