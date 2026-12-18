"""规则发布、逐集群状态与历史版本快照。

Revision ID: 0008_rule_releases
Revises: 0007_rule_drafts
Create Date: 2026-12-18

expand：发布记录只追加；目标状态机可更新。草稿保存不写 desired/applied。
raw 可以引用已经发布并核验过的 rule_version。downgrade 清空这些引用后回到 0007。
DD-07 与 D09 仍是 Proposed。本迁移不选择生产适配器。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_rule_releases"
down_revision = "0007_rule_drafts"
branch_labels = None
depends_on = None

_TARGET_STATUS = "'PENDING', 'WRITING', 'RELOADING', 'VERIFYING', 'APPLIED', 'FAILED', 'UNKNOWN'"


def upgrade() -> None:
    op.add_column("rules", sa.Column("desired_version_id", sa.Uuid()))
    op.add_column("rules", sa.Column("applied_version_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_rules_desired_version",
        "rules",
        "rule_versions",
        ["desired_version_id", "id"],
        ["id", "rule_id"],
    )
    op.create_foreign_key(
        "fk_rules_applied_version",
        "rules",
        "rule_versions",
        ["applied_version_id", "id"],
        ["id", "rule_id"],
    )

    op.create_table(
        "rule_releases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("release_type", sa.Text(), nullable=False),
        sa.Column("target_version_id", sa.Uuid(), nullable=False),
        sa.Column("previous_release_id", sa.Uuid()),
        sa.Column("artifact_content", sa.Text(), nullable=False),
        sa.Column("artifact_sha256", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["scope_id", "rule_id"],
            ["rules.scope_id", "rules.id"],
            name="fk_rule_releases_rule",
        ),
        sa.ForeignKeyConstraint(
            ["rule_id", "target_version_id"],
            ["rule_versions.rule_id", "rule_versions.id"],
            name="fk_rule_releases_version",
        ),
        sa.ForeignKeyConstraint(
            ["previous_release_id"],
            ["rule_releases.id"],
            name="fk_rule_releases_previous",
        ),
        sa.CheckConstraint(
            "release_type IN ('publish', 'rollback')",
            name="ck_rule_releases_type",
        ),
        sa.CheckConstraint(
            "char_length(artifact_content) BETWEEN 1 AND 1048576",
            name="ck_rule_releases_content",
        ),
        sa.CheckConstraint(
            "artifact_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_rule_releases_sha",
        ),
        sa.UniqueConstraint("id", "rule_id", name="uq_rule_releases_id_rule"),
    )
    op.create_index("ix_rule_releases_rule_created", "rule_releases", ["rule_id", "created_at"])
    op.execute(
        sa.text(
            """
            CREATE FUNCTION rule_releases_reject_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'rule_releases are immutable'
                    USING ERRCODE = '55000';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_rule_releases_immutable
            BEFORE UPDATE OR DELETE ON rule_releases
            FOR EACH ROW
            EXECUTE FUNCTION rule_releases_reject_mutation()
            """
        )
    )

    op.create_table(
        "rule_release_targets",
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("prom_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("observed_hash", sa.Text()),
        sa.Column("fence_token", sa.BigInteger(), nullable=False),
        sa.Column("expected_fence", sa.BigInteger(), nullable=False),
        sa.Column("expected_hash", sa.Text(), nullable=False),
        sa.Column("previous_sha256", sa.Text(), nullable=False),
        sa.Column("artifact_content", sa.Text(), nullable=False),
        sa.Column("artifact_sha256", sa.Text(), nullable=False),
        sa.Column("marker", sa.Text(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["release_id", "rule_id"],
            ["rule_releases.id", "rule_releases.rule_id"],
            name="fk_rule_release_targets_release",
        ),
        sa.ForeignKeyConstraint(
            ["scope_id", "prom_id"],
            ["integration_scopes.scope_id", "integration_scopes.prom_id"],
            name="fk_rule_release_targets_prom",
        ),
        sa.CheckConstraint(f"status IN ({_TARGET_STATUS})", name="ck_rule_release_targets_status"),
        sa.CheckConstraint("fence_token >= 0", name="ck_rule_release_targets_fence"),
        sa.CheckConstraint("expected_fence >= 0", name="ck_rule_release_targets_expected_fence"),
        sa.CheckConstraint(
            "observed_hash IS NULL OR observed_hash ~ '^[0-9a-f]{64}$'",
            name="ck_rule_release_targets_observed",
        ),
        sa.CheckConstraint(
            "expected_hash ~ '^[0-9a-f]{64}$'",
            name="ck_rule_release_targets_expected_hash",
        ),
        sa.CheckConstraint(
            "previous_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_rule_release_targets_previous",
        ),
        sa.CheckConstraint(
            "artifact_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_rule_release_targets_sha",
        ),
        sa.CheckConstraint("marker ~ '^[0-9a-f]{64}$'", name="ck_rule_release_targets_marker"),
        sa.CheckConstraint(
            "char_length(artifact_content) BETWEEN 1 AND 1048576",
            name="ck_rule_release_targets_content",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(manifest) = 'object'",
            name="ck_rule_release_targets_manifest",
        ),
        sa.CheckConstraint(
            "error_code IS NULL OR char_length(error_code) BETWEEN 1 AND 64",
            name="ck_rule_release_targets_error_code",
        ),
        sa.CheckConstraint(
            "error_message IS NULL OR char_length(error_message) BETWEEN 1 AND 500",
            name="ck_rule_release_targets_error_message",
        ),
        sa.PrimaryKeyConstraint("release_id", "prom_id", name="pk_rule_release_targets"),
    )
    op.create_index(
        "ix_rule_release_targets_prom_status",
        "rule_release_targets",
        ["prom_id", "status"],
    )

    op.create_table(
        "alert_rule_snapshots",
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("alert_events.id"), primary_key=True),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("rule_version_id", sa.Uuid(), nullable=False),
        sa.Column("rule_release_id", sa.Uuid(), nullable=False),
        sa.Column("expr", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("for_seconds", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["rule_id", "rule_version_id"],
            ["rule_versions.rule_id", "rule_versions.id"],
            name="fk_alert_rule_snapshots_version",
        ),
        sa.ForeignKeyConstraint(
            ["rule_release_id", "rule_id"],
            ["rule_releases.id", "rule_releases.rule_id"],
            name="fk_alert_rule_snapshots_release",
        ),
        sa.CheckConstraint(
            "char_length(expr) BETWEEN 1 AND 4096", name="ck_alert_rule_snapshots_expr"
        ),
        sa.CheckConstraint(
            "severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_alert_rule_snapshots_severity",
        ),
        sa.CheckConstraint(
            "for_seconds BETWEEN 0 AND 86400",
            name="ck_alert_rule_snapshots_for",
        ),
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION alert_rule_snapshots_reject_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'alert_rule_snapshots are immutable'
                    USING ERRCODE = '55000';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_alert_rule_snapshots_immutable
            BEFORE UPDATE OR DELETE ON alert_rule_snapshots
            FOR EACH ROW
            EXECUTE FUNCTION alert_rule_snapshots_reject_mutation()
            """
        )
    )

    op.drop_constraint("ck_raw_alerts_rule_version_empty", "raw_alerts", type_="check")
    op.add_column("raw_alerts", sa.Column("rule_release_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_raw_alerts_rule_version",
        "raw_alerts",
        "rule_versions",
        ["rule_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_raw_alerts_rule_release",
        "raw_alerts",
        "rule_releases",
        ["rule_release_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_raw_alerts_rule_pair",
        "raw_alerts",
        "(rule_version_id IS NULL AND rule_release_id IS NULL) OR "
        "(rule_version_id IS NOT NULL AND rule_release_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_raw_alerts_rule_pair", "raw_alerts", type_="check")
    op.drop_constraint("fk_raw_alerts_rule_release", "raw_alerts", type_="foreignkey")
    op.drop_constraint("fk_raw_alerts_rule_version", "raw_alerts", type_="foreignkey")
    op.execute(
        sa.text(
            """
            UPDATE raw_alerts
            SET rule_version_id = NULL,
                rule_release_id = NULL
            """
        )
    )
    op.drop_column("raw_alerts", "rule_release_id")
    op.create_check_constraint(
        "ck_raw_alerts_rule_version_empty",
        "raw_alerts",
        "rule_version_id IS NULL",
    )
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS trg_alert_rule_snapshots_immutable ON alert_rule_snapshots")
    )
    op.execute(sa.text("DROP FUNCTION IF EXISTS alert_rule_snapshots_reject_mutation()"))
    op.drop_table("alert_rule_snapshots")
    op.drop_index("ix_rule_release_targets_prom_status", table_name="rule_release_targets")
    op.drop_table("rule_release_targets")
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_rule_releases_immutable ON rule_releases"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS rule_releases_reject_mutation()"))
    op.drop_index("ix_rule_releases_rule_created", table_name="rule_releases")
    op.drop_table("rule_releases")
    op.drop_constraint("fk_rules_applied_version", "rules", type_="foreignkey")
    op.drop_constraint("fk_rules_desired_version", "rules", type_="foreignkey")
    op.drop_column("rules", "applied_version_id")
    op.drop_column("rules", "desired_version_id")
