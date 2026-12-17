"""会话 Cookie。本地 HTTP 不能使用 __Host- 前缀，生产形态由配置决定。"""

from __future__ import annotations

from fastapi import Response

from app.core.config import Settings


def set_session_cookie(response: Response, settings: Settings, token: str, max_age: int) -> None:
    response.set_cookie(
        key=settings.session_cookie_name(),
        value=token,
        max_age=max_age,
        path="/",
        secure=settings.session_cookie_secure(),
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name(),
        path="/",
        secure=settings.session_cookie_secure(),
        httponly=True,
        samesite="lax",
    )
