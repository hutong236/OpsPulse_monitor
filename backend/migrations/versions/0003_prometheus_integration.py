"""Prometheus 集群、目标映射、检查与最小配置制品。

Revision ID: 0003_prometheus_integration
Revises: 0002_identity_rbac
Create Date: 2026-12-17

expand：只新增表。downgrade 删除本修订的对象，保留身份表。
DD-07 仍是 Proposed。本修订的文件 fence 不是生产 CAS 批准。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_prometheus_integration"
down_revision = "0002_identity_rbac"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prom_clusters",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("logical_source_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("query_endpoint", sa.Text(), nullable=False),
        sa.Column("credential_ref", sa.Text()),
        sa.Column("adapter_type", sa.Text(), nullable=False),
        sa.Column("config_locator_ref", sa.Text(), nullable=False),
        sa.Column("config_epoch", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("ready_epoch", sa.BigInteger()),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("scrape_interval_seconds", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "logical_source_id ~ '^[a-z][a-z0-9._-]{1,63}$'",
            name="ck_prom_clusters_source",
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_prom_clusters_name"),
        sa.CheckConstraint(
            "query_endpoint ~ '^https://[^[:space:]]+$'",
            name="ck_prom_clusters_https",
        ),
        sa.CheckConstraint("adapter_type = 'file'", name="ck_prom_clusters_adapter"),
        sa.CheckConstraint(
            "config_locator_ref !~ '(^/)|(\\.\\.)|(\\\\)'",
            name="ck_prom_clusters_locator",
        ),
        sa.CheckConstraint("config_epoch >= 1", name="ck_prom_clusters_epoch"),
        sa.CheckConstraint(
            "ready_epoch IS NULL OR ready_epoch = config_epoch",
            name="ck_prom_clusters_ready_epoch",
        ),
        sa.CheckConstraint(
            "status IN ('REGISTERED', 'CHECKING', 'READY', 'DEGRADED', 'UNKNOWN', 'DISABLED')",
            name="ck_prom_clusters_status",
        ),
        sa.CheckConstraint(
            "status <> 'READY' OR ready_epoch = config_epoch",
            name="ck_prom_clusters_ready_status",
        ),
        sa.CheckConstraint(
            "scrape_interval_seconds BETWEEN 1 AND 3600",
            name="ck_prom_clusters_interval",
        ),
        sa.CheckConstraint(
            "credential_ref IS NULL OR credential_ref ~ '^secret://[a-z0-9][a-z0-9._/-]{0,80}$'",
            name="ck_prom_clusters_credential_ref",
        ),
        sa.UniqueConstraint("logical_source_id", name="uq_prom_clusters_source"),
    )

    op.create_table(
        "integration_scopes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("am_id", sa.Uuid()),
        sa.CheckConstraint(
            "kind = 'prometheus' AND prom_id IS NOT NULL AND am_id IS NULL",
            name="ck_integration_scopes_prometheus",
        ),
        sa.UniqueConstraint("scope_id", "prom_id", name="uq_integration_scopes_prom"),
    )

    op.create_table(
        "prom_targets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("job", sa.Text(), nullable=False),
        sa.Column("instance", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("job ~ '^[A-Za-z_][A-Za-z0-9_-]{0,62}$'", name="ck_prom_targets_job"),
        sa.CheckConstraint(
            "instance ~ '^[A-Za-z0-9._:-]{1,253}:[0-9]{1,5}$'",
            name="ck_prom_targets_instance",
        ),
    )
    op.create_index(
        "uq_prom_targets_job_instance",
        "prom_targets",
        ["prom_id", "job", "instance"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "prom_target_mappings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("prom_targets.id"), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("map_label", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "char_length(source_key) BETWEEN 3 AND 320",
            name="ck_prom_mappings_source_len",
        ),
        sa.CheckConstraint(
            "map_label ~ '^[A-Za-z_][A-Za-z0-9_]{0,62}$'",
            name="ck_prom_mappings_label",
        ),
        sa.UniqueConstraint("prom_id", "source_key", name="uq_prom_mappings_source"),
        sa.UniqueConstraint("target_id", name="uq_prom_mappings_target"),
    )

    op.create_table(
        "prom_target_health",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("prom_targets.id"), nullable=False),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("config_epoch", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("up_value", sa.Text()),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("detail", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("status IN ('UP', 'DOWN', 'UNKNOWN')", name="ck_prom_health_status"),
        sa.CheckConstraint("config_epoch >= 1", name="ck_prom_health_epoch"),
        sa.UniqueConstraint("target_id", "config_epoch", name="uq_prom_health_epoch"),
    )

    op.create_table(
        "integration_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("cluster_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("config_epoch", sa.BigInteger(), nullable=False),
        sa.Column("step", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("detail", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("kind = 'prometheus'", name="ck_integration_checks_kind"),
        sa.CheckConstraint("config_epoch >= 1", name="ck_integration_checks_epoch"),
        sa.CheckConstraint(
            "step IN ('connectivity', 'mapping', 'publish', 'scrape_up')",
            name="ck_integration_checks_step",
        ),
        sa.CheckConstraint("result IN ('PASS', 'FAIL')", name="ck_integration_checks_result"),
        sa.UniqueConstraint(
            "kind",
            "cluster_id",
            "config_epoch",
            "step",
            name="uq_integration_checks_epoch_step",
        ),
    )

    op.create_table(
        "config_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("marker", sa.Text(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(), nullable=False),
        sa.Column("storage_ref", sa.Text(), nullable=False),
        sa.Column("previous_artifact_id", sa.Uuid()),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("revision >= 1", name="ck_config_artifacts_revision"),
        sa.CheckConstraint("char_length(sha256) = 64", name="ck_config_artifacts_sha"),
        sa.CheckConstraint("char_length(marker) = 64", name="ck_config_artifacts_marker"),
        sa.CheckConstraint(
            "storage_ref !~ '(^/)|(\\.\\.)|(\\\\)'",
            name="ck_config_artifacts_storage",
        ),
        sa.ForeignKeyConstraint(
            ["previous_artifact_id"],
            ["config_artifacts.id"],
            name="fk_config_artifacts_previous",
        ),
        sa.UniqueConstraint("prom_id", "revision", name="uq_config_artifacts_revision"),
        sa.UniqueConstraint("prom_id", "id", name="uq_config_artifacts_prom_id"),
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION config_artifacts_reject_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'config_artifacts is append-only';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER config_artifacts_append_only
            BEFORE UPDATE OR DELETE ON config_artifacts
            FOR EACH ROW EXECUTE FUNCTION config_artifacts_reject_mutation()
            """
        )
    )

    op.create_table(
        "cluster_config_state",
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), primary_key=True),
        sa.Column("desired_artifact_id", sa.Uuid()),
        sa.Column("applied_artifact_id", sa.Uuid()),
        sa.Column("fence", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("blocked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("lease_owner", sa.Text()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("last_verified_at", sa.DateTime(timezone=True)),
        sa.Column("observed_hash", sa.Text()),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("fence >= 0", name="ck_cluster_config_fence"),
        sa.CheckConstraint(
            "state IN ('IDLE', 'APPLYING', 'VERIFYING', 'SUCCEEDED', 'FAILED', 'UNKNOWN')",
            name="ck_cluster_config_state",
        ),
        sa.CheckConstraint(
            "blocked = false OR state = 'UNKNOWN'",
            name="ck_cluster_config_blocked",
        ),
        sa.ForeignKeyConstraint(
            ["prom_id", "desired_artifact_id"],
            ["config_artifacts.prom_id", "config_artifacts.id"],
            name="fk_cluster_config_desired",
        ),
        sa.ForeignKeyConstraint(
            ["prom_id", "applied_artifact_id"],
            ["config_artifacts.prom_id", "config_artifacts.id"],
            name="fk_cluster_config_applied",
        ),
    )

    op.create_table(
        "config_fence_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("fence", sa.BigInteger(), nullable=False),
        sa.Column("artifact_id", sa.Uuid()),
        sa.Column("phase", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("detail", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("fence >= 0", name="ck_config_fence_events_fence"),
        sa.CheckConstraint(
            "phase IN ('apply', 'reload', 'verify', 'restore', 'block')",
            name="ck_config_fence_events_phase",
        ),
        sa.CheckConstraint(
            "outcome IN ('OK', 'FAIL', 'UNKNOWN', 'REJECTED')",
            name="ck_config_fence_events_outcome",
        ),
        sa.ForeignKeyConstraint(
            ["prom_id", "artifact_id"],
            ["config_artifacts.prom_id", "config_artifacts.id"],
            name="fk_config_fence_events_artifact",
        ),
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION config_fence_events_reject_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'config_fence_events is append-only';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER config_fence_events_append_only
            BEFORE UPDATE OR DELETE ON config_fence_events
            FOR EACH ROW EXECUTE FUNCTION config_fence_events_reject_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS config_fence_events_append_only ON config_fence_events")
    )
    op.drop_table("config_fence_events")
    op.execute(sa.text("DROP FUNCTION IF EXISTS config_fence_events_reject_mutation()"))
    op.drop_table("cluster_config_state")
    op.execute(sa.text("DROP TRIGGER IF EXISTS config_artifacts_append_only ON config_artifacts"))
    op.drop_table("config_artifacts")
    op.execute(sa.text("DROP FUNCTION IF EXISTS config_artifacts_reject_mutation()"))
    op.drop_table("integration_checks")
    op.drop_table("prom_target_health")
    op.drop_table("prom_target_mappings")
    op.drop_index("uq_prom_targets_job_instance", table_name="prom_targets")
    op.drop_table("prom_targets")
    op.drop_table("integration_scopes")
    op.drop_table("prom_clusters")
