"""Alembic 环境。只连接调用方给出的 PostgreSQL，不生成离线 SQL。"""

from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings

config = context.config


def _database_url() -> str:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("OPSPULSE_DATABASE_URL 未设置，拒绝连接占位库或非 PostgreSQL")
    # ConfigParser 会把 % 当插值。口令里的百分号必须先转义。
    return settings.database_url.replace("%", "%%")


def run_migrations_offline() -> None:
    raise RuntimeError("已禁用 Alembic 离线 SQL 模式；迁移必须连接真实 PostgreSQL")


def run_migrations_online() -> None:
    config.set_main_option("sqlalchemy.url", _database_url())
    section = config.get_section(config.config_ini_section, {})
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
