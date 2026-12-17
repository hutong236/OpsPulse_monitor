"""登录、注销与当前会话。"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.api.deps import (
    client_source,
    current_engine,
    current_settings,
    presented_csrf,
    request_uuid,
    require_live_user,
    require_origin,
)
from app.api.session_cookie import clear_session_cookie, set_session_cookie
from app.api.v1.schemas import CsrfModel, ErrorBody, LoginBody, PrincipalModel
from app.domains.identity.service import issue_csrf, login, logout, read_me

router = APIRouter(prefix="/auth", tags=["auth"])

_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    429: {"model": ErrorBody},
}


@router.get("/csrf", response_model=CsrfModel, operation_id="auth_csrf", responses=_ERRORS)
def csrf(request: Request) -> Response:
    settings = current_settings(request)
    require_origin(request, settings, allow_fetch_site=True)
    issued = issue_csrf(
        current_engine(request),
        settings,
        request.cookies.get(settings.session_cookie_name()),
    )
    response = Response(
        content=CsrfModel(csrf_token=issued.csrf).model_dump_json(),
        media_type="application/json",
    )
    if issued.token is not None:
        set_session_cookie(response, settings, issued.token, issued.max_age)
    return response


@router.post(
    "/login",
    response_model=PrincipalModel,
    operation_id="auth_login",
    responses=_ERRORS,
)
def login_route(body: LoginBody, request: Request) -> Response:
    settings = current_settings(request)
    require_origin(request, settings)
    result = login(
        current_engine(request),
        settings,
        cookie_token=request.cookies.get(settings.session_cookie_name()),
        csrf_presented=presented_csrf(request, body.csrf_token),
        username=body.username,
        password=body.password,
        source=client_source(request),
        request_id=request_uuid(request),
    )
    response = Response(content=_dump(PrincipalModel, result.body), media_type="application/json")
    if result.issued is not None and result.issued.token is not None:
        set_session_cookie(response, settings, result.issued.token, result.issued.max_age)
    return response


@router.post("/logout", status_code=204, operation_id="auth_logout", responses=_ERRORS)
def logout_route(request: Request) -> Response:
    settings = current_settings(request)
    live = require_live_user(request, write=True)
    logout(current_engine(request), live, request_uuid(request))
    response = Response(status_code=204)
    clear_session_cookie(response, settings)
    return response


@router.get("/me", response_model=PrincipalModel, operation_id="auth_me", responses=_ERRORS)
def me(request: Request) -> PrincipalModel:
    settings = current_settings(request)
    payload = read_me(
        current_engine(request),
        settings,
        request.cookies.get(settings.session_cookie_name()),
    )
    return PrincipalModel.model_validate(payload)


def _dump(model: type[PrincipalModel], payload: dict[str, object]) -> str:
    return model.model_validate(payload).model_dump_json()
