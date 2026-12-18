"""高级 PromQL 的结构校验。配置了 promtool 时再跑真实 check rules。"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.core.failures import AppError

_MAX_EXPR = 4096
_MAX_RANGE_SECONDS = 3600
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}
_OUTSIDE = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_:")
_OUTSIDE.update(" \t\r\n.+*/%^-=!~<>()[]{},")


def resolve_promtool(configured: str) -> str | None:
    cleaned = configured.strip()
    if cleaned:
        if not Path(cleaned).is_file():
            raise AppError(503, "SERVICE_UNAVAILABLE", "promtool 不可用")
        return cleaned
    found = shutil.which("promtool")
    return found or None


def validate_advanced_expr(expr: str, promtool: str | None) -> None:
    _structural(expr)
    if promtool is not None:
        _promtool(expr, promtool)


def _structural(expr: str) -> None:
    if expr == "" or len(expr) > _MAX_EXPR:
        raise _rejected()
    if any(char in expr for char in ("#", ";", "`", "$", "'")):
        raise _rejected()
    paren = brace = bracket = 0
    in_string = False
    escaped = False
    for char in expr:
        if in_string:
            if escaped:
                if char not in {"\\", '"', "n"}:
                    raise _rejected()
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == '"':
                in_string = False
                continue
            if ord(char) < 32 and char != "\t":
                raise _rejected()
            continue
        if char == '"':
            in_string = True
            continue
        if char == "\\":
            raise _rejected()
        if char not in _OUTSIDE:
            raise _rejected()
        if char == "(":
            paren += 1
        elif char == ")":
            paren -= 1
        elif char == "{":
            brace += 1
        elif char == "}":
            brace -= 1
        elif char == "[":
            bracket += 1
        elif char == "]":
            bracket -= 1
        if paren < 0 or brace < 0 or bracket < 0:
            raise _rejected()
    if in_string or escaped or paren or brace or bracket:
        raise _rejected()
    _durations(expr)


def _durations(expr: str) -> None:
    in_string = False
    escaped = False
    index = 0
    while index < len(expr):
        char = expr[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            index += 1
            continue
        if char == "[":
            end = expr.find("]", index)
            if end < 0:
                raise _rejected()
            token = expr[index + 1 : end]
            _one_duration(token)
            index = end + 1
            continue
        index += 1


def _one_duration(token: str) -> None:
    if len(token) < 2 or not token[:-1].isdigit() or token[-1] not in _UNITS:
        raise _budget()
    seconds = int(token[:-1]) * _UNITS[token[-1]]
    if seconds <= 0 or seconds > _MAX_RANGE_SECONDS:
        raise _budget()


def _promtool(expr: str, binary: str) -> None:
    quoted = json.dumps(expr)
    body = (
        "groups:\n"
        "- name: opspulse_preview\n"
        "  rules:\n"
        "  - alert: op_previewcheck\n"
        f"    expr: {quoted}\n"
        "    for: 0s\n"
        "    labels:\n"
        "      severity: P4\n"
    )
    with tempfile.TemporaryDirectory(prefix="opspulse-promtool-") as directory:
        path = Path(directory) / "preview.rules.yml"
        path.write_text(body, encoding="utf-8")
        try:
            result = subprocess.run(
                [binary, "check", "rules", str(path)],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AppError(503, "SERVICE_UNAVAILABLE", "promtool 不可用") from exc
    if result.returncode != 0:
        raise _rejected()


def _rejected() -> AppError:
    return AppError(
        422,
        "PROMQL_REJECTED",
        details={"errors": [{"field": "expr", "reason": "syntax"}]},
    )


def _budget() -> AppError:
    return AppError(
        422,
        "QUERY_BUDGET",
        details={"errors": [{"field": "expr", "reason": "exceeded"}]},
    )
