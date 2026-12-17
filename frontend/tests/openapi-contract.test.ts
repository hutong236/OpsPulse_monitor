import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

describe("generated OpenAPI types", () => {
  it("contains the committed probe contract and no handwritten enum", () => {
    const text = readFileSync(resolve("src/api/generated/openapi.ts"), "utf8");

    expect(text).toContain("HealthLive");
    expect(text).toContain("health_live");
    expect(text).toContain('readonly "/health/ready"');
    expect(text).not.toContain("export enum");
  });
});
