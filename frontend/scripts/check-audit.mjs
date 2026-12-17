import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL("..", import.meta.url));
const policyPath = fileURLToPath(new URL("../audit-policy.json", import.meta.url));

export const DISCLOSED_DEV_VULNS = {
  "@vue/test-utils": "moderate",
  editorconfig: "moderate",
  glob: "moderate",
  "js-beautify": "moderate",
  minimatch: "moderate",
};

export function samePolicy(left, right) {
  const leftNames = Object.keys(left).sort();
  const rightNames = Object.keys(right).sort();
  return (
    leftNames.length === rightNames.length &&
    leftNames.every((name, index) => name === rightNames[index] && left[name] === right[name])
  );
}

export function evaluateAudits(prod, full, expected) {
  const errors = [];
  const prodTotal = prod?.metadata?.vulnerabilities?.total;
  if (prodTotal !== 0) {
    errors.push(`生产依赖漏洞数 ${String(prodTotal)}，要求 0`);
  }
  const actual = {};
  for (const [name, info] of Object.entries(full?.vulnerabilities ?? {})) {
    actual[name] = info?.severity;
    if (info?.severity === "high" || info?.severity === "critical") {
      errors.push(`${name} ${info.severity}`);
    }
  }
  const actualNames = Object.keys(actual).sort();
  const expectedNames = Object.keys(expected).sort();
  if (actualNames.join("\n") !== expectedNames.join("\n")) {
    errors.push(
      `漏洞集合与披露不一致: [${actualNames.join(", ")}] != [${expectedNames.join(", ")}]`,
    );
  } else {
    for (const name of actualNames) {
      if (actual[name] !== expected[name]) {
        errors.push(`${name} 严重性 ${actual[name]} != ${expected[name]}`);
      }
    }
  }
  return errors;
}

function selfTest() {
  const policy = JSON.parse(readFileSync(policyPath, "utf8"));
  if (policy.productionVulnerabilities !== 0 || !samePolicy(policy.allowedDevPackages, DISCLOSED_DEV_VULNS)) {
    process.stderr.write("audit-policy.json 与代码中的披露集合不一致\n");
    return false;
  }
  const cleanProd = { metadata: { vulnerabilities: { total: 0 } } };
  const disclosed = {
    vulnerabilities: Object.fromEntries(
      Object.entries(DISCLOSED_DEV_VULNS).map(([name, severity]) => [name, { severity }]),
    ),
  };
  if (evaluateAudits(cleanProd, disclosed, DISCLOSED_DEV_VULNS).length !== 0) {
    process.stderr.write("已披露的开发依赖 moderate 集合被误判\n");
    return false;
  }
  const prodHit = { metadata: { vulnerabilities: { total: 1 } } };
  if (evaluateAudits(prodHit, disclosed, DISCLOSED_DEV_VULNS).length === 0) {
    process.stderr.write("生产依赖漏洞没有被阻断\n");
    return false;
  }
  const extra = {
    vulnerabilities: {
      ...disclosed.vulnerabilities,
      "left-pad": { severity: "moderate" },
    },
  };
  if (evaluateAudits(cleanProd, extra, DISCLOSED_DEV_VULNS).length === 0) {
    process.stderr.write("新增开发依赖漏洞没有被阻断\n");
    return false;
  }
  const severe = {
    vulnerabilities: {
      ...disclosed.vulnerabilities,
      glob: { severity: "high" },
    },
  };
  if (evaluateAudits(cleanProd, severe, DISCLOSED_DEV_VULNS).length === 0) {
    process.stderr.write("严重性升高没有被阻断\n");
    return false;
  }
  return true;
}

function runAudit(args) {
  const result = spawnSync("npm", ["audit", "--json", ...args], {
    cwd: frontendRoot,
    encoding: "utf8",
  });
  if (result.error) {
    throw new Error(result.error.message);
  }
  if (result.status === null || result.status > 1) {
    throw new Error(result.stderr || `npm audit 退出码 ${String(result.status)}`);
  }
  const stdout = result.stdout ?? "";
  const start = stdout.indexOf("{");
  const end = stdout.lastIndexOf("}");
  if (start < 0 || end < start) {
    throw new Error(result.stderr || "npm audit 没有 JSON");
  }
  return JSON.parse(stdout.slice(start, end + 1));
}

function main() {
  if (!selfTest()) {
    process.exit(1);
  }
  if (process.argv.includes("--self-test-only")) {
    process.stdout.write("npm audit policy self-test ok\n");
    return;
  }
  let prod;
  let full;
  try {
    prod = runAudit(["--omit=dev"]);
    full = runAudit([]);
  } catch (error) {
    process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
    process.exit(1);
  }
  const errors = evaluateAudits(prod, full, DISCLOSED_DEV_VULNS);
  if (errors.length > 0) {
    process.stderr.write(errors.join("\n") + "\n");
    process.exit(1);
  }
  process.stdout.write("npm audit policy ok\n");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
