"""只读预览。事务外查询已授权 Prometheus，空样本不是 0。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.integration.probe import Probe
from app.domains.resource.query import QuerySlot, authorize_query

_MAX_SERIES = 8


def evaluate(
    probe: Probe,
    settings: Settings,
    proms: list[dict[str, Any]],
    expr: str,
) -> dict[str, Any]:
    samples: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    saw_success = False
    saw_error = False
    with QuerySlot(settings.prom_query_concurrency):
        for prom in proms:
            if prom["status"] == "DISABLED":
                saw_error = True
                warnings.append({"code": "PROMETHEUS_DISABLED", "message": "集群已停用，未查询"})
                continue
            try:
                endpoint = authorize_query(settings, str(prom["query_endpoint"]))
            except AppError:
                saw_error = True
                warnings.append({"code": "ENDPOINT_REJECTED", "message": "集群地址未通过校验"})
                continue
            path = "/api/v1/query?" + urlencode({"query": expr})
            response = probe.request(
                endpoint,
                "GET",
                path,
                ca_file=settings.prom_ca_file or None,
                timeout=settings.prom_query_timeout_seconds,
            )
            if response.error_code or response.status != 200:
                saw_error = True
                warnings.append({"code": "UPSTREAM_ERROR", "message": "Prometheus 查询失败"})
                continue
            parsed = _parse(response.body, prom["id"])
            if parsed is None:
                saw_error = True
                warnings.append({"code": "UPSTREAM_ERROR", "message": "Prometheus 响应无法解析"})
                continue
            saw_success = True
            samples.extend(parsed)
    samples.sort(key=_sample_key)
    if len(samples) > _MAX_SERIES:
        samples = samples[:_MAX_SERIES]
        warnings.append({"code": "SAMPLE_TRUNCATED", "message": "样本已截断"})
    finite = [item for item in samples if _finite(item["value"])]
    if finite:
        state = "OK"
    elif saw_success and not saw_error:
        state = "NO_DATA"
        warnings.append({"code": "NO_DATA", "message": "Prometheus 没有返回样本，这不是正常值"})
    elif saw_success:
        state = "NO_DATA"
        warnings.append({"code": "NO_DATA", "message": "Prometheus 没有返回样本，这不是正常值"})
    else:
        state = "UNAVAILABLE"
        if not warnings:
            warnings.append({"code": "NO_PROMETHEUS", "message": "没有可查询的集群"})
    return {"sample_state": state, "samples": finite if state == "OK" else [], "warnings": warnings}


def _sample_key(item: dict[str, Any]) -> tuple[str, str]:
    labels = json.dumps(item["labels"], sort_keys=True)
    return str(item["prom_id"]), labels


def _parse(body: bytes, prom_id: UUID) -> list[dict[str, Any]] | None:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("status") != "success":
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("resultType") != "vector":
        return None
    rows = data.get("result")
    if not isinstance(rows, list):
        return None
    found: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        metric = item.get("metric")
        value = item.get("value")
        if not isinstance(metric, dict) or not isinstance(value, list) or len(value) < 2:
            continue
        try:
            observed = datetime.fromtimestamp(float(value[0]), UTC)
        except (TypeError, ValueError, OverflowError, OSError):
            continue
        labels = {
            str(key): str(item_value)
            for key, item_value in metric.items()
            if isinstance(key, str) and isinstance(item_value, str)
        }
        found.append(
            {
                "prom_id": prom_id,
                "labels": labels,
                "value": str(value[1]),
                "observed_at": observed,
            }
        )
    return found


def _finite(value: str) -> bool:
    try:
        number = float(value)
    except ValueError:
        return False
    return number == number and number not in {float("inf"), float("-inf")}
