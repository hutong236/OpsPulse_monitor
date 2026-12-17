"""写操作的版本前置条件。缺失返回 428，不是 422。"""

from __future__ import annotations

from app.core.failures import AppError


def parse_if_match(value: str | None) -> int:
    if value is None:
        raise AppError(428, "PRECONDITION_REQUIRED")
    raw = value.strip()
    if raw.startswith("W/"):
        raw = raw[2:].strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    if not raw.isdigit():
        raise AppError(428, "PRECONDITION_REQUIRED")
    return int(raw)
