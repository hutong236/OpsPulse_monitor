"""会话与 CSRF 随机值。库内只保存 SHA-256。"""

from __future__ import annotations

import hashlib
import hmac
import secrets


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def matches(stored: bytes, presented: str | None) -> bool:
    if presented is None or presented == "" or len(presented) > 512:
        return False
    return hmac.compare_digest(stored, digest(presented))
