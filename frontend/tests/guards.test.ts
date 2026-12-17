import { describe, expect, it } from "vitest";

import { decideAccess, safeInternalPath } from "../src/app/guards";
import type { SessionState } from "../src/stores/session";

const anonymous: SessionState = { status: "anonymous" };
const authenticated: SessionState = {
  status: "authenticated",
  subject: "synthetic-user",
  grants: [{ permission: "audit.read", scope: "scope-a" }],
};

describe("decideAccess", () => {
  it("allows a public route while anonymous", () => {
    expect(decideAccess({ requiresAuth: false }, anonymous)).toEqual({ kind: "allow" });
  });

  it("sends an anonymous session to the unauthenticated state", () => {
    expect(decideAccess({ requiresAuth: true }, anonymous)).toEqual({ kind: "unauthenticated" });
  });

  it("allows an authenticated session onto a route that only requires auth", () => {
    expect(decideAccess({ requiresAuth: true }, authenticated)).toEqual({ kind: "allow" });
  });

  it("matches permission and scope as a pair", () => {
    expect(
      decideAccess({ requiresAuth: true, permission: "audit.read", scope: "scope-a" }, authenticated),
    ).toEqual({ kind: "allow" });
    expect(
      decideAccess({ requiresAuth: true, permission: "audit.read", scope: "scope-b" }, authenticated),
    ).toEqual({ kind: "forbidden" });
  });

  it("does not combine permission from one grant with scope from another", () => {
    const split: SessionState = {
      status: "authenticated",
      subject: "synthetic-user",
      grants: [
        { permission: "audit.read", scope: "scope-a" },
        { permission: "alert.read", scope: "scope-b" },
      ],
    };

    expect(decideAccess({ requiresAuth: true, permission: "audit.read", scope: "scope-b" }, split)).toEqual({
      kind: "forbidden",
    });
  });

  it("does not let a global permission satisfy a scoped pair", () => {
    const admin: SessionState = {
      status: "authenticated",
      subject: "synthetic-admin",
      grants: [],
      globalPermissions: ["user.manage"],
    };

    expect(
      decideAccess({ requiresAuth: true, permission: "alert.read", scope: "scope-a" }, admin),
    ).toEqual({ kind: "forbidden" });
    expect(
      decideAccess({ requiresAuth: true, permission: "user.manage", access: "global" }, admin),
    ).toEqual({ kind: "allow" });
  });

  it("treats a permission meta as requiring authentication", () => {
    expect(decideAccess({ requiresAuth: false, permission: "audit.read" }, anonymous)).toEqual({
      kind: "unauthenticated",
    });
  });
});

describe("safeInternalPath", () => {
  it("keeps a same-origin path and query", () => {
    expect(safeInternalPath("/alerts?event_id=1")).toBe("/alerts?event_id=1");
  });

  it("rejects external and protocol-relative targets", () => {
    expect(safeInternalPath("https://evil.example/phish")).toBeNull();
    expect(safeInternalPath("//evil.example")).toBeNull();
    expect(safeInternalPath("/\\evil")).toBeNull();
    expect(safeInternalPath("/ok\nSet-Cookie")).toBeNull();
  });
});
