"""真实 PostgreSQL 夹具。不跳过、不替换成 SQLite。"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

BACKEND = Path(__file__).resolve().parents[1]
os.environ.setdefault("OPSPULSE_APP_ENV", "test")
os.environ.setdefault("OPSPULSE_EXPOSE_DOCS", "false")

BASE_URL = os.environ.get(
    "OPSPULSE_TEST_DATABASE_ADMIN",
    "postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432",
).rstrip("/")


def database_url(name: str) -> str:
    if not BASE_URL.startswith("postgresql+psycopg://"):
        raise RuntimeError(f"测试库必须是 postgresql+psycopg，当前为 {BASE_URL.split('://', 1)[0]}")
    return f"{BASE_URL}/{name}"


def reset_public(url: str) -> None:
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        connection.execute(text("GRANT ALL ON SCHEMA public TO public"))
    engine.dispose()


def run_alembic(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["OPSPULSE_DATABASE_URL"] = url
    env["OPSPULSE_APP_ENV"] = "test"
    env["PYTHONPATH"] = str(BACKEND)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def public_tables(url: str) -> list[str]:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
        ).scalars()
        names = list(rows)
    engine.dispose()
    return names


@pytest.fixture(scope="session")
def migrated_database_url() -> Iterator[str]:
    url = database_url("opspulse_test")
    reset_public(url)
    run_alembic(url, "upgrade", "head")
    yield url


@pytest.fixture()
def migrate_database_url() -> Iterator[str]:
    url = database_url("opspulse_migrate")
    reset_public(url)
    yield url
