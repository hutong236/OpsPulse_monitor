import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { generate, target } from "./generate-openapi-types.mjs";

const dir = mkdtempSync(join(tmpdir(), "opspulse-openapi-"));
const first = join(dir, "first.ts");
const second = join(dir, "second.ts");

try {
  generate(first);
  generate(second);
  const generatedOnce = readFileSync(first, "utf8");
  const generatedTwice = readFileSync(second, "utf8");
  if (generatedOnce !== generatedTwice) {
    process.stderr.write("连续两次生成的 TypeScript 不一致\n");
    process.exit(1);
  }
  const committed = readFileSync(target, "utf8");
  if (generatedOnce !== committed) {
    process.stderr.write("生成结果与已提交的 src/api/generated/openapi.ts 不一致\n");
    process.exit(1);
  }
  process.stdout.write("openapi types check ok\n");
} finally {
  rmSync(dir, { recursive: true, force: true });
}
