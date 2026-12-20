"""进程配置。只接受环境变量，不自动读取 .env 文件。"""

from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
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
    session_absolute_seconds: int = Field(default=8 * 60 * 60, ge=60, le=7 * 24 * 60 * 60)
    session_idle_seconds: int = Field(default=30 * 60, ge=60, le=24 * 60 * 60)
    bootstrap_ttl_seconds: int = Field(default=10 * 60, ge=60, le=60 * 60)
    cookie_secure: bool | None = None
    allowed_origins: str = (
        "http://127.0.0.1:5173,http://localhost:5173,"
        "http://127.0.0.1:8000,http://testserver,https://testserver"
    )
    login_failure_limit: int = Field(default=5, ge=1, le=100)
    login_failure_window_seconds: int = Field(default=60, ge=1, le=3600)
    idempotency_ttl_seconds: int = Field(default=24 * 60 * 60, ge=60, le=7 * 24 * 60 * 60)
    prom_config_root: str = ""
    prom_allowlist: str = ""
    prom_allow_cidrs: str = ""
    prom_ca_file: str = ""
    prom_http_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    prom_query_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    prom_query_concurrency: int = Field(default=4, ge=1, le=32)
    promtool_path: str = ""
    prom_verify_attempts: int = Field(default=20, ge=1, le=60)
    prom_verify_interval_seconds: float = Field(default=0.5, ge=0, le=5)
    prom_config_backend: Literal["file", "k8s"] = "file"
    k8s_verify_tls: bool = True
    k8s_namespace: str = "opspulse"
    k8s_api_server: str | None = None
    k8s_token: str | None = None
    max_webhook_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=8 * 1024 * 1024)
    max_alerts_per_batch: int = Field(default=500, ge=1, le=5000)
    raw_lease_seconds: int = Field(default=30, ge=1, le=600)
    public_base_url: str = "https://opspulse.example.invalid"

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

    @field_validator("allowed_origins")
    @classmethod
    def origin_list(cls, value: str) -> str:
        for part in value.split(","):
            item = part.strip()
            if not item:
                continue
            if item == "*" or "\n" in item or not item.startswith(("http://", "https://")):
                raise ValueError("来源必须是 http(s) origin")
            tail = item.split("://", 1)[1]
            if "/" in tail or tail == "":
                raise ValueError("来源不能包含路径")
        return value

    @field_validator("prom_config_root")
    @classmethod
    def absolute_config_root(cls, value: str) -> str:
        if value == "":
            return ""
        if not Path(value).is_absolute():
            raise ValueError("配置根目录必须是绝对路径")
        return value

    @field_validator("prom_allowlist")
    @classmethod
    def allowlist_shape(cls, value: str) -> str:
        for part in value.split(","):
            item = part.strip()
            if not item:
                continue
            if item.count(":") != 1:
                raise ValueError("白名单必须是 host:port")
            host, port_text = item.split(":", 1)
            if host == "" or not port_text.isdigit():
                raise ValueError("白名单必须是 host:port")
            port = int(port_text)
            if port < 1 or port > 65535:
                raise ValueError("白名单必须是 host:port")
        return value

    @field_validator("prom_allow_cidrs")
    @classmethod
    def cidr_shape(cls, value: str) -> str:
        for part in value.split(","):
            item = part.strip()
            if not item:
                continue
            ipaddress.ip_network(item, strict=False)
        return value

    @field_validator("public_base_url")
    @classmethod
    def public_base(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        parts = urlsplit(cleaned)
        if parts.scheme != "https" or parts.netloc == "":
            raise ValueError("公开地址必须是 https")
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("公开地址不能包含用户信息")
        if parts.path not in {"", "/"}:
            raise ValueError("公开地址不能包含路径")
        return cleaned

    @field_validator("business_tz")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("未知时区") from exc
        return value

    def origin_allowlist(self) -> frozenset[str]:
        return frozenset(part.strip() for part in self.allowed_origins.split(",") if part.strip())

    def session_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env in {"stage", "prod"}

    def session_cookie_name(self) -> str:
        if self.session_cookie_secure():
            return "__Host-opspulse"
        return "opspulse_session"

    def __repr__(self) -> str:
        flag = "set" if self.database_url else "unset"
        return f"Settings(app_env={self.app_env!r}, database_url={flag})"


@lru_cache
def get_settings() -> Settings:
    return Settings()
