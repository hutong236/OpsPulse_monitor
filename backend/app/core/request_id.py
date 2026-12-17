"""请求 ID。只接受 UUID，避免把任意请求头写进日志。"""

from __future__ import annotations

import re
from contextvars import ContextVar
from uuid import uuid4

REQUEST_ID_HEADER = "X-Request-ID"
_UUID_TEXT = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def normalize_request_id(incoming: str | None) -> str:
    if incoming is None:
        return str(uuid4())
    candidate = incoming.strip().lower()
    if _UUID_TEXT.fullmatch(candidate):
        return candidate
    return str(uuid4())
