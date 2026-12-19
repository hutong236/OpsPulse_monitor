"""类型化阈值模板。标签值只走专用转义，不拼接未转义文本。"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from app.core.failures import AppError
from app.domains.rule.promql import validate_advanced_expr

METRICS = frozenset({"cpu", "memory"})
OPERATORS = (">", ">=", "<", "<=", "==")
SEVERITIES = frozenset({"P1", "P2", "P3", "P4"})
RESERVED_LABELS = frozenset(
    {
        "severity",
        "alertname",
        "platform_rule_id",
        "platform_source_id",
        "platform_resource_id",
        "__name__",
    }
)
RESERVED_ANNOTATIONS = frozenset({"platform_rule_version"})
_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def canonical_threshold(raw: str) -> str:
    try:
        value = Decimal(raw.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise _invalid("threshold", "invalid") from exc
    if not value.is_finite():
        raise _invalid("threshold", "invalid")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -4:
        raise _invalid("threshold", "range")
    if value < 0 or value > 100:
        raise _invalid("threshold", "range")
    text = format(value.quantize(Decimal("0.0001")), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def render_threshold(
    metric: str,
    operator: str,
    threshold: str,
    pairs: tuple[tuple[str, str], ...],
) -> str:
    if metric not in METRICS:
        raise _invalid("metric", "unsupported")
    if operator not in OPERATORS:
        raise _invalid("operator", "invalid")
    if not pairs:
        raise _invalid("resource_ids", "required")
    parts = [_clause(metric, operator, threshold, job, instance) for job, instance in sorted(pairs)]
    if len(parts) == 1:
        return parts[0]
    return " or ".join(f"({part})" for part in parts)


def render_compound(
    conditions: tuple[dict[str, str], ...],
    pairs: tuple[tuple[str, str], ...],
) -> str:
    """组合条件（FR-RULE-05）：AND 组合、同资源 join key=instance（设计 04:7）。

    每个 (job, instance) 资源内，各条件子句用 `and on(instance)` 连接；
    多资源子句间 `or` 连接（与 render_threshold 多资源语义一致）。
    """
    if not (2 <= len(conditions) <= 4):
        raise _invalid("conditions", "count")
    for condition in conditions:
        if condition.get("metric") not in METRICS:
            raise _invalid("conditions", "unsupported_metric")
        if condition.get("operator") not in OPERATORS:
            raise _invalid("conditions", "invalid_operator")
        canonical_threshold(_required_text("threshold", condition.get("threshold")))
    if not pairs:
        raise _invalid("resource_ids", "required")
    per_resource = []
    for job, instance in sorted(pairs):
        clauses = [
            _clause(
                condition["metric"],
                condition["operator"],
                canonical_threshold(condition["threshold"]),
                job,
                instance,
            )
            for condition in conditions
        ]
        joined = " and on(instance) ".join(clauses)
        per_resource.append(f"({joined})")
    return " or ".join(per_resource)


def document_hash(document: dict[str, Any]) -> str:
    raw = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CompiledDraft:
    scope_id: UUID
    name: str
    mode: str
    metric: str | None
    operator: str | None
    threshold: str | None
    expr: str
    for_seconds: int
    severity: str
    labels: dict[str, str]
    annotations: dict[str, str]
    aggregation_label: str | None
    enabled: bool
    resource_ids: tuple[str, ...]
    target_prom_ids: tuple[str, ...]
    conditions: list[dict[str, str]] | None = None

    def document(self) -> dict[str, Any]:
        return {
            "aggregation_label": self.aggregation_label,
            "annotations": self.annotations,
            "conditions": self.conditions,
            "enabled": self.enabled,
            "expr": self.expr,
            "for_seconds": self.for_seconds,
            "labels": self.labels,
            "metric": self.metric,
            "mode": self.mode,
            "name": self.name,
            "operator": self.operator,
            "resource_ids": list(self.resource_ids),
            "scope_id": str(self.scope_id),
            "severity": self.severity,
            "target_prom_ids": list(self.target_prom_ids),
            "threshold": self.threshold,
        }

    def content_hash(self) -> str:
        return document_hash(self.document())


def compile_draft(
    *,
    scope_id: UUID,
    name: object,
    mode: object,
    metric: object,
    operator: object,
    threshold: object,
    expr: object,
    for_seconds: object,
    severity: object,
    labels: object,
    annotations: object,
    aggregation_label: object,
    enabled: object,
    resource_ids: list[UUID],
    target_prom_ids: list[UUID],
    pairs: tuple[tuple[str, str], ...],
    promtool: str | None,
    conditions: object = None,
) -> CompiledDraft:
    cleaned_name = _name(name)
    cleaned_mode = _mode(mode)
    cleaned_for = _for_seconds(for_seconds)
    cleaned_severity = _severity(severity)
    cleaned_labels = _mapping("labels", labels, 16, 128, RESERVED_LABELS)
    cleaned_annotations = _mapping("annotations", annotations, 8, 512, RESERVED_ANNOTATIONS)
    cleaned_aggregation = _aggregation(aggregation_label)
    cleaned_enabled = _enabled(enabled)
    resources = tuple(str(item) for item in resource_ids)
    proms = tuple(str(item) for item in target_prom_ids)
    cleaned_conditions: tuple[dict[str, str], ...] | None = None
    if cleaned_mode == "COMPOUND":
        if expr not in (None, ""):
            raise _invalid("expr", "unexpected")
        if metric is not None or operator is not None or threshold is not None:
            raise _invalid("conditions", "unexpected")
        # 兼容 dict 与 pydantic 模型两种入参（API 层传模型实例）。
        raw_conditions = [
            item if isinstance(item, dict) else vars(item)
            for item in (conditions if isinstance(conditions, list) else [])
        ]
        cleaned_conditions = tuple(
            {
                "metric": _metric(item.get("metric")),
                "operator": _operator(item.get("operator")),
                "threshold": canonical_threshold(
                    _required_text("threshold", item.get("threshold"))
                ),
            }
            for item in raw_conditions
        )
        canonical = render_compound(cleaned_conditions, pairs)
        return CompiledDraft(
            scope_id,
            cleaned_name,
            cleaned_mode,
            None,
            None,
            None,
            canonical,
            cleaned_for,
            cleaned_severity,
            cleaned_labels,
            cleaned_annotations,
            cleaned_aggregation,
            cleaned_enabled,
            resources,
            proms,
            conditions=list(cleaned_conditions) if cleaned_conditions else None,
        )
    if cleaned_mode == "THRESHOLD":
        if expr not in (None, ""):
            raise _invalid("expr", "unexpected")
        cleaned_metric = _metric(metric)
        cleaned_operator = _operator(operator)
        cleaned_threshold = canonical_threshold(_required_text("threshold", threshold))
        canonical = render_threshold(cleaned_metric, cleaned_operator, cleaned_threshold, pairs)
        return CompiledDraft(
            scope_id,
            cleaned_name,
            cleaned_mode,
            cleaned_metric,
            cleaned_operator,
            cleaned_threshold,
            canonical,
            cleaned_for,
            cleaned_severity,
            cleaned_labels,
            cleaned_annotations,
            cleaned_aggregation,
            cleaned_enabled,
            resources,
            proms,
        )
    if metric is not None or operator is not None or threshold is not None:
        raise _invalid("expr", "unexpected")
    canonical_expr = _required_text("expr", expr).strip()
    validate_advanced_expr(canonical_expr, promtool)
    return CompiledDraft(
        scope_id,
        cleaned_name,
        cleaned_mode,
        None,
        None,
        None,
        canonical_expr,
        cleaned_for,
        cleaned_severity,
        cleaned_labels,
        cleaned_annotations,
        cleaned_aggregation,
        cleaned_enabled,
        resources,
        proms,
    )


def diff_documents(left: dict[str, Any], right: dict[str, Any]) -> list[dict[str, str | None]]:
    changes: list[dict[str, str | None]] = []
    for key in sorted(set(left) | set(right)):
        before = _canon(left.get(key))
        after = _canon(right.get(key))
        if before != after:
            changes.append({"field": key, "left": before, "right": after})
    return changes


def _clause(metric: str, operator: str, threshold: str, job: str, instance: str) -> str:
    selector = f'job="{escape_label(job)}",instance="{escape_label(instance)}"'
    if metric == "cpu":
        left = (
            "100 * (1 - avg by(job, instance)(rate(node_cpu_seconds_total"
            f'{{mode="idle",{selector}}}[5m])))'
        )
    else:
        left = (
            "100 * (1 - ("
            f"node_memory_MemAvailable_bytes{{{selector}}} / "
            f"(node_memory_MemTotal_bytes{{{selector}}} > 0)))"
        )
    return f"{left} {operator} {threshold}"


def _canon(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _name(value: object) -> str:
    if not isinstance(value, str):
        raise _invalid("name", "invalid")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 128 or any(ord(char) < 32 for char in cleaned):
        raise _invalid("name", "invalid")
    return cleaned


def _mode(value: object) -> str:
    if value not in {"THRESHOLD", "PROMQL", "COMPOUND"}:
        raise _invalid("mode", "invalid")
    return str(value)


def _for_seconds(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _invalid("for_seconds", "invalid")
    if value < 0 or value > 86400:
        raise _invalid("for_seconds", "range")
    return value


def _severity(value: object) -> str:
    if not isinstance(value, str) or value not in SEVERITIES:
        raise _invalid("severity", "invalid")
    return value


def _enabled(value: object) -> bool:
    if not isinstance(value, bool):
        raise _invalid("enabled", "invalid")
    return value


def _metric(value: object) -> str:
    if not isinstance(value, str) or value not in METRICS:
        raise _invalid("metric", "unsupported")
    return value


def _operator(value: object) -> str:
    if not isinstance(value, str) or value not in OPERATORS:
        raise _invalid("operator", "invalid")
    return value


def _required_text(field: str, value: object) -> str:
    if not isinstance(value, str) or value.strip() == "":
        raise _invalid(field, "required")
    return value


def _aggregation(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid("aggregation_label", "invalid")
    cleaned = value.strip()
    if cleaned == "":
        return None
    if _KEY.fullmatch(cleaned) is None or cleaned in RESERVED_LABELS:
        raise _invalid("aggregation_label", "invalid")
    return cleaned


def _mapping(
    field: str,
    value: object,
    limit: int,
    value_limit: int,
    reserved: frozenset[str],
) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _invalid(field, "invalid")
    if len(value) > limit:
        raise _invalid(field, "range")
    cleaned: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or _KEY.fullmatch(key) is None or key in reserved:
            reason = "reserved" if isinstance(key, str) and key in reserved else "invalid"
            raise _invalid(field, reason)
        if not isinstance(item, str) or item == "" or len(item) > value_limit:
            raise _invalid(field, "invalid")
        if any(ord(char) < 32 and char not in "\t" for char in item):
            raise _invalid(field, "invalid")
        cleaned[key] = item
    return cleaned


def _invalid(field: str, reason: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": reason}]},
    )
