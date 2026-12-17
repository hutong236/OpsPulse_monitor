"""进程配置。只接受环境变量，不自动读取 .env 文件。"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["local", "test", "stage", "prod"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OPSPULSE_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: AppEnv = "local"
    log_level: LogLevel = "INFO"
    database_url: str | None = None
    db_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    business_tz: str = "Asia/Shanghai"
    expose_docs: bool = False
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    worker_tick_seconds: float = Field(default=1.0, gt=0, le=60)

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned == "":
            return None
        lowered = cleaned.lower()
        if "sqlite" in lowered:
            raise ValueError("禁止使用 SQLite")
        if not lowered.startswith("postgresql+psycopg://"):
            raise ValueError("仅支持 postgresql+psycopg://")
        return cleaned

    @field_validator("business_tz")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("未知时区") from exc
        return value

    def __repr__(self) -> str:
        flag = "set" if self.database_url else "unset"
        return f"Settings(app_env={self.app_env!r}, database_url={flag})"


@lru_cache
def get_settings() -> Settings:
    return Settings()
