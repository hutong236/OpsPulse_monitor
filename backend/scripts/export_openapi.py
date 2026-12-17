"""导出或校验机器可读 OpenAPI。连续两次生成必须字节一致。"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

from app.api.openapi_export import render_openapi

TARGET = Path(__file__).resolve().parents[1] / "openapi" / "openapi.json"


def _fail_diff(existing: str, generated: str) -> int:
    diff = "".join(
        difflib.unified_diff(
            existing.splitlines(keepends=True),
            generated.splitlines(keepends=True),
            fromfile="backend/openapi/openapi.json",
            tofile="regenerated",
        )
    )
    sys.stderr.write("OpenAPI 产物与重新生成结果不一致\n")
    lines = diff.splitlines(keepends=True)
    limit = 400
    sys.stderr.write("".join(lines[:limit]))
    if len(lines) > limit:
        sys.stderr.write(f"\n... diff 截断，共 {len(lines)} 行\n")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="export_openapi")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    first = render_openapi()
    second = render_openapi()
    if first != second:
        sys.stderr.write("OpenAPI 连续生成结果不一致\n")
        return 1
    if args.check:
        existing = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if existing != first:
            return _fail_diff(existing, first)
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(first, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
