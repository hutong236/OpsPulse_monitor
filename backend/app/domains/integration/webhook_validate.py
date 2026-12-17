"""Alertmanager Webhook v4 整批校验。不写库，不记录正文。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from app.core.failures import AppError

_TIME = (
    r"^(?P<date>\d{4}-\d{2}-\d{2})T(?P<hms>\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<frac>\d{1,9}))?(?P<tz>Z|[+-]\d{2}:\d{2})$"
)
MAX_LABELS = 128
MAX_KEY_BYTES = 128
MAX_VALUE_BYTES = 4096
GENERATOR_STORED = 2048
SEVERITY_STORED = 128
_KNOWN_SEVERITY = frozenset({"P1", "P2", "P3", "P4"})


@dataclass(frozen=True)
class ParsedAlert:
    status: str
    labels: dict[str, str]
    annotations: dict[str, str]
    starts_at: datetime
    starts_at_exact: str
    starts_sub_micro: bool
    ends_at: datetime | None
    ends_at_exact: str | None
    ends_sub_micro: bool
    fingerprint: str | None
    generator_url: str | None
    original_severity: str | None
    severity: str
    truncation_flags: tuple[str, ...]
    field_truncations: tuple[dict[str, int | str], ...]


@dataclass(frozen=True)
class ParsedBatch:
    payload: dict[str, Any]
    alerts: tuple[ParsedAlert, ...]
    truncated_count: int
    group_key: str | None
    receiver: str | None


def parse_webhook(body: bytes, *, max_bytes: int, max_alerts: int) -> ParsedBatch:
    if len(body) > max_bytes:
        raise _too_large("body")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _malformed() from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _malformed() from exc
    if not isinstance(payload, dict):
        raise _invalid("body", "type")
    version = payload.get("version")
    if version != "4":
        raise _invalid("version", "version")
    alerts = payload.get("alerts")
    if not isinstance(alerts, list):
        raise _invalid("alerts", "type")
    if len(alerts) > max_alerts:
        raise _too_large("alerts")
    truncated = _truncated_count(payload.get("truncatedAlerts", 0))
    if truncated == 0 and len(alerts) == 0:
        raise _invalid("alerts", "empty")
    group_key = _optional_text(payload.get("groupKey"), "groupKey", 1024)
    receiver = _optional_text(payload.get("receiver"), "receiver", 256)
    parsed = tuple(_alert(item, index) for index, item in enumerate(alerts))
    return ParsedBatch(
        payload=payload,
        alerts=parsed,
        truncated_count=truncated,
        group_key=group_key,
        receiver=receiver,
    )


def _alert(item: object, index: int) -> ParsedAlert:
    field = f"alerts.{index}"
    if not isinstance(item, dict):
        raise _invalid(field, "type")
    status_raw = item.get("status")
    if status_raw == "firing":
        status = "FIRING"
    elif status_raw == "resolved":
        status = "RESOLVED"
    else:
        raise _invalid(f"{field}.status", "status")
    labels = _string_map(item.get("labels"), f"{field}.labels")
    annotations = _string_map(item.get("annotations", {}), f"{field}.annotations")
    starts_exact = item.get("startsAt")
    if not isinstance(starts_exact, str) or starts_exact == "":
        raise _invalid(f"{field}.startsAt", "required")
    starts_at, starts_sub = _timestamp(starts_exact, f"{field}.startsAt")
    ends_at, ends_exact, ends_sub = _ends(item.get("endsAt"), status, field)
    fingerprint = _fingerprint(item.get("fingerprint"), f"{field}.fingerprint")
    generator, generator_flag, generator_meta = _generator(item.get("generatorURL"))
    original, stored_severity, severity_flag, severity_meta = _severity(labels.get("severity"))
    flags: list[str] = []
    metas: list[dict[str, int | str]] = []
    if starts_sub:
        flags.append("STARTS_AT_SUB_MICRO")
    if ends_sub:
        flags.append("ENDS_AT_SUB_MICRO")
    if generator_flag:
        flags.append("GENERATOR_URL")
        metas.append(generator_meta)
    if severity_flag:
        flags.append("ORIGINAL_SEVERITY")
        metas.append(severity_meta)
    return ParsedAlert(
        status=status,
        labels=labels,
        annotations=annotations,
        starts_at=starts_at,
        starts_at_exact=starts_exact,
        starts_sub_micro=starts_sub,
        ends_at=ends_at,
        ends_at_exact=ends_exact,
        ends_sub_micro=ends_sub,
        fingerprint=fingerprint,
        generator_url=generator,
        original_severity=original,
        severity=stored_severity,
        truncation_flags=tuple(flags),
        field_truncations=tuple(metas),
    )


def _string_map(value: object, field: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise _invalid(field, "type")
    if len(value) > MAX_LABELS:
        raise _too_large(field)
    cleaned: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or key == "":
            raise _invalid(field, "type")
        if len(key.encode("utf-8")) > MAX_KEY_BYTES:
            raise _too_large(field)
        if not isinstance(item, str):
            raise _invalid(field, "type")
        if len(item.encode("utf-8")) > MAX_VALUE_BYTES:
            raise _too_large(field)
        cleaned[key] = item
    return cleaned


def _timestamp(value: str, field: str) -> tuple[datetime, bool]:
    matched = re.fullmatch(_TIME, value)
    if matched is None:
        reason = "precision" if _too_precise(value) else "timestamp"
        raise _invalid(field, reason)
    frac = matched.group("frac") or ""
    micro = int(frac.ljust(6, "0")[:6]) if frac else 0
    try:
        naive = datetime.fromisoformat(f"{matched.group('date')}T{matched.group('hms')}")
    except ValueError as exc:
        raise _invalid(field, "timestamp") from exc
    tz_text = matched.group("tz")
    if tz_text == "Z":
        tzinfo = UTC
    else:
        sign = 1 if tz_text[0] == "+" else -1
        hours = int(tz_text[1:3])
        minutes = int(tz_text[4:6])
        if hours > 23 or minutes > 59:
            raise _invalid(field, "timestamp")
        tzinfo = timezone(sign * timedelta(hours=hours, minutes=minutes))
    return naive.replace(microsecond=micro, tzinfo=tzinfo), len(frac) > 6


def _too_precise(value: str) -> bool:
    if "T" not in value or "." not in value:
        return False
    frac = value.split(".", 1)[1]
    digits: list[str] = []
    for char in frac:
        if char.isdigit():
            digits.append(char)
            continue
        break
    return len(digits) > 9


def _ends(value: object, status: str, field: str) -> tuple[datetime | None, str | None, bool]:
    if value is None:
        if status == "RESOLVED":
            raise _invalid(f"{field}.endsAt", "required")
        return None, None, False
    if not isinstance(value, str) or value == "":
        raise _invalid(f"{field}.endsAt", "timestamp")
    moment, sub = _timestamp(value, f"{field}.endsAt")
    if moment.year < 1970:
        if status == "RESOLVED":
            raise _invalid(f"{field}.endsAt", "timestamp")
        return None, value, sub
    return moment, value, sub


def _fingerprint(value: object, field: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 128 or any(char.isspace() for char in value):
        raise _invalid(field, "type")
    return value


def _generator(value: object) -> tuple[str | None, bool, dict[str, int | str]]:
    if value is None or value == "":
        return None, False, {}
    if not isinstance(value, str):
        raise _invalid("generatorURL", "type")
    size = len(value.encode("utf-8"))
    if size <= GENERATOR_STORED:
        return value, False, {}
    stored = value.encode("utf-8")[:GENERATOR_STORED].decode("utf-8", errors="ignore")
    return (
        stored,
        True,
        {"field": "generator_url", "original_bytes": size, "stored_bytes": len(stored.encode())},
    )


def _severity(value: str | None) -> tuple[str | None, str, bool, dict[str, int | str]]:
    if value is None:
        return None, "P2", False, {}
    if value in _KNOWN_SEVERITY:
        return value, value, False, {}
    size = len(value.encode("utf-8"))
    if size <= SEVERITY_STORED:
        return value, "P2", False, {}
    stored = value.encode("utf-8")[:SEVERITY_STORED].decode("utf-8", errors="ignore")
    return (
        stored,
        "P2",
        True,
        {
            "field": "original_severity",
            "original_bytes": size,
            "stored_bytes": len(stored.encode("utf-8")),
        },
    )


def _truncated_count(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _invalid("truncatedAlerts", "type")
    return value


def _optional_text(value: object, field: str, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid(field, "type")
    if len(value.encode("utf-8")) > limit:
        raise _invalid(field, "length")
    return value


def _malformed() -> AppError:
    return AppError(400, "MALFORMED_JSON")


def _invalid(field: str, reason: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": reason}]},
    )


def _too_large(field: str) -> AppError:
    return AppError(
        413,
        "PAYLOAD_TOO_LARGE",
        details={"errors": [{"field": field, "reason": "limit"}]},
    )
