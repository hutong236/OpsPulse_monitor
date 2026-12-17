from __future__ import annotations

import os
import subprocess
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.conftest import BACKEND, public_tables, run_alembic


def test_upgrade_downgrade_upgrade_roundtrip(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    assert public_tables(migrate_database_url) == ["alembic_version", "platform_schema_meta"]
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        marker = connection.execute(text("SELECT count(*) FROM platform_schema_meta")).scalar()
        server = connection.execute(text("SELECT version()")).scalar()
    engine.dispose()
    assert version == "0001_platform_schema"
    assert marker == 1
    assert "PostgreSQL" in str(server)
    assert str(server).split()[1].startswith("16.")

    with create_engine(migrate_database_url, poolclass=NullPool).begin() as connection:
        connection.execute(text("CREATE TABLE preserve_me (id integer PRIMARY KEY)"))

    run_alembic(migrate_database_url, "downgrade", "base")
    assert "platform_schema_meta" not in public_tables(migrate_database_url)
    assert "preserve_me" in public_tables(migrate_database_url)
    assert "alembic_version" in public_tables(migrate_database_url)

    run_alembic(migrate_database_url, "upgrade", "head")
    tables = public_tables(migrate_database_url)
    assert "platform_schema_meta" in tables
    assert "preserve_me" in tables


def test_alembic_refuses_missing_database_url() -> None:
    env = os.environ.copy()
    env.pop("OPSPULSE_DATABASE_URL", None)
    env["PYTHONPATH"] = str(BACKEND)
    env["OPSPULSE_APP_ENV"] = "test"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "OPSPULSE_DATABASE_URL" in result.stderr + result.stdout


def test_alembic_refuses_offline_sql(migrate_database_url: str) -> None:
    env = os.environ.copy()
    env["OPSPULSE_DATABASE_URL"] = migrate_database_url
    env["PYTHONPATH"] = str(BACKEND)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "离线" in result.stderr + result.stdout
