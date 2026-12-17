"""从请求解析引擎、来源、Origin 与 CSRF。不把 Request 传进领域层。"""

from __future__ import annotations

from uuid import UUID

from fastapi import Request
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal
from app.domains.identity.service import LiveSession, authenticate, record_csrf_denied
from app.domains.identity.tokens import matches


def current_settings(request: Request) -> Settings:
    return request.app.state.settings


def current_engine(request: Request) -> Engine:
    engine = request.app.state.engine
    if engine is None:
        raise AppError(503, "SERVICE_UNAVAILABLE", "数据库未配置")
    return engine


def request_uuid(request: Request) -> UUID:
    raw = getattr(request.state, "request_id", None)
    try:
        return UUID(str(raw))
    except ValueError:
        return UUID("00000000-0000-4000-8000-000000000000")


def client_source(request: Request) -> str:
    host = request.client.host if request.client and request.client.host else "unknown"
    cleaned = host.strip() or "unknown"
    return cleaned[:64]


def require_origin(request: Request, settings: Settings, *, allow_fetch_site: bool = False) -> None:
    origin = request.headers.get("origin")
    if origin is not None:
        if origin not in settings.origin_allowlist():
            raise AppError(403, "CSRF_INVALID")
        return
    site = request.headers.get("sec-fetch-site")
    if allow_fetch_site and site in {"same-origin", "same-site"}:
        return
    raise AppError(403, "CSRF_INVALID")


def presented_csrf(request: Request, body_token: str | None = None) -> str | None:
    header = request.headers.get("x-csrf-token")
    if header and body_token and header != body_token:
        raise AppError(403, "CSRF_INVALID")
    return header or body_token


def require_user(request: Request, *, write: bool) -> Principal:
    settings = current_settings(request)
    engine = current_engine(request)
    live = _live_user(request, settings, engine)
    if write:
        _enforce_write_csrf(request, settings, engine, live)
    if live.principal is None:
        raise AppError(401, "AUTH_REQUIRED")
    return live.principal


def require_live_user(request: Request, *, write: bool) -> LiveSession:
    settings = current_settings(request)
    engine = current_engine(request)
    live = _live_user(request, settings, engine)
    if write:
        _enforce_write_csrf(request, settings, engine, live)
    return live


def _live_user(request: Request, settings: Settings, engine: Engine) -> LiveSession:
    token = request.cookies.get(settings.session_cookie_name())
    live = authenticate(engine, settings, token)
    if live is None or live.principal is None:
        raise AppError(401, "AUTH_REQUIRED")
    return live


def _enforce_write_csrf(
    request: Request,
    settings: Settings,
    engine: Engine,
    live: LiveSession,
) -> None:
    try:
        require_origin(request, settings)
        if not matches(live.csrf_hash, presented_csrf(request)):
            raise AppError(403, "CSRF_INVALID")
    except AppError as exc:
        if exc.code == "CSRF_INVALID":
            record_csrf_denied(
                engine,
                principal=live.principal,
                request_id=request_uuid(request),
                source=client_source(request),
            )
        raise
