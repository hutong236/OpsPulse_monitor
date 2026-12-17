import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const packagePath = fileURLToPath(new URL("../package.json", import.meta.url));
const lockPath = fileURLToPath(new URL("../package-lock.json", import.meta.url));
const inventoryPath = fileURLToPath(
  new URL("../../docs/compliance/npm-direct-licenses.json", import.meta.url),
);

const ALLOWED = new Set([
  "MIT",
  "MIT-0",
  "Apache-2.0",
  "BSD-2-Clause",
  "BSD-3-Clause",
  "ISC",
  "0BSD",
  "BlueOak-1.0.0",
  "MPL-2.0",
  "Python-2.0",
  "PSF-2.0",
  "CC0-1.0",
  "Unlicense",
]);

export function licenseAllowed(expr) {
  if (typeof expr !== "string" || expr.trim() === "") {
    return false;
  }
  const parts = expr.trim().split(/\s+OR\s+/i);
  if (parts.some((part) => part.trim() === "")) {
    return false;
  }
  return parts.some((part) => {
    const clauses = part.trim().split(/\s+AND\s+/i);
    return (
      clauses.length > 0 &&
      clauses.every((clause) => ALLOWED.has(clause.trim().replace(/^\(+|\)+$/g, "").trim()))
    );
  });
}

function readJson(path) {
  return JSON.parse(readFileSync(path, "utf8"));
}

export function directPackages(pkg, lock) {
  const rows = [];
  for (const [scope, group] of [
    ["runtime", pkg.dependencies ?? {}],
    ["dev", pkg.devDependencies ?? {}],
  ]) {
    for (const [name, spec] of Object.entries(group)) {
      const locked = lock.packages?.[`node_modules/${name}`];
      if (!locked || typeof locked.version !== "string" || typeof locked.license !== "string") {
        throw new Error(`${name} 在锁文件中没有版本或许可证`);
      }
      if (spec !== locked.version) {
        throw new Error(`${name} 的 package.json 版本 ${spec} 与锁文件 ${locked.version} 不一致`);
      }
      if (!licenseAllowed(locked.license)) {
        throw new Error(`${name} 的许可证不在允许集内：${locked.license}`);
      }
      rows.push({ name, version: locked.version, license: locked.license, scope });
    }
  }
  rows.sort((left, right) => left.name.localeCompare(right.name));
  return rows;
}

function checkLock(lock) {
  const errors = [];
  for (const [path, info] of Object.entries(lock.packages ?? {})) {
    if (path === "") {
      continue;
    }
    if (!licenseAllowed(info.license)) {
      errors.push(`${path} 许可证不被允许：${String(info.license)}`);
    }
  }
  return errors;
}

function selfTest() {
  if (!licenseAllowed("MIT") || !licenseAllowed("(MIT OR CC0-1.0)")) {
    process.stderr.write("允许的许可证表达式被拒绝\n");
    return false;
  }
  if (!licenseAllowed("Apache-2.0 OR BSD-2-Clause")) {
    process.stderr.write("OR 表达式被拒绝\n");
    return false;
  }
  if (licenseAllowed("GPL-3.0-only") || licenseAllowed("MIT AND GPL-3.0-only") || licenseAllowed("")) {
    process.stderr.write("不允许的许可证表达式被放行\n");
    return false;
  }
  return true;
}

function main() {
  if (!selfTest()) {
    process.exit(1);
  }
  if (process.argv.includes("--self-test-only")) {
    process.stdout.write("npm license self-test ok\n");
    return;
  }
  const pkg = readJson(packagePath);
  const lock = readJson(lockPath);
  let rows;
  try {
    rows = directPackages(pkg, lock);
  } catch (error) {
    process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
    process.exit(1);
  }
  const lockErrors = checkLock(lock);
  if (lockErrors.length > 0) {
    process.stderr.write(lockErrors.join("\n") + "\n");
    process.exit(1);
  }
  const rendered = `${JSON.stringify({ packages: rows }, null, 2)}\n`;
  if (process.argv.includes("--write")) {
    writeFileSync(inventoryPath, rendered);
    process.stdout.write(`wrote ${inventoryPath}\n`);
    return;
  }
  const current = readFileSync(inventoryPath, "utf8");
  if (current !== rendered) {
    process.stderr.write("npm 直接依赖许可证快照与锁文件不一致\n");
    process.exit(1);
  }
  process.stdout.write("npm licenses ok\n");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
