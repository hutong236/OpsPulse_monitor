"""Python 锁定依赖漏洞门禁。生产与开发依赖都要求零已知漏洞。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
PIP_AUDIT = "pip-audit==2.10.1"
# pytest 8.4.2 的修复版本是 9.0.3，超出当前 pyproject 的 pytest>=8.3,<9。
# 该公告只出现在开发依赖，严重性为 moderate，不进入生产运行时。
DISCLOSED_DEV = {
    "pytest": frozenset({"PYSEC-2026-1845", "GHSA-6w46-j5rx-g56g", "CVE-2025-71176"}),
}


def _tool(name: str) -> str:
    override = os.environ.get("UV")
    if override and name == "uv":
        return override
    if override and name == "uvx":
        sibling = Path(override).with_name("uvx")
        if sibling.is_file():
            return str(sibling)
    found = shutil.which(name)
    if found is None:
        raise RuntimeError(f"找不到 {name}")
    return found


def _export(extra_dev: bool, destination: Path) -> None:
    command = [
        _tool("uv"),
        "export",
        "--frozen",
        "--no-emit-project",
        "--format",
        "requirements.txt",
        "--output-file",
        str(destination),
    ]
    if extra_dev:
        command.extend(["--extra", "dev"])
    else:
        command.append("--no-dev")
    result = subprocess.run(command, cwd=BACKEND, text=True, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise RuntimeError(f"uv export 失败（extra_dev={extra_dev}）")


def _audit(requirement: Path) -> tuple[int, dict[str, object]]:
    command = [
        _tool("uvx"),
        "--from",
        PIP_AUDIT,
        "pip-audit",
        "-r",
        str(requirement),
        "--disable-pip",
        "--strict",
        "--progress-spinner",
        "off",
        "--desc",
        "off",
        "--format",
        "json",
    ]
    result = subprocess.run(command, cwd=BACKEND, text=True, capture_output=True)
    if result.returncode not in {0, 1}:
        sys.stderr.write(result.stderr)
        raise RuntimeError(f"pip-audit 退出码 {result.returncode}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise RuntimeError("pip-audit 没有返回 JSON") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("pip-audit JSON 不是对象")
    return result.returncode, payload


def _ids(payload: dict[str, object]) -> dict[str, frozenset[str]]:
    dependencies = payload.get("dependencies")
    if not isinstance(dependencies, list):
        raise RuntimeError("pip-audit JSON 缺少 dependencies")
    found: dict[str, set[str]] = {}
    for item in dependencies:
        if not isinstance(item, dict):
            raise RuntimeError("pip-audit 依赖条目不是对象")
        name = item.get("name")
        vulns = item.get("vulns")
        if not isinstance(name, str) or not isinstance(vulns, list):
            raise RuntimeError("pip-audit 依赖字段不完整")
        identifiers: set[str] = set()
        for vuln in vulns:
            if not isinstance(vuln, dict) or not isinstance(vuln.get("id"), str):
                raise RuntimeError("pip-audit 漏洞条目不完整")
            identifiers.add(vuln["id"])
            aliases = vuln.get("aliases") or []
            if not isinstance(aliases, list) or any(
                not isinstance(alias, str) for alias in aliases
            ):
                raise RuntimeError("pip-audit 别名不是字符串列表")
            identifiers.update(aliases)
        if identifiers:
            found[name] = identifiers
    return {name: frozenset(identifiers) for name, identifiers in found.items()}


def evaluate(prod: dict[str, frozenset[str]], full: dict[str, frozenset[str]]) -> list[str]:
    errors: list[str] = []
    if prod:
        errors.append("生产依赖存在漏洞：" + ",".join(sorted(prod)))
    if set(full) != set(DISCLOSED_DEV):
        errors.append(
            "开发依赖漏洞集合与披露不一致："
            + ",".join(sorted(full))
            + " != "
            + ",".join(sorted(DISCLOSED_DEV))
        )
        return errors
    for name, identifiers in full.items():
        if identifiers != DISCLOSED_DEV[name]:
            errors.append(f"{name} 公告集合与披露不一致")
    return errors


def _self_test() -> None:
    disclosed = {"pytest": DISCLOSED_DEV["pytest"]}
    if evaluate({}, disclosed):
        raise RuntimeError("已披露的 pytest 开发依赖公告被误判")
    if not evaluate(disclosed, disclosed):
        raise RuntimeError("生产依赖中的 pytest 公告没有被阻断")
    if not evaluate({}, {}):
        raise RuntimeError("空的开发依赖漏洞集合没有被阻断")
    if not evaluate({}, {"pytest": frozenset({"PYSEC-2026-1845"}), "pip": frozenset({"X"})}):
        raise RuntimeError("新增漏洞没有被阻断")


def main() -> int:
    if "--self-test-only" in sys.argv:
        try:
            _self_test()
        except RuntimeError as exc:
            sys.stderr.write(str(exc) + "\n")
            return 1
        print("python audit self-test ok")
        return 0
    try:
        _self_test()
    except RuntimeError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    with tempfile.TemporaryDirectory(prefix="opspulse-audit-") as raw:
        root = Path(raw)
        prod = root / "prod.txt"
        full = root / "full.txt"
        try:
            _export(False, prod)
            _export(True, full)
            prod_text = prod.read_text(encoding="utf-8")
            for name in DISCLOSED_DEV:
                if re.search(rf"(?m)^{re.escape(name)}==", prod_text):
                    raise RuntimeError(f"{name} 出现在生产依赖导出中")
            prod_code, prod_payload = _audit(prod)
            full_code, full_payload = _audit(full)
            prod_ids = _ids(prod_payload)
            full_ids = _ids(full_payload)
        except (RuntimeError, OSError) as exc:
            sys.stderr.write(str(exc) + "\n")
            return 1
    if prod_code not in {0, 1} or full_code not in {0, 1}:
        return 1
    errors = evaluate(prod_ids, full_ids)
    if prod_ids and prod_code == 0:
        errors.append("生产审计退出码与漏洞列表不一致")
    if errors or (prod_code != 0 and not prod_ids) or (full_code != 0 and not full_ids):
        sys.stderr.write("Python 依赖漏洞门禁失败\n")
        for line in errors:
            sys.stderr.write(line + "\n")
        if prod_code != 0 and not prod_ids:
            sys.stderr.write("生产审计失败但没有漏洞列表\n")
        if full_code != 0 and not full_ids:
            sys.stderr.write("全量审计失败但没有漏洞列表\n")
        return 1
    print(f"python audit ok ({PIP_AUDIT}; dev-disclosed={','.join(sorted(DISCLOSED_DEV))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
