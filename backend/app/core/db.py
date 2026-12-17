"""同步 SQLAlchemy 引擎。API 与 Worker 各自创建，不共享连接池。"""

from __future__ import annotations

import math

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import Settings


def create_db_engine(settings: Settings, *, pool_size: int = 2) -> Engine | None:
    if not settings.database_url:
        return None
    timeout = max(1, math.ceil(settings.db_connect_timeout_seconds))
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=0,
        pool_timeout=timeout + 1,
        connect_args={
            "connect_timeout": timeout,
            "options": "-c timezone=UTC -c statement_timeout=3000",
        },
    )
