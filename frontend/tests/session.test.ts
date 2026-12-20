import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";

import {
  anonymousSessionSource,
  principalToSession,
  useSessionStore,
  type SessionState,
} from "../src/stores/session";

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

  it("maps principal business_scopes into the session for login and refresh alike", () => {
    const session = principalToSession({
      user_id: "u1",
      display_name: "值班甲",
      role_codes: ["duty"],
      grants: [{ permission: "dashboard.read", scope_id: "s2" }],
      business_scopes: [
        { id: "s2", name: "订单系统", code: "order-prod" },
        { id: "s1", name: "支付系统", code: "pay-prod" },
      ],
      global_permissions: [],
      landing_route: "/dashboard",
      auth_epoch: 1,
      csrf_token: "csrf",
    } as never);

    expect(session.status).toBe("authenticated");
    if (session.status !== "authenticated") return;
    expect(session.grants).toEqual([{ permission: "dashboard.read", scope: "s2" }]);
    expect(session.businessScopes).toEqual([
      { id: "s2", name: "订单系统", code: "order-prod" },
      { id: "s1", name: "支付系统", code: "pay-prod" },
    ]);
  });

  it("degrades safely when an older response has no business_scopes", () => {
    const session = principalToSession({
      user_id: "u1",
      display_name: "值班甲",
      role_codes: ["duty"],
      grants: [{ permission: "dashboard.read", scope_id: "s2" }],
      global_permissions: [],
      landing_route: "/dashboard",
      auth_epoch: 1,
      csrf_token: "csrf",
    } as never);

    if (session.status !== "authenticated") return;
    expect(session.businessScopes).toEqual([]);
  });
});
