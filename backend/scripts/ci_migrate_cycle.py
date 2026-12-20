"""空库迁移门禁：upgrade head → downgrade base → upgrade head → upgrade head。"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import psycopg

BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_ADMIN = "postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432"
MAINTENANCE_DBS = ("postgres", "opspulse")
READY_DBS = ("opspulse_test", "opspulse_migrate")
CYCLE_DB = "opspulse_ci_cycle"
HEAD = "0021_recipient_intake"


def _admin_base() -> str:
    return os.environ.get("OPSPULSE_TEST_DATABASE_ADMIN", DEFAULT_ADMIN).rstrip("/")


def _url(database: str) -> str:
    if not _admin_base().startswith("postgresql+psycopg://"):
        raise RuntimeError("测试库必须是 postgresql+psycopg")
    return f"{_admin_base()}/{database}"


def _libpq(database: str) -> str:
    return _url(database).replace("postgresql+psycopg://", "postgresql://", 1)


def _redact(text: str) -> str:
    return re.sub(r"://[^@/\s]+@", "://***@", text)


def _connect(database: str) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(_libpq(database), autocommit=True)


def _server_version(connection: psycopg.Connection[tuple[object, ...]]) -> str:
    row = connection.execute("SELECT version()").fetchone()
    if row is None:
        raise RuntimeError("PostgreSQL 没有返回版本")
    return str(row[0])


def _require_postgres_16(version: str) -> None:
    parts = version.split()
    if len(parts) < 2 or not parts[1].startswith("16."):
        raise RuntimeError(f"需要 PostgreSQL 16，当前为 {version}")


def _ident(name: str) -> str:
    if re.fullmatch(r"[a-z_][a-z0-9_]*", name) is None:
        raise RuntimeError(f"非法数据库名 {name}")
    return name


def _database_exists(connection: psycopg.Connection[tuple[object, ...]], name: str) -> bool:
    row = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
    return row is not None


def _drop_database(connection: psycopg.Connection[tuple[object, ...]], name: str) -> None:
    connection.execute(
        """
        SELECT pg_terminate_backend(pid)
        FROM pg_stat_activity
        WHERE datname = %s AND pid <> pg_backend_pid()
        """,
        (name,),
    )
    connection.execute(f"DROP DATABASE {_ident(name)}")


def _create_database(connection: psycopg.Connection[tuple[object, ...]], name: str) -> None:
    connection.execute(f"CREATE DATABASE {_ident(name)}")


def _maintenance() -> psycopg.Connection[tuple[object, ...]]:
    errors: list[str] = []
    for name in MAINTENANCE_DBS:
        try:
            connection = _connect(name)
        except psycopg.Error as exc:
            errors.append(_redact(str(exc)))
            continue
        _require_postgres_16(_server_version(connection))
        return connection
    raise RuntimeError("无法连接维护库：" + "; ".join(errors))


def prepare_databases() -> str:
    with _maintenance() as connection:
        version = _server_version(connection)
        for name in (*READY_DBS, CYCLE_DB):
            if _database_exists(connection, name):
                if name == CYCLE_DB:
                    _drop_database(connection, name)
                    _create_database(connection, name)
            else:
                _create_database(connection, name)
    return version


def _run_alembic(database: str, *args: str) -> None:
    env = os.environ.copy()
    env["OPSPULSE_DATABASE_URL"] = _url(database)
    env["OPSPULSE_APP_ENV"] = "test"
    env["PYTHONPATH"] = str(BACKEND)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def _tables(database: str) -> set[str]:
    with _connect(database) as connection:
        rows = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    return {str(row[0]) for row in rows}


def _versions(database: str) -> set[str]:
    with _connect(database) as connection:
        rows = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    return {str(row[0]) for row in rows}


def _user_count(database: str) -> int:
    with _connect(database) as connection:
        row = connection.execute("SELECT count(*) FROM users").fetchone()
    if row is None:
        raise RuntimeError("users 计数失败")
    return int(row[0])


def _expect_head(database: str) -> None:
    tables = _tables(database)
    missing = {
        "platform_schema_meta",
        "users",
        "prom_clusters",
        "resources",
        "resource_health",
        "resource_targets",
        "am_clusters",
        "webhook_batches",
        "raw_alerts",
        "webhook_test_receipts",
        "alert_identities",
        "alert_events",
        "alert_event_members",
        "alert_timelines",
        "rules",
        "rule_versions",
        "rule_targets",
        "rule_releases",
        "rule_release_targets",
        "alert_rule_snapshots",
        "aggregation_locks",
        "alert_notes",
        "alert_notification_intents",
        "system_settings",
    } - tables
    if missing:
        raise RuntimeError(f"upgrade head 后缺少表：{sorted(missing)}")
    versions = _versions(database)
    if versions != {HEAD}:
        raise RuntimeError(f"alembic_version 应为 {HEAD}，当前为 {sorted(versions)}")
    if _user_count(database) != 0:
        raise RuntimeError("迁移种入了用户")


def _expect_base(database: str) -> None:
    tables = _tables(database)
    leftover = {
        "platform_schema_meta",
        "users",
        "prom_clusters",
        "resources",
        "resource_health",
        "am_clusters",
        "raw_alerts",
    } & tables
    if leftover:
        raise RuntimeError(f"downgrade base 后业务表仍在：{sorted(leftover)}")


def main() -> int:
    try:
        version = prepare_databases()
    except (psycopg.Error, RuntimeError) as exc:
        sys.stderr.write(_redact(str(exc)) + "\n")
        return 1
    print(f"postgres {version}")
    _run_alembic(CYCLE_DB, "upgrade", "head")
    _expect_head(CYCLE_DB)
    _run_alembic(CYCLE_DB, "downgrade", "base")
    _expect_base(CYCLE_DB)
    _run_alembic(CYCLE_DB, "upgrade", "head")
    _expect_head(CYCLE_DB)
    _run_alembic(CYCLE_DB, "upgrade", "head")
    _expect_head(CYCLE_DB)
    print("migrate cycle ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (psycopg.Error, RuntimeError) as exc:
        sys.stderr.write(_redact(str(exc)) + "\n")
        raise SystemExit(1) from None
