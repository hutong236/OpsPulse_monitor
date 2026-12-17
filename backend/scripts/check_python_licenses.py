"""核对已安装 Python 发行版的许可证，并与提交的快照比较。"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from importlib.metadata import distributions
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
INVENTORY = ROOT / "docs" / "compliance" / "python-licenses.json"
FIELDS = ("name", "version", "license", "scope", "review")
ALLOWED = {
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
}
PENDING = {
    "psycopg": "LGPL-3.0-only",
    "psycopg-binary": "LGPL-3.0-only",
}
SKIP = {"opspulse-monitor"}


def normalize(name: str) -> str:
    return name.lower().replace("_", "-")


def requirement_name(spec: str) -> str:
    token = spec.split(";", 1)[0].strip()
    token = token.split("[", 1)[0]
    token = re.split(r"[<>=!~\s]", token, maxsplit=1)[0]
    return normalize(token)


def expression_allowed(expr: str) -> bool:
    parts = re.split(r"\s+OR\s+", expr.strip(), flags=re.IGNORECASE)
    if not parts or any(not part.strip() for part in parts):
        return False
    return any(_and_allowed(part) for part in parts)


def _and_allowed(part: str) -> bool:
    clauses = re.split(r"\s+AND\s+", part.strip(), flags=re.IGNORECASE)
    if not clauses or any(not clause.strip() for clause in clauses):
        return False
    for clause in clauses:
        token = clause.strip().strip("()").strip()
        if token not in ALLOWED:
            return False
    return True


def _license_of(metadata: object) -> str:
    getter = getattr(metadata, "get")
    raw = getter("License-Expression") or getter("License") or ""
    return re.sub(r"\s+", " ", str(raw)).strip()


def _named_dependencies() -> tuple[set[str], set[str]]:
    project = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    runtime = {requirement_name(item) for item in project["project"]["dependencies"]}
    dev = {requirement_name(item) for item in project["project"]["optional-dependencies"]["dev"]}
    return runtime, dev


def collect() -> list[dict[str, str]]:
    runtime, dev = _named_dependencies()
    rows: list[dict[str, str]] = []
    for dist in distributions():
        name = str(dist.metadata["Name"])
        key = normalize(name)
        if key in SKIP:
            continue
        version = str(dist.version)
        license_text = _license_of(dist.metadata)
        if key in runtime:
            scope = "runtime"
        elif key in dev:
            scope = "dev"
        else:
            scope = "transitive"
        if key in PENDING:
            if license_text != PENDING[key]:
                raise RuntimeError(
                    f"{name} 的许可证是 {license_text!r}，待评审值应为 {PENDING[key]}"
                )
            review = "pending"
        else:
            if not license_text or not expression_allowed(license_text):
                raise RuntimeError(f"{name}=={version} 的许可证不在允许集内：{license_text!r}")
            review = "recorded"
        rows.append(
            {
                "name": name,
                "version": version,
                "license": license_text,
                "scope": scope,
                "review": review,
            }
        )
    return sorted(rows, key=lambda item: normalize(item["name"]))


def _load(path: Path) -> list[dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    packages = payload.get("packages")
    if not isinstance(packages, list):
        raise RuntimeError("许可证快照缺少 packages")
    rows: list[dict[str, str]] = []
    for item in packages:
        if not isinstance(item, dict) or tuple(item) != FIELDS:
            raise RuntimeError("许可证快照字段不匹配")
        rows.append({field: str(item[field]) for field in FIELDS})
    return rows


def _render(rows: list[dict[str, str]]) -> str:
    return json.dumps({"packages": rows}, indent=2, ensure_ascii=False) + "\n"


def self_test() -> None:
    if not expression_allowed("MIT"):
        raise RuntimeError("MIT 应被允许")
    if not expression_allowed("Apache-2.0 OR BSD-2-Clause"):
        raise RuntimeError("OR 表达式应被允许")
    if not expression_allowed("(MIT OR CC0-1.0)"):
        raise RuntimeError("括号 OR 表达式应被允许")
    if expression_allowed("GPL-3.0-only"):
        raise RuntimeError("GPL-3.0-only 不应被允许")
    if expression_allowed("MIT AND GPL-3.0-only"):
        raise RuntimeError("包含 GPL 的 AND 不应被允许")
    if expression_allowed(""):
        raise RuntimeError("空许可证不应被允许")
    if PENDING["psycopg"] != "LGPL-3.0-only" or "psycopg" not in PENDING:
        raise RuntimeError("psycopg 必须保持 LGPL-3.0-only 待评审")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if (
            "--self-test" in args
            or "--self-test-only" in args
            or "--check" in args
            or "--write" in args
        ):
            self_test()
        else:
            self_test()
        if "--self-test-only" in args:
            print("python license self-test ok")
            return 0
        rows = collect()
        rendered = _render(rows)
        if "--write" in args:
            INVENTORY.parent.mkdir(parents=True, exist_ok=True)
            INVENTORY.write_text(rendered, encoding="utf-8")
            print(f"wrote {INVENTORY}")
            return 0
        current = _load(INVENTORY)
        if current != rows:
            sys.stderr.write("Python 许可证快照与已安装元数据不一致\n")
            sys.stderr.write(_render(current))
            sys.stderr.write(rendered)
            return 1
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    pending = [row["name"] for row in rows if row["review"] == "pending"]
    print("python licenses ok; pending=" + ",".join(pending))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
