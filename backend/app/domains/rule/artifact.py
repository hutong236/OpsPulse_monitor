"""全量托管 Prometheus 规则制品。哈希与标记都由规范化内容决定。"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.failures import AppError
from app.domains.rule.promql import resolve_promtool

EMPTY_HASH = hashlib.sha256(b"").hexdigest()
GROUP_NAME = "opspulse_managed"


@dataclass(frozen=True)
class ManagedRule:
    alertname: str
    expr: str
    for_seconds: int
    labels: dict[str, str]
    annotations: dict[str, str]
    rule_id: str
    version_id: str
    number: int
    severity: str
    name: str


@dataclass(frozen=True)
class RenderedArtifact:
    yaml_text: str
    sha256: str
    marker: str
    manifest: dict[str, Any]

    @property
    def content(self) -> bytes:
        return self.yaml_text.encode("utf-8")


def render_rules(rules: list[ManagedRule]) -> RenderedArtifact:
    ordered = tuple(sorted(rules, key=lambda item: (item.alertname, item.version_id)))
    marker = _marker(ordered)
    lines = ["groups:", f"- name: {GROUP_NAME}", "  rules:"]
    if not ordered:
        lines.append("    []")
    for rule in ordered:
        labels = _labels(rule)
        annotations = _annotations(rule, marker)
        lines.append(f"  - alert: {_quote(rule.alertname)}")
        lines.append(f"    expr: {_quote(rule.expr)}")
        lines.append(f"    for: {rule.for_seconds}s")
        lines.append("    labels:")
        for key in sorted(labels):
            lines.append(f"      {key}: {_quote(labels[key])}")
        lines.append("    annotations:")
        for key in sorted(annotations):
            lines.append(f"      {key}: {_quote(annotations[key])}")
    yaml_text = "\n".join(lines) + "\n"
    digest = hashlib.sha256(yaml_text.encode("utf-8")).hexdigest()
    manifest = {
        "marker": marker,
        "rules": [
            {
                "alertname": rule.alertname,
                "expr": rule.expr,
                "for_seconds": rule.for_seconds,
                "number": rule.number,
                "rule_id": rule.rule_id,
                "severity": rule.severity,
                "version_id": rule.version_id,
            }
            for rule in ordered
        ],
    }
    return RenderedArtifact(yaml_text, digest, marker, manifest)


def parse_managed_yaml(text: str) -> tuple[str, list[dict[str, str]]] | None:
    """只解析本模块写出的制品。无法识别时返回 None。"""
    lines = text.splitlines()
    if len(lines) < 3 or lines[0] != "groups:" or lines[1] != f"- name: {GROUP_NAME}":
        return None
    if lines[2] != "  rules:":
        return None
    if len(lines) == 4 and lines[3] == "    []":
        return "", []
    rules: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    section: str | None = None
    for line in lines[3:]:
        if line.startswith("  - alert: "):
            if current is not None:
                rules.append(current)
            current = {"alert": _unquote(line.split(": ", 1)[1])}
            section = None
            continue
        if current is None:
            return None
        if line.startswith("    expr: "):
            current["expr"] = _unquote(line.split(": ", 1)[1])
            section = None
            continue
        if line.startswith("    for: ") and line.endswith("s"):
            current["for"] = line.removeprefix("    for: ").removesuffix("s")
            section = None
            continue
        if line == "    labels:":
            section = "labels"
            continue
        if line == "    annotations:":
            section = "annotations"
            continue
        if section and line.startswith("      ") and ": " in line:
            key, raw = line.strip().split(": ", 1)
            current[f"{section}.{key}"] = _unquote(raw)
            continue
        return None
    if current is not None:
        rules.append(current)
    markers = {item.get("annotations.opspulse_release_hash", "") for item in rules}
    if len(markers) != 1:
        return None
    marker = markers.pop()
    if len(marker) != 64:
        return None
    return marker, rules


def prometheus_rules_body(yaml_text: str) -> bytes:
    """把本模块制品转成 Prometheus `/api/v1/rules` 的成功响应。"""
    parsed = parse_managed_yaml(yaml_text)
    rules: list[dict[str, Any]] = []
    if parsed is not None:
        _marker, rows = parsed
        for item in rows:
            labels = {
                key.removeprefix("labels."): value
                for key, value in item.items()
                if key.startswith("labels.")
            }
            notes = {
                key.removeprefix("annotations."): value
                for key, value in item.items()
                if key.startswith("annotations.")
            }
            rules.append(
                {
                    "state": "firing" if int(item["for"]) == 0 else "inactive",
                    "name": item["alert"],
                    "query": item["expr"],
                    "duration": int(item["for"]),
                    "labels": labels,
                    "annotations": notes,
                    "type": "alerting",
                }
            )
    payload = {"status": "success", "data": {"groups": [{"name": GROUP_NAME, "rules": rules}]}}
    return json.dumps(payload).encode("utf-8")


def rules_match(body: bytes, artifact: RenderedArtifact) -> bool | None:
    """True 匹配，False 明确不符，None 响应无法确认。"""
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("status") != "success":
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    groups = data.get("groups")
    if not isinstance(groups, list):
        return None
    loaded: list[dict[str, Any]] = []
    for group in groups:
        if not isinstance(group, dict) or group.get("name") != GROUP_NAME:
            continue
        rows = group.get("rules")
        if not isinstance(rows, list):
            return None
        loaded.extend(item for item in rows if isinstance(item, dict))
    expected = artifact.manifest["rules"]
    if not isinstance(expected, list):
        return None
    if len(loaded) != len(expected):
        return False
    by_name = {str(item.get("name")): item for item in loaded}
    if len(by_name) != len(loaded):
        return False
    for rule in expected:
        if not isinstance(rule, dict):
            return None
        found = by_name.get(str(rule["alertname"]))
        if found is None:
            return False
        if str(found.get("query")) != str(rule["expr"]):
            return False
        if _duration(found.get("duration")) != int(rule["for_seconds"]):
            return False
        labels = found.get("labels") if isinstance(found.get("labels"), dict) else {}
        notes = found.get("annotations") if isinstance(found.get("annotations"), dict) else {}
        if str(labels.get("platform_rule_id")) != str(rule["rule_id"]):
            return False
        if str(notes.get("platform_rule_version")) != str(rule["number"]):
            return False
        if str(notes.get("opspulse_release_hash")) != artifact.marker:
            return False
    return True


def check_rules(yaml_text: str, promtool_path: str) -> None:
    binary = resolve_promtool(promtool_path)
    if binary is None:
        return
    with tempfile.TemporaryDirectory(prefix="opspulse-rules-") as directory:
        path = Path(directory) / "opspulse.rules.yml"
        path.write_text(yaml_text, encoding="utf-8")
        try:
            result = subprocess.run(
                [binary, "check", "rules", str(path)],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AppError(503, "SERVICE_UNAVAILABLE", "promtool 不可用") from exc
    if result.returncode != 0:
        raise AppError(422, "PROMQL_REJECTED", details={"reason": "promtool"})


def release_document(clusters: list[dict[str, str]]) -> tuple[str, str]:
    body = {
        "format": "opspulse.rule-release.v1",
        "clusters": sorted(clusters, key=lambda item: item["prom_id"]),
    }
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def _marker(rules: tuple[ManagedRule, ...]) -> str:
    payload = [
        {
            "alertname": rule.alertname,
            "annotations": _annotations(rule, ""),
            "expr": rule.expr,
            "for_seconds": rule.for_seconds,
            "labels": _labels(rule),
            "number": rule.number,
            "rule_id": rule.rule_id,
            "severity": rule.severity,
            "version_id": rule.version_id,
        }
        for rule in rules
    ]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _labels(rule: ManagedRule) -> dict[str, str]:
    labels = dict(rule.labels)
    labels["severity"] = rule.severity
    labels["platform_rule_id"] = rule.rule_id
    labels["opspulse_managed"] = "true"
    return labels


def _annotations(rule: ManagedRule, marker: str) -> dict[str, str]:
    notes = dict(rule.annotations)
    notes.pop("opspulse_release_hash", None)
    notes.setdefault("summary", rule.name)
    notes["platform_rule_version"] = str(rule.number)
    notes["platform_rule_version_id"] = rule.version_id
    if marker:
        notes["opspulse_release_hash"] = marker
    return notes


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _unquote(value: str) -> str:
    return str(json.loads(value))


def _duration(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None
