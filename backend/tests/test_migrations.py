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
    "system_settings",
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
    "notification_windows",
    "notification_stages",
    "notification_observations",
    "notification_jobs",
    "notification_attempts",
    "notification_results",
    "inbox_messages",
    "contacts",
    "channels",
    "notification_groups",
    "policy_versions",
    "topologies",
    "topo_edges",
    "topo_resources",
    "topology_nodes",
    "topo_resources",
    "topo_edges",
    "topologies",
    "maintenance_silences",
    "maintenance_windows",
    "resource_groups",
    "resource_group_members",
    "notification_policies",
    "policy_scope_versions",
    "alert_event_nodes",
    "alert_identities",
    "alert_events",
    "alert_event_members",
    "alert_timelines",
    "alert_raw_outcomes",
    "aggregation_locks",
    "alert_notes",
    "alert_notification_intents",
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
    assert version == "0021_recipient_intake"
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
    assert version == "0021_recipient_intake"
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


def test_0009_downgrade_preserves_events_and_watermarks(migrate_database_url: str) -> None:
    run_alembic(migrate_database_url, "upgrade", "0009_alert_disposal")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    scope_id = "00000000-0000-4000-8000-000000000901"
    identity_id = "00000000-0000-4000-8000-000000000902"
    event_id = "00000000-0000-4000-8000-000000000903"
    member_id = "00000000-0000-4000-8000-000000000904"
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO scopes (id, code, name, kind, enabled)
                VALUES (:id, 'mig0009', 'mig0009', 'BUSINESS', true)
                """
            ),
            {"id": scope_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO alert_events (
                    id, scope_id, source_type, title, source_key, identity_key,
                    created_severity, current_severity, lifecycle_status,
                    mapping_state, source_still_firing
                ) VALUES (
                    :id, :scope_id, 'AUTO', 'KeepMe', 'src.a', 'k-keep',
                    'P1', 'P1', 'FIRING', 'PENDING_BIND', true
                )
                """
            ),
            {"id": event_id, "scope_id": scope_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO alert_identities (
                    id, source_key, identity_key, scope_id, last_seen_at
                ) VALUES (
                    :id, 'src.a', 'k-keep', :scope_id, now()
                )
                """
            ),
            {"id": identity_id, "scope_id": scope_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO alert_event_members (
                    id, identity_id, source_key, identity_key,
                    starts_at, starts_at_exact, event_id, scope_id,
                    severity, source_state, last_received_at, labels, annotations
                ) VALUES (
                    :id, :identity_id, 'src.a', 'k-keep',
                    '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z', :event_id, :scope_id,
                    'P1', 'ACTIVE', now(), '{}'::jsonb, '{}'::jsonb
                )
                """
            ),
            {
                "id": member_id,
                "identity_id": identity_id,
                "event_id": event_id,
                "scope_id": scope_id,
            },
        )
        conn.execute(
            text(
                """
                UPDATE alert_identities
                SET mapping_state = 'PENDING_BIND',
                    bound_severity = 'P1',
                    latest_starts_at = '2026-12-18T00:00:00Z',
                    latest_starts_at_exact = '2026-12-18T00:00:00Z',
                    generation_status = 'ACTIVE',
                    current_member_id = :member_id
                WHERE id = :identity_id
                """
            ),
            {"member_id": member_id, "identity_id": identity_id},
        )
    run_alembic(migrate_database_url, "downgrade", "0008_rule_releases")
    run_alembic(migrate_database_url, "upgrade", "0009_alert_disposal")
    with engine.connect() as conn:
        event_row = (
            conn.execute(
                text("SELECT title, source_still_firing FROM alert_events WHERE id = :id"),
                {"id": event_id},
            )
            .mappings()
            .one()
        )
        wm = (
            conn.execute(
                text(
                    "SELECT latest_starts_at_exact, generation_status "
                    "FROM alert_identities WHERE id = :id"
                ),
                {"id": identity_id},
            )
            .mappings()
            .one()
        )
    engine.dispose()
    assert event_row["title"] == "KeepMe"
    assert event_row["source_still_firing"] is True
    assert wm["latest_starts_at_exact"] == "2026-12-18T00:00:00Z"
    assert wm["generation_status"] == "ACTIVE"


def test_manual_downgrade_preserves_history(migrate_database_url):
    import pytest

    run_alembic(migrate_database_url, "upgrade", "head")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO topology_nodes(id,scope_id,name)
           SELECT gen_random_uuid(),id,'gateway' FROM scopes LIMIT 1""")
        )
    with pytest.raises(subprocess.CalledProcessError) as exc:
        run_alembic(migrate_database_url, "downgrade", "0009_alert_disposal")
    assert "topology history present" in exc.value.stderr
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM topology_nodes")) == 1


def test_notification_downgrade_guard(migrate_database_url):
    import pytest

    run_alembic(migrate_database_url, "upgrade", "head")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.begin() as db:
        db.execute(text("INSERT INTO channels(kind) VALUES ('SMS')"))
    with pytest.raises(subprocess.CalledProcessError) as exc:
        run_alembic(migrate_database_url, "downgrade", "0010_manual_alerts")
    assert "notification history" in exc.value.stderr
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM channels")) == 1


def test_window_history_blocks_downgrade(migrate_database_url):
    import pytest

    run_alembic(migrate_database_url, "upgrade", "head")
    engine = create_engine(migrate_database_url, poolclass=NullPool)
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO notification_windows(scope_id,starts_at,ends_at,all_scope)
        SELECT id,now(),now()+interval '1 hour',true FROM scopes LIMIT 1""")
        )
    with pytest.raises(subprocess.CalledProcessError) as exc:
        run_alembic(migrate_database_url, "downgrade", "0011_notifications")
    assert "preserve window history" in exc.value.stderr
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM notification_windows")) == 1
