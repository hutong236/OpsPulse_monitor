import { mkdtempSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL("..", import.meta.url));
const distDir = join(frontendRoot, "dist");
const needle = ["proto", "type/"].join("");

export function inspectDist(root) {
  const problems = [];
  let stats;
  try {
    stats = statSync(root);
  } catch {
    return ["构建目录不存在"];
  }
  if (!stats.isDirectory()) {
    return ["构建目录不是目录"];
  }
  const files = [];
  walk(root, files);
  if (!files.some((file) => file.endsWith("/index.html") || file === "index.html")) {
    problems.push("缺少 index.html");
  }
  if (!files.some((file) => file.endsWith(".js"))) {
    problems.push("缺少 js 产物");
  }
  for (const file of files) {
    if (file.split("/").includes("prototype")) {
      problems.push(`路径含 prototype: ${file}`);
    }
    const text = readFileSync(join(root, file));
    if (text.includes(Buffer.from(needle))) {
      problems.push(`内容含 prototype 目录引用: ${file}`);
    }
  }
  return problems;
}

function walk(root, files, current = root) {
  for (const name of readdirSync(current)) {
    const path = join(current, name);
    if (statSync(path).isDirectory()) {
      walk(root, files, path);
    } else {
      files.push(relative(root, path).split("\\").join("/"));
    }
  }
}

function selfTest() {
  const dir = mkdtempSync(join(tmpdir(), "opspulse-dist-"));
  try {
    const clean = join(dir, "clean");
    mkdirSync(join(clean, "assets"), { recursive: true });
    writeFileSync(join(clean, "index.html"), "<!doctype html><script src=\"/assets/app.js\"></script>\n");
    writeFileSync(join(clean, "assets", "app.js"), "console.log('ok')\n");
    if (inspectDist(clean).length !== 0) {
      process.stderr.write("干净构建产物被误判\n");
      return false;
    }
    const dirty = join(dir, "dirty");
    mkdirSync(join(dirty, "assets"), { recursive: true });
    writeFileSync(join(dirty, "index.html"), "<!doctype html>\n");
    writeFileSync(join(dirty, "assets", "app.js"), `import "../${needle}index.html"\n`);
    if (inspectDist(dirty).length === 0) {
      process.stderr.write("含 prototype 引用的产物没有被阻断\n");
      return false;
    }
    return true;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function main() {
  if (!selfTest()) {
    process.exit(1);
  }
  if (process.argv.includes("--self-test-only")) {
    process.stdout.write("dist gate self-test ok\n");
    return;
  }
  const problems = inspectDist(distDir);
  if (problems.length > 0) {
    process.stderr.write(problems.join("\n") + "\n");
    process.exit(1);
  }
  process.stdout.write("dist gate ok\n");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
