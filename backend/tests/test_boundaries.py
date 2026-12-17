from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.api.models import ApiModel

BACKEND = Path(__file__).resolve().parents[1]


def _sources(relative: str) -> list[Path]:
    root = BACKEND / relative
    return [path for path in root.rglob("*.py")]


def test_domains_do_not_import_http_frameworks() -> None:
    for path in _sources("app/domains"):
        text = path.read_text(encoding="utf-8")
        assert "fastapi" not in text
        assert "starlette" not in text


def test_worker_runtime_does_not_import_fastapi() -> None:
    text = (BACKEND / "app/worker/runtime.py").read_text(encoding="utf-8")
    assert "fastapi" not in text
    assert "starlette" not in text


def test_api_models_reject_unknown_fields() -> None:
    class Echo(ApiModel):
        name: str

    with pytest.raises(ValidationError):
        Echo.model_validate({"name": "a", "extra": 1})
