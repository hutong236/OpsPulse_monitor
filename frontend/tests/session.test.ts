import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";

import { anonymousSessionSource, useSessionStore, type SessionState } from "../src/stores/session";

describe("session store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("starts anonymous and has no login or role switch", () => {
    const session = useSessionStore();

    expect(session.snapshot.status).toBe("anonymous");
    expect(session).not.toHaveProperty("login");
    expect(session).not.toHaveProperty("switchRole");
  });

  it("loads the production source as anonymous", async () => {
    const session = useSessionStore();

    await session.load(anonymousSessionSource);

    expect(session.ready).toBe(true);
    expect(session.snapshot).toEqual({ status: "anonymous" });
  });

  it("accepts an authenticated snapshot only from the injected source", async () => {
    const session = useSessionStore();
    const source = {
      async load(): Promise<SessionState> {
        return {
          status: "authenticated",
          subject: "synthetic-user",
          grants: [{ permission: "audit.read", scope: "scope-a" }],
        };
      },
    };

    await session.load(source);

    expect(session.snapshot).toEqual({
      status: "authenticated",
      subject: "synthetic-user",
      grants: [{ permission: "audit.read", scope: "scope-a" }],
    });
  });
});
