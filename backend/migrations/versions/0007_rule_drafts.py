"""规则草稿、不可变版本与目标指针。

Revision ID: 0007_rule_drafts
Revises: 0006_alert_eventization
Create Date: 2026-12-18

expand：新增 rules / rule_versions / rule_targets，并补种 rule.promql。
草稿只追加版本。desired_version_id 与 applied_version_id 由后续发布写入。
downgrade 删除这些对象和该权限，回到 0006。raw_alerts.rule_version_id 仍必须为空。
DD-02、DD-07 仍是 Proposed。不改 ADR 状态。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.domains.identity.catalog import SYSTEM_ROLES, stable_id

revision = "0007_rule_drafts"
down_revision = "0006_alert_eventization"
branch_labels = None
depends_on = None

_PROMQL = "rule.promql"


def upgrade() -> None:
    op.create_table(
        "rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("stable_alertname", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("enabled_desired", sa.Boolean(), nullable=False),
        sa.Column("latest_version", sa.Integer(), nullable=False),
        sa.Column("draft_version_id", sa.Uuid(), nullable=False),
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
            "stable_alertname ~ '^op_[0-9a-f]{32}$'",
            name="ck_rules_alertname",
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_rules_name"),
        sa.CheckConstraint("latest_version >= 1", name="ck_rules_latest"),
        sa.CheckConstraint("version >= 1", name="ck_rules_version"),
        sa.UniqueConstraint("stable_alertname", name="uq_rules_alertname"),
        sa.UniqueConstraint("scope_id", "id", name="uq_rules_scope_id"),
        sa.UniqueConstraint("scope_id", "name", name="uq_rules_scope_name"),
    )
    op.create_index("ix_rules_scope_name", "rules", ["scope_id", "name", "id"])

    op.create_table(
        "rule_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("metric", sa.Text()),
        sa.Column("operator", sa.Text()),
        sa.Column("threshold", sa.Text()),
        sa.Column("expr", sa.Text(), nullable=False),
        sa.Column("for_seconds", sa.Integer(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("annotations", postgresql.JSONB(), nullable=False),
        sa.Column("aggregation_label", sa.Text()),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("resource_ids", postgresql.JSONB(), nullable=False),
        sa.Column("target_prom_ids", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.ForeignKeyConstraint(["rule_id"], ["rules.id"], name="fk_rule_versions_rule"),
        sa.ForeignKeyConstraint(
            ["scope_id", "rule_id"],
            ["rules.scope_id", "rules.id"],
            name="fk_rule_versions_scope_rule",
        ),
        sa.CheckConstraint("number >= 1", name="ck_rule_versions_number"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_rule_versions_name"),
        sa.CheckConstraint("mode IN ('THRESHOLD', 'PROMQL')", name="ck_rule_versions_mode"),
        sa.CheckConstraint(
            "(mode = 'THRESHOLD' AND metric IN ('cpu', 'memory') "
            "AND operator IN ('>', '>=', '<', '<=', '==') "
            "AND threshold ~ '^(100(\\.0{1,4})?|[0-9]{1,2}(\\.[0-9]{1,4})?)$') "
            "OR (mode = 'PROMQL' AND metric IS NULL AND operator IS NULL "
            "AND threshold IS NULL)",
            name="ck_rule_versions_template",
        ),
        sa.CheckConstraint("char_length(expr) BETWEEN 1 AND 4096", name="ck_rule_versions_expr"),
        sa.CheckConstraint(
            "for_seconds BETWEEN 0 AND 86400",
            name="ck_rule_versions_for",
        ),
        sa.CheckConstraint(
            "severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_rule_versions_severity",
        ),
        sa.CheckConstraint("jsonb_typeof(labels) = 'object'", name="ck_rule_versions_labels"),
        sa.CheckConstraint(
            "jsonb_typeof(annotations) = 'object'",
            name="ck_rule_versions_annotations",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(resource_ids) = 'array'",
            name="ck_rule_versions_resources",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(target_prom_ids) = 'array'",
            name="ck_rule_versions_proms",
        ),
        sa.CheckConstraint(
            "aggregation_label IS NULL OR aggregation_label ~ '^[A-Za-z_][A-Za-z0-9_]{0,62}$'",
            name="ck_rule_versions_aggregation",
        ),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'",
            name="ck_rule_versions_hash",
        ),
        sa.UniqueConstraint("rule_id", "number", name="uq_rule_versions_number"),
        sa.UniqueConstraint("id", "rule_id", name="uq_rule_versions_id_rule"),
    )
    op.create_foreign_key(
        "fk_rules_draft_version",
        "rules",
        "rule_versions",
        ["draft_version_id", "id"],
        ["id", "rule_id"],
        deferrable=True,
        initially="DEFERRED",
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION rule_versions_reject_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'rule_versions are immutable'
                    USING ERRCODE = '55000';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_rule_versions_immutable
            BEFORE UPDATE OR DELETE ON rule_versions
            FOR EACH ROW
            EXECUTE FUNCTION rule_versions_reject_mutation()
            """
        )
    )

    op.create_table(
        "rule_targets",
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("prom_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("desired_version_id", sa.Uuid()),
        sa.Column("applied_version_id", sa.Uuid()),
        sa.ForeignKeyConstraint(
            ["scope_id", "rule_id"],
            ["rules.scope_id", "rules.id"],
            name="fk_rule_targets_rule",
        ),
        sa.ForeignKeyConstraint(
            ["scope_id", "prom_id"],
            ["integration_scopes.scope_id", "integration_scopes.prom_id"],
            name="fk_rule_targets_scope_prom",
        ),
        sa.ForeignKeyConstraint(
            ["rule_id", "desired_version_id"],
            ["rule_versions.rule_id", "rule_versions.id"],
            name="fk_rule_targets_desired",
        ),
        sa.ForeignKeyConstraint(
            ["rule_id", "applied_version_id"],
            ["rule_versions.rule_id", "rule_versions.id"],
            name="fk_rule_targets_applied",
        ),
        sa.PrimaryKeyConstraint("rule_id", "prom_id", name="pk_rule_targets"),
    )
    op.create_index("ix_rule_targets_scope", "rule_targets", ["scope_id", "prom_id"])
    _seed_promql()


def _seed_promql() -> None:
    permission_id = stable_id("permission", _PROMQL)
    admin = next(role for role in SYSTEM_ROLES if role.code == "admin")
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            INSERT INTO permissions (id, code, name, binding)
            VALUES (:id, :code, '高级 PromQL', 'SCOPED')
            ON CONFLICT (code) DO NOTHING
            """
        ),
        {"id": permission_id, "code": _PROMQL},
    )
    bind.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT :role_id, permissions.id
            FROM permissions
            WHERE permissions.code = :code
            ON CONFLICT DO NOTHING
            """
        ),
        {"role_id": admin.id, "code": _PROMQL},
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (SELECT id FROM permissions WHERE code = :code)
            """
        ),
        {"code": _PROMQL},
    )
    bind.execute(
        sa.text("DELETE FROM permissions WHERE code = :code"),
        {"code": _PROMQL},
    )
    op.drop_index("ix_rule_targets_scope", table_name="rule_targets")
    op.drop_table("rule_targets")
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_rule_versions_immutable ON rule_versions"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS rule_versions_reject_mutation()"))
    op.drop_constraint("fk_rules_draft_version", "rules", type_="foreignkey")
    op.drop_table("rule_versions")
    op.drop_index("ix_rules_scope_name", table_name="rules")
    op.drop_table("rules")
