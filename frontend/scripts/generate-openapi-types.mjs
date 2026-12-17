import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = resolve(frontendRoot, "../backend/openapi/openapi.json");
export const target = resolve(frontendRoot, "src/api/generated/openapi.ts");
const cli = resolve(frontendRoot, "node_modules/openapi-typescript/bin/cli.js");

const HEADER = `/**
 * 由 frontend/scripts/generate-openapi-types.mjs 从 backend/openapi/openapi.json 生成。
 * 不要手改。校验命令：npm run check:types
 */

`;

export function generate(outPath) {
  mkdirSync(dirname(outPath), { recursive: true });
  const result = spawnSync(
    process.execPath,
    [
      cli,
      source,
      "--output",
      outPath,
      "--immutable",
      "--alphabetize",
      "--empty-objects-unknown",
      "--export-type",
    ],
    { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
  );
  if (result.status !== 0) {
    process.stderr.write(result.stderr || result.stdout || "openapi-typescript 失败\n");
    process.exit(result.status ?? 1);
  }
  const raw = readFileSync(outPath, "utf8");
  const stripped = raw.replace(/^\/\*\*[\s\S]*?\*\/\s*/, "");
  writeFileSync(outPath, HEADER + stripped);
}

const entry = process.argv[1] ? resolve(process.argv[1]) : "";
if (entry.endsWith("generate-openapi-types.mjs")) {
  generate(target);
}
