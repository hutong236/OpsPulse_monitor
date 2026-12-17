from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_rejects_sqlite() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///tmp/opspulse.db")


def test_rejects_driverless_postgresql_url() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://opspulse:secret@127.0.0.1/opspulse")


def test_repr_hides_database_url() -> None:
    settings = Settings(database_url="postgresql+psycopg://opspulse:secret@127.0.0.1:5432/opspulse")
    rendered = repr(settings)
    assert "secret" not in rendered
    assert "database_url=set" in rendered


def test_empty_database_url_is_unset() -> None:
    settings = Settings(database_url="  ")
    assert settings.database_url is None


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValidationError):
        Settings(business_tz="Not/AZone")


def test_docs_default_off_when_env_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPSPULSE_EXPOSE_DOCS", raising=False)
    get_settings.cache_clear()
    assert get_settings().expose_docs is False
    get_settings.cache_clear()


def test_request_id_helper_accepts_only_uuid() -> None:
    from app.core.request_id import normalize_request_id

    incoming = str(uuid4()).upper()
    assert normalize_request_id(incoming) == incoming.lower()
    generated = normalize_request_id("hello\ninjected")
    assert generated != "hello\ninjected"
    assert normalize_request_id(None) != normalize_request_id(None)
