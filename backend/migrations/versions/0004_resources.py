"""资源、目标关联与健康投影。expand 自 0003。D04 仍是 Proposed。

Revision ID: 0004_resources
Revises: 0003_prometheus_integration
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_resources"
down_revision = "0003_prometheus_integration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_prom_targets_scope_id", "prom_targets", ["scope_id", "id"])
    op.create_table(
        "resources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("ip", postgresql.INET()),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("environment", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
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
        sa.ForeignKeyConstraint(["scope_id"], ["scopes.id"]),
        sa.UniqueConstraint("scope_id", "id", name="uq_resources_scope_id"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_resources_name"),
        sa.CheckConstraint("type ~ '^[a-z][a-z0-9_-]{0,31}$'", name="ck_resources_type"),
        sa.CheckConstraint(
            "environment ~ '^[a-z0-9][a-z0-9_-]{0,31}$'",
            name="ck_resources_environment",
        ),
        sa.CheckConstraint("version >= 1", name="ck_resources_version"),
    )
    op.create_index("ix_resources_scope_name", "resources", ["scope_id", "deleted_at", "name"])
    op.create_index("ix_resources_scope_ip", "resources", ["scope_id", "ip"])

    op.create_table(
        "resource_targets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("job", sa.Text(), nullable=False),
        sa.Column("instance", sa.Text(), nullable=False),
        sa.Column(
            "selector",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("critical", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("scrape_interval_seconds", sa.BigInteger(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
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
        sa.ForeignKeyConstraint(["scope_id"], ["scopes.id"]),
        sa.ForeignKeyConstraint(
            ["scope_id", "resource_id"],
            ["resources.scope_id", "resources.id"],
            name="fk_resource_targets_resource",
        ),
        sa.ForeignKeyConstraint(
            ["scope_id", "target_id"],
            ["prom_targets.scope_id", "prom_targets.id"],
            name="fk_resource_targets_prom_target",
        ),
        sa.CheckConstraint(
            "job ~ '^[A-Za-z_][A-Za-z0-9_-]{0,62}$'",
            name="ck_resource_targets_job",
        ),
        sa.CheckConstraint(
            "instance ~ '^[A-Za-z0-9._:-]{1,253}:[0-9]{1,5}$'",
            name="ck_resource_targets_instance",
        ),
        sa.CheckConstraint(
            "scrape_interval_seconds BETWEEN 1 AND 3600",
            name="ck_resource_targets_interval",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(selector) = 'object'",
            name="ck_resource_targets_selector",
        ),
        sa.CheckConstraint("version >= 1", name="ck_resource_targets_version"),
    )
    op.create_index(
        "uq_resource_targets_target",
        "resource_targets",
        ["target_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_resource_targets_job_instance",
        "resource_targets",
        ["prom_id", "job", "instance"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_resource_targets_resource", "resource_targets", ["resource_id", "enabled"])

    op.create_table(
        "resource_health",
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id"), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metrics_observed_at", sa.DateTime(timezone=True)),
        sa.Column("freshness", sa.Text(), nullable=False),
        sa.Column(
            "reason",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "metrics",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "last_good_metrics",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "active_source_evidence",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("refresh_error_code", sa.Text()),
        sa.Column("projection_version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("applied_version", sa.BigInteger(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["scope_id"], ["scopes.id"]),
        sa.ForeignKeyConstraint(
            ["scope_id", "resource_id"],
            ["resources.scope_id", "resources.id"],
            name="fk_resource_health_resource",
        ),
        sa.CheckConstraint(
            "status IN ('NORMAL', 'WARNING', 'CRITICAL', 'UNKNOWN')",
            name="ck_resource_health_status",
        ),
        sa.CheckConstraint(
            "freshness IN ('FRESH', 'STALE', 'MISSING')",
            name="ck_resource_health_freshness",
        ),
        sa.CheckConstraint("projection_version >= 1", name="ck_resource_health_projection"),
        sa.CheckConstraint(
            "applied_version >= 0 AND applied_version <= projection_version",
            name="ck_resource_health_applied",
        ),
        sa.CheckConstraint("jsonb_typeof(reason) = 'object'", name="ck_resource_health_reason"),
        sa.CheckConstraint("jsonb_typeof(metrics) = 'object'", name="ck_resource_health_metrics"),
        sa.CheckConstraint(
            "jsonb_typeof(last_good_metrics) = 'object'",
            name="ck_resource_health_last_good",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(active_source_evidence) = 'array'",
            name="ck_resource_health_evidence",
        ),
        sa.CheckConstraint(
            "refresh_error_code IS NULL OR refresh_error_code ~ '^[A-Z][A-Z0-9_]{0,63}$'",
            name="ck_resource_health_error",
        ),
    )
    op.create_index(
        "ix_resource_health_status",
        "resource_health",
        ["scope_id", "status", "resource_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_resource_health_status", table_name="resource_health")
    op.drop_table("resource_health")
    op.drop_index("ix_resource_targets_resource", table_name="resource_targets")
    op.drop_index("uq_resource_targets_job_instance", table_name="resource_targets")
    op.drop_index("uq_resource_targets_target", table_name="resource_targets")
    op.drop_table("resource_targets")
    op.drop_index("ix_resources_scope_ip", table_name="resources")
    op.drop_index("ix_resources_scope_name", table_name="resources")
    op.drop_table("resources")
    op.drop_constraint("uq_prom_targets_scope_id", "prom_targets", type_="unique")
