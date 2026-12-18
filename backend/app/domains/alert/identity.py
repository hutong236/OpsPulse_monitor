"""身份 K 与代次比较。不使用可变显示名，不把 endsAt 当代次。"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

_EXACT = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})T(?P<hms>\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<frac>\d{1,9}))?(?P<tz>Z|[+-]\d{2}:\d{2})$"
)
_DISPLAY_LABELS = frozenset({"display_name", "resource_name", "summary", "description"})
_KNOWN = frozenset({"P1", "P2", "P3", "P4"})
RANK = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
DELAYS = (1, 5, 30, 120, 600)


def backoff_seconds(attempts: int) -> int | None:
    if attempts < 1 or attempts > len(DELAYS):
        return None
    return DELAYS[attempts - 1]


def highest_severity(values: list[str]) -> str | None:
    known = [item for item in values if item in RANK]
    if not known:
        return None
    return min(known, key=lambda item: RANK[item])


def severity_of(raw: dict[str, object]) -> tuple[str, bool, str | None]:
    labels = raw.get("labels")
    label = labels.get("severity") if isinstance(labels, dict) else None
    original = raw.get("original_severity")
    preserved = original if isinstance(original, str) and original else None
    if isinstance(label, str) and label in _KNOWN:
        return label, False, label
    if preserved is None and isinstance(label, str) and label:
        preserved = label
    stored = raw.get("severity")
    normalized = stored if isinstance(stored, str) and stored in _KNOWN else "P2"
    return normalized, True, preserved


def canonical_identity(
    fingerprint: str | None,
    labels: dict[str, str],
    resource_id: UUID | None,
) -> str:
    if fingerprint:
        return fingerprint
    stable = {key: labels[key] for key in sorted(labels) if key not in _DISPLAY_LABELS}
    if resource_id is not None:
        resource_token = str(resource_id)
    else:
        resource_token = _digest(stable)
    material = {
        "alertname": labels.get("alertname", ""),
        "labels": stable,
        "resource": resource_token,
    }
    return _digest(material)


def compare_generation(left: str, right: str) -> int:
    left_key = _generation_key(left)
    right_key = _generation_key(right)
    if left_key < right_key:
        return -1
    if left_key > right_key:
        return 1
    return 0


def display_title(labels: dict[str, str]) -> tuple[str, str | None]:
    raw_name = labels.get("alertname", "").strip()
    if raw_name == "":
        return "未命名告警", None
    return raw_name[:256], raw_name[:512]


def _digest(material: object) -> str:
    encoded = json.dumps(material, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _generation_key(exact: str) -> tuple[datetime, int]:
    matched = _EXACT.fullmatch(exact)
    if matched is None:
        raise ValueError("starts_at_exact")
    frac = matched.group("frac") or ""
    digits = frac.ljust(9, "0") if frac else "000000000"
    micro = int(digits[:6])
    extra = int(digits[6:])
    try:
        naive = datetime.fromisoformat(f"{matched.group('date')}T{matched.group('hms')}")
    except ValueError as exc:
        raise ValueError("starts_at_exact") from exc
    tz_text = matched.group("tz")
    if tz_text == "Z":
        tzinfo = UTC
    else:
        sign = 1 if tz_text[0] == "+" else -1
        hours = int(tz_text[1:3])
        minutes = int(tz_text[4:6])
        tzinfo = timezone(sign * timedelta(hours=hours, minutes=minutes))
    moment = naive.replace(microsecond=micro, tzinfo=tzinfo).astimezone(UTC)
    return moment, extra
