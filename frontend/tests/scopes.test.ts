import { describe, expect, it } from "vitest";

import {
  annotateScopes,
  scopeChoicesFor,
  scopeLabelById,
  SCOPE_DIRECTORY_MISSING_HINT,
} from "../src/lib/scopes";
import type { Grant } from "../src/stores/session";

const DIRECTORY = [
  { id: "s1", name: "订单系统", code: "order-prod" },
  { id: "s2", name: "订单系统", code: "order-test" },
  { id: "s3", name: "支付系统", code: "pay-prod" },
  { id: "s4", name: "", code: "legacy-prod" },
];

const GRANTS: Grant[] = [
  { permission: "dashboard.read", scope: "s1" },
  { permission: "dashboard.read", scope: "s2" },
  { permission: "resource.manage", scope: "s3" },
  { permission: "alert.close", scope: "s4" },
];

describe("annotateScopes", () => {
  it("labels same-name scopes with their unique code", () => {
    const labels = annotateScopes(DIRECTORY).map((choice) => choice.label);
    expect(labels).toEqual([
      "订单系统（order-prod）",
      "订单系统（order-test）",
      "支付系统",
      "legacy-prod",
    ]);
  });

  it("falls back to the code when the name is empty or missing directory", () => {
    expect(annotateScopes([{ id: "s9", name: "", code: "only-code" }])[0]?.label).toBe(
      "only-code",
    );
    expect(annotateScopes(undefined)).toEqual([]);
  });
});

describe("scopeChoicesFor", () => {
  it("pairs permissions with grants first, then joins directory names", () => {
    const choices = scopeChoicesFor(GRANTS, DIRECTORY, ["dashboard.read"]);
    expect(choices.map((choice) => choice.id)).toEqual(["s1", "s2"]);
    expect(choices[0]?.label).toBe("订单系统（order-prod）");
    expect(choices[1]?.label).toBe("订单系统（order-test）");
  });

  it("supports multiple permissions as a union", () => {
    const choices = scopeChoicesFor(GRANTS, DIRECTORY, ["dashboard.read", "resource.manage"]);
    expect(choices.map((choice) => choice.id)).toEqual(["s1", "s2", "s3"]);
  });

  it("never grants from the directory alone and returns nothing without it", () => {
    // 目录里有 s1 名称，但 grants 没有对应权限 → 不产生选项
    expect(scopeChoicesFor([], DIRECTORY, ["dashboard.read"])).toEqual([]);
    // 跨权限不拼接：s3 只有 resource.manage，dashboard.read 不放行
    expect(
      scopeChoicesFor([{ permission: "resource.manage", scope: "s3" }], DIRECTORY, [
        "dashboard.read",
      ]),
    ).toEqual([]);
    // 目录缺失（旧响应）：无选项，由页面提示
    expect(scopeChoicesFor(GRANTS, undefined, ["dashboard.read"])).toEqual([]);
  });

  it("exposes the directory-missing hint text", () => {
    expect(SCOPE_DIRECTORY_MISSING_HINT).toContain("范围信息不可用");
  });
});

describe("scopeLabelById", () => {
  it("resolves labels by id and returns null for unknown ids", () => {
    expect(scopeLabelById(DIRECTORY, "s3")).toBe("支付系统");
    expect(scopeLabelById(DIRECTORY, "missing")).toBeNull();
    expect(scopeLabelById(undefined, "s1")).toBeNull();
  });
});
