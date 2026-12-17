import { execFileSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), "..");

describe("engineering gate self-tests", () => {
  it("rejects bad dist, audit, and license fixtures", () => {
    for (const script of [
      "scripts/check-dist.mjs",
      "scripts/check-audit.mjs",
      "scripts/check-licenses.mjs",
    ]) {
      const output = execFileSync("node", [script, "--self-test-only"], {
        cwd: frontend,
        encoding: "utf8",
      });
      expect(output).toContain("ok");
    }
  });
});
