from __future__ import annotations

import os
import subprocess
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.conftest import BACKEND, public_tables, run_alembic

from app.domains.identity.catalog import PERMISSIONS, SYSTEM_ROLES

IDENTITY_TABLES = {
    "scopes",
    "users",
    "roles",
    "permissions",
    "user_roles",
    "role_permissions",
    "role_scopes",
    "sessions",
    "audit_logs",
    "idempotency_keys",
}
INTEGRATION_TABLES = {
    "prom_clusters",
    "integration_scopes",
    "prom_targets",
    "prom_target_mappings",
    "prom_target_health",
    "integration_checks",
    "config_artifacts",
    "cluster_config_state",
    "config_fence_events",
}
RESOURCE_TABLES = {
    "resources",
    "resource_targets",
    "resource_health",
}
ALERTMANAGER_TABLES = {
    "am_clusters",
    "am_scopes",
    "prom_am_bindings",
    "webhook_batches",
    "raw_alerts",
    "webhook_test_receipts",
}
RULE_TABLES = {
    "rules",
    "rule_versions",
    "rule_targets",
    "rule_releases",
    "rule_release_targets",
    "alert_rule_snapshots",
}
ALERT_TABLES = {
    "alert_identities",
    "alert_events",
    "alert_event_members",
    "alert_timelines",
    "alert_raw_outcomes",
}


def _assert_identity_seed(url: str) -> None:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        permissions = connection.execute(text("SELECT count(*) FROM permissions")).scalar()
        roles = connection.execute(text("SELECT count(*) FROM roles WHERE system")).scalar()
        users = connection.execute(text("SELECT count(*) FROM users")).scalar()
        quarantine = connection.execute(
            text("SELECT count(*) FROM scopes WHERE kind = 'QUARANTINE'")
        ).scalar()
    engine.dispose()
    assert permissions == len(PERMISSIONS)
    assert roles == len(SYSTEM_ROLES)
    assert users == 0
    assert quarantine == 1


def test_upgrade_downgrade_upgrade_roundtrip(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    tables = set(public_tables(migrate_database_url))
    assert "platform_schema_meta" in tables
    assert IDENTITY_TABLES <= tables
    assert INTEGRATION_TABLES <= tables
    assert RESOURCE_TABLES <= tables
    assert ALERTMANAGER_TABLES <= tables
    assert ALERT_TABLES <= tables
    assert RULE_TABLES <= tables
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        marker = connection.execute(text("SELECT count(*) FROM platform_schema_meta")).scalar()
        server = connection.execute(text("SELECT version()")).scalar()
    engine.dispose()
    assert version == "0008_rule_releases"
    assert marker == 1
    assert "PostgreSQL" in str(server)
    assert str(server).split()[1].startswith("16.")
    _assert_identity_seed(migrate_database_url)

    with create_engine(migrate_database_url, poolclass=NullPool).begin() as connection:
        connection.execute(text("CREATE TABLE preserve_me (id integer PRIMARY KEY)"))

    run_alembic(migrate_database_url, "downgrade", "base")
    downgraded = set(public_tables(migrate_database_url))
    assert "platform_schema_meta" not in downgraded
    assert IDENTITY_TABLES.isdisjoint(downgraded)
    assert INTEGRATION_TABLES.isdisjoint(downgraded)
    assert RESOURCE_TABLES.isdisjoint(downgraded)
    assert ALERTMANAGER_TABLES.isdisjoint(downgraded)
    assert ALERT_TABLES.isdisjoint(downgraded)
    assert RULE_TABLES.isdisjoint(downgraded)
    assert "preserve_me" in downgraded
    assert "alembic_version" in downgraded

    run_alembic(migrate_database_url, "upgrade", "head")
    restored = set(public_tables(migrate_database_url))
    assert "platform_schema_meta" in restored
    assert IDENTITY_TABLES <= restored
    assert INTEGRATION_TABLES <= restored
    assert RESOURCE_TABLES <= restored
    assert ALERTMANAGER_TABLES <= restored
    assert ALERT_TABLES <= restored
    assert RULE_TABLES <= restored
    assert "preserve_me" in restored
    _assert_identity_seed(migrate_database_url)


def test_repeat_upgrade_head_is_idempotent(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    run_alembic(migrate_database_url, "upgrade", "head")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        users = connection.execute(text("SELECT count(*) FROM users")).scalar()
    engine.dispose()
    assert version == "0008_rule_releases"
    assert users == 0


def test_downgrade_stops_at_platform_revision(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "head")
    run_alembic(migrate_database_url, "downgrade", "0001_platform_schema")
    tables = set(public_tables(migrate_database_url))
    assert "platform_schema_meta" in tables
    assert IDENTITY_TABLES.isdisjoint(tables)
    assert INTEGRATION_TABLES.isdisjoint(tables)
    assert RESOURCE_TABLES.isdisjoint(tables)
    assert ALERTMANAGER_TABLES.isdisjoint(tables)
    assert ALERT_TABLES.isdisjoint(tables)
    assert RULE_TABLES.isdisjoint(tables)
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    assert version == "0001_platform_schema"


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
