"""统一错误体：code、message、request_id、details。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.failures import AppError
from app.core.request_id import request_id_ctx

logger = logging.getLogger("opspulse.errors")

_STATUS_CODES = {
    400: "MALFORMED_JSON",
    401: "AUTH_REQUIRED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "VERSION_CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    428: "PRECONDITION_REQUIRED",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    502: "UPSTREAM_ERROR",
    503: "SERVICE_UNAVAILABLE",
    504: "UPSTREAM_TIMEOUT",
}

_MESSAGES = {
    "MALFORMED_JSON": "请求体不是合法 JSON",
    "AUTH_REQUIRED": "需要身份认证",
    "INVALID_CREDENTIAL": "用户名或密码不正确",
    "FORBIDDEN": "没有权限执行该操作",
    "CSRF_INVALID": "跨站请求校验失败",
    "NOT_FOUND": "资源不存在",
    "METHOD_NOT_ALLOWED": "请求方法不被允许",
    "VERSION_CONFLICT": "资源版本冲突",
    "INVALID_STATE": "当前状态不允许该操作",
    "IDEMPOTENCY_CONFLICT": "幂等键与已有请求不一致",
    "PAYLOAD_TOO_LARGE": "请求体超过限制",
    "VALIDATION_ERROR": "请求参数校验失败",
    "PRECONDITION_REQUIRED": "缺少前置条件",
    "RATE_LIMITED": "请求过于频繁",
    "INTERNAL_ERROR": "服务内部错误",
    "UPSTREAM_ERROR": "上游服务失败",
    "SERVICE_UNAVAILABLE": "服务暂不可用",
    "UPSTREAM_TIMEOUT": "上游服务超时",
    "ENDPOINT_REJECTED": "目标地址未通过白名单或安全策略",
    "TLS_VERIFY_FAILED": "TLS 证书校验失败",
    "STALE_EPOCH": "检查代次已过期",
    "MAPPING_CONFLICT": "同源目标映射冲突",
    "SOURCE_CONFLICT": "逻辑来源已存在",
    "PATH_REJECTED": "配置路径超出受控目录",
    "FENCE_REJECTED": "外部写入栅栏不匹配",
    "CAS_REJECTED": "外部制品哈希与预期不一致",
    "UNKNOWN_BLOCKED": "配置状态未知，已阻断写入",
    "UNKNOWN": "外部写入结果未知，发布已阻断待人工裁决",
    "VERIFY_FAILED": "配置发布后核验失败",
    "TEMPLATE_REJECTED": "只允许受控指标模板",
    "PROMQL_REJECTED": "PromQL 未通过语法或安全校验",
    "QUERY_BUDGET": "查询超出预算",
    "CROSS_SCOPE_ASSOCIATION": "关联对象不在同一业务范围",
    "ACTIVE_REFERENCE": "资源仍有活动来源证据",
    "NAME_CONFLICT": "名称已存在",
    "BINDING_CONFLICT": "Prometheus 已绑定其他 Alertmanager",
}


def current_request_id(request: Request | None = None) -> str:
    if request is not None:
        value = getattr(request.state, "request_id", None)
        if isinstance(value, str) and value:
            return value
    value = request_id_ctx.get()
    if value:
        return value
    return "00000000-0000-4000-8000-000000000000"


def error_payload(
    *,
    code: str,
    request_id: str,
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message or _MESSAGES.get(code, "请求失败"),
        "request_id": request_id,
        "details": details or {},
    }


def error_response(
    status_code: int,
    *,
    request_id: str,
    code: str | None = None,
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    resolved = code or _STATUS_CODES.get(status_code, "INTERNAL_ERROR")
    return JSONResponse(
        status_code=status_code,
        content=error_payload(
            code=resolved,
            request_id=request_id,
            message=message,
            details=details,
        ),
    )


def _field_name(location: object) -> str:
    if not isinstance(location, (list, tuple)):
        return "body"
    parts = [str(part) for part in location if part != "body"]
    return ".".join(parts) if parts else "body"


def _validation_body(exc: RequestValidationError, request_id: str) -> tuple[int, dict[str, Any]]:
    items: list[dict[str, str]] = []
    malformed = True
    errors = exc.errors()
    if not errors:
        malformed = False
    for item in errors:
        error_type = str(item.get("type", "invalid"))
        if not error_type.startswith("json_"):
            malformed = False
        items.append({"field": _field_name(item.get("loc")), "reason": error_type})
    if malformed:
        return 400, error_payload(
            code="MALFORMED_JSON",
            request_id=request_id,
            details={"errors": items},
        )
    return 422, error_payload(
        code="VALIDATION_ERROR",
        request_id=request_id,
        details={"errors": items},
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def application_error(request: Request, exc: AppError) -> JSONResponse:
        logger.warning("app_error status=%s code=%s", exc.status_code, exc.code)
        response = error_response(
            exc.status_code,
            request_id=current_request_id(request),
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
        for key, value in exc.headers.items():
            response.headers[key] = value
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        logger.warning("http_error status=%s error_type=%s", exc.status_code, type(exc).__name__)
        return error_response(exc.status_code, request_id=current_request_id(request))

    @app.exception_handler(RequestValidationError)
    async def validation_exception(request: Request, exc: RequestValidationError) -> JSONResponse:
        status_code, payload = _validation_body(exc, current_request_id(request))
        return JSONResponse(status_code=status_code, content=payload)
