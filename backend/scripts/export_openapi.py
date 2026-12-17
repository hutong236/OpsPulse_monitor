"""导出或校验机器可读 OpenAPI。连续两次生成必须字节一致。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.api.openapi_export import render_openapi

TARGET = Path(__file__).resolve().parents[1] / "openapi" / "openapi.json"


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
            sys.stderr.write("OpenAPI 产物与重新生成结果不一致\n")
            return 1
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(first, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
