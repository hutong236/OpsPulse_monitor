"""AM v2 Silence API 客户端。出站统一走 Probe（TLS/allowlist/IP-pin/拒重定向）。

对账标识：silence comment 固定为 `opspulse-maintenance:{window_id}:{target_id}`，
超时/歧义时先按该唯一标识列表匹配，命中即采纳，不盲目重建（设计 05 §5）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from app.domains.integration.policy import (
    authorize_endpoint,
    parse_allowlist,
    parse_cidrs,
)
from app.domains.integration.probe import Probe

MARKER_PREFIX = "opspulse-maintenance"
_TLS_ERRORS = {"TLS_VERIFY_FAILED", "ENDPOINT_REJECTED", "REDIRECT_REJECTED"}


@dataclass(frozen=True)
class SilenceOutcome:
    silence_id: str | None
    applied: str  # ACTIVE / FAILED / EXPIRED
    error_code: str | None
    ambiguous: bool


def management_marker(window_id: UUID, target_id: UUID) -> str:
    return f"{MARKER_PREFIX}:{window_id}:{target_id}"


def _rfc3339_utc(value: datetime) -> str:
    # 任意 offset 输入（含 DB 会话时区回读值）统一转 UTC，再拼 "Z"。
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def silence_body(
    matchers: list[dict],
    starts_at: datetime,
    ends_at: datetime,
    marker: str,
) -> bytes:
    payload = {
        "matchers": matchers,
        "startsAt": _rfc3339_utc(starts_at),
        "endsAt": _rfc3339_utc(ends_at),
        "createdBy": "OpsPulse",
        "comment": marker,
    }
    return json.dumps(payload).encode("utf-8")


class SilenceClient:
    def __init__(self, settings, probe: Probe) -> None:
        self._settings = settings
        self._probe = probe

    def _request(self, method: str, path: str, api_endpoint: str, body: bytes | None = None):
        endpoint = authorize_endpoint(
            api_endpoint,
            allowlist=parse_allowlist(self._settings.prom_allowlist),
            cidrs=parse_cidrs(self._settings.prom_allow_cidrs),
        )
        return self._probe.request(
            endpoint,
            method,
            path,
            ca_file=self._settings.prom_ca_file or None,
            timeout=self._settings.prom_http_timeout_seconds,
            body=body,
            content_type="application/json",
        )

    def create(self, api_endpoint: str, body: bytes) -> SilenceOutcome:
        response = self._request("POST", "/api/v2/silences", api_endpoint, body)
        if response.ambiguous:
            return SilenceOutcome(None, "FAILED", "UPSTREAM_TIMEOUT", True)
        if response.error_code is not None:
            code = "TLS_VERIFY_FAILED" if response.error_code in _TLS_ERRORS else "UPSTREAM_ERROR"
            return SilenceOutcome(None, "FAILED", code, False)
        # AM v2 实际返回 200 + {"silenceID": ...}（兼容旧客户端 silenceId 拼写）。
        if response.status in (200, 201):
            try:
                payload = json.loads(response.body)
            except ValueError:
                return SilenceOutcome(None, "FAILED", "BAD_RESPONSE", False)
            silence_id = payload.get("silenceID") or payload.get("silenceId")
            if isinstance(silence_id, str) and silence_id:
                return SilenceOutcome(silence_id, "ACTIVE", None, False)
            return SilenceOutcome(None, "FAILED", "BAD_RESPONSE", False)
        if response.status == 400:
            return SilenceOutcome(None, "FAILED", "INVALID_MATCHERS", False)
        return SilenceOutcome(None, "FAILED", "UPSTREAM_ERROR", False)

    def get(self, api_endpoint: str, silence_id: str) -> SilenceOutcome:
        response = self._request("GET", f"/api/v2/silences/{silence_id}", api_endpoint)
        if response.ambiguous or response.error_code is not None:
            return SilenceOutcome(silence_id, "ACTIVE", "UPSTREAM_ERROR", True)
        if response.status == 200:
            try:
                state = json.loads(response.body)["status"]["state"]
            except (ValueError, KeyError):
                return SilenceOutcome(silence_id, "ACTIVE", "BAD_RESPONSE", False)
            if state == "expired":
                return SilenceOutcome(silence_id, "EXPIRED", None, False)
            return SilenceOutcome(silence_id, "ACTIVE", None, False)
        if response.status == 404:
            return SilenceOutcome(None, "EXPIRED", None, False)
        return SilenceOutcome(silence_id, "ACTIVE", "UPSTREAM_ERROR", False)

    def expire(self, api_endpoint: str, silence_id: str) -> SilenceOutcome:
        response = self._request("DELETE", f"/api/v2/silences/{silence_id}", api_endpoint)
        if response.ambiguous:
            return SilenceOutcome(silence_id, "ACTIVE", "UPSTREAM_TIMEOUT", True)
        if response.error_code is not None:
            code = "TLS_VERIFY_FAILED" if response.error_code in _TLS_ERRORS else "UPSTREAM_ERROR"
            return SilenceOutcome(silence_id, "ACTIVE", code, False)
        if response.status in (200, 404):
            return SilenceOutcome(silence_id, "EXPIRED", None, False)
        return SilenceOutcome(silence_id, "ACTIVE", "UPSTREAM_ERROR", False)

    def find_by_marker(self, api_endpoint: str, marker: str) -> SilenceOutcome:
        """对账：列出 silences 按唯一管理标识匹配，命中即采纳，不重复创建。"""
        response = self._request("GET", "/api/v2/silences", api_endpoint)
        if response.ambiguous or response.error_code is not None:
            return SilenceOutcome(None, "FAILED", "UPSTREAM_ERROR", True)
        if response.status != 200:
            return SilenceOutcome(None, "FAILED", "UPSTREAM_ERROR", False)
        try:
            items = json.loads(response.body)
        except ValueError:
            return SilenceOutcome(None, "FAILED", "BAD_RESPONSE", False)
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or item.get("comment") != marker:
                continue
            status = (item.get("status") or {}).get("state")
            silence_id = item.get("id")
            if isinstance(silence_id, str) and silence_id:
                if status == "expired":
                    return SilenceOutcome(silence_id, "EXPIRED", None, False)
                return SilenceOutcome(silence_id, "ACTIVE", None, False)
        return SilenceOutcome(None, "FAILED", "NOT_FOUND", False)
