"""身份字段校验。失败不回显口令。"""

from __future__ import annotations

import re

from app.core.failures import AppError

_USERNAME = re.compile(r"^[a-z][a-z0-9._-]{2,63}$")
_CODE = re.compile(r"^[a-z][a-z0-9._-]{1,63}$")
_DENIED_PASSWORDS = frozenset(
    {
        "admin",
        "password",
        "opspulse",
        "changeme",
        "opspulse_dev_only",
        "123456",
        "12345678",
        "qwerty",
    }
)


def _invalid(field: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": "invalid"}]},
    )


def normalize_username(value: str) -> str:
    cleaned = value.strip().lower()
    if _USERNAME.fullmatch(cleaned) is None:
        raise _invalid("username")
    return cleaned


def clean_display_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 128 or any(ord(char) < 32 for char in cleaned):
        raise _invalid("display_name")
    return cleaned


def normalize_code(value: str, field: str) -> str:
    cleaned = value.strip().lower()
    if _CODE.fullmatch(cleaned) is None:
        raise _invalid(field)
    return cleaned


def assert_password(password: str, username: str) -> None:
    if (
        len(password) < 12
        or len(password) > 128
        or password.lower() in _DENIED_PASSWORDS
        or password.lower() == username.lower()
        or password == password.lower()
        or password == password.upper()
        or not any(char.isdigit() for char in password)
    ):
        raise AppError(422, "VALIDATION_ERROR", "口令不符合要求")
