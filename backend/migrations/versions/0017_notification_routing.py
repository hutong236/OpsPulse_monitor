"""业务级通知策略与不可变版本（S7-05 / #30）。expand-only，降级 DROP 新对象。

契约：docs/design/01-数据库详细设计.md:49 ——
notification_policies(scope_id?（默认策略 null）, enabled, active_version_id?);
policy_versions(number, stage_routes, recovery_enabled, content_hash)；
每 scope 至多一个启用、默认至多一个启用（部分唯一索引）；版本不可变。
旧 policy_versions（0011，#21 预检快照）保留不动。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017_notification_routing"
down_revision = "0016_resource_groups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_policies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("active_version_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["scope_id"], ["scopes.id"]),
        sa.CheckConstraint("version >= 1", name="ck_notification_policies_version"),
    )
    # 每 scope 至多一个启用；默认（scope_id NULL）至多一个启用（设计 01:49）。
    op.create_index(
        "uq_notification_policies_enabled_scope",
        "notification_policies",
        ["scope_id"],
        unique=True,
        postgresql_where=sa.text("enabled AND scope_id IS NOT NULL"),
    )
    # 默认策略至多一个启用：常量表达式索引（id 列唯一索引恒空转，N1 修正）。
    op.create_index(
        "uq_notification_policies_enabled_default",
        "notification_policies",
        [sa.text("(1)")],
        unique=True,
        postgresql_where=sa.text("enabled AND scope_id IS NULL"),
    )
    # scope 唯一（NULL 不参与）：防并发首建同 scope 双行。
    op.create_index(
        "uq_notification_policies_scope",
        "notification_policies",
        ["scope_id"],
        unique=True,
        postgresql_where=sa.text("scope_id IS NOT NULL"),
    )
    op.create_index(
        "ix_notification_policies_scope",
        "notification_policies",
        ["scope_id", "enabled"],
    )

    op.create_table(
        "policy_scope_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("stage_routes", postgresql.JSONB(), nullable=False),
        sa.Column("recovery_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["policy_id"],
            ["notification_policies.id"],
            name="fk_policy_scope_versions_policy",
        ),
        sa.UniqueConstraint("policy_id", "number", name="uq_policy_scope_versions_number"),
        sa.CheckConstraint("number >= 1", name="ck_policy_scope_versions_number"),
    )

    op.add_column(
        "notification_jobs",
        sa.Column("policy_version_id", sa.Uuid(), nullable=True),
    )
    # active_version_id 前向引用 policy_scope_versions，建表后补约束。
    op.create_foreign_key(
        "fk_notification_policies_active_version",
        "notification_policies",
        "policy_scope_versions",
        ["active_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_notification_jobs_policy_version",
        "notification_jobs",
        "policy_scope_versions",
        ["policy_version_id"],
        ["id"],
    )
    op.create_index(
        "ix_notification_jobs_policy_version",
        "notification_jobs",
        ["policy_version_id"],
    )

    # 版本不可变（设计 01:49）：UPDATE/DELETE 一律拒绝（0011 前例同款）。
    op.execute("""
    CREATE FUNCTION immutable_policy_scope_version() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'policy_scope_versions 是不可变版本表，拒绝 %', TG_OP;
    END;
    $$ LANGUAGE plpgsql
    """)
    op.execute("""
    CREATE TRIGGER immutable_policy_scope_version
    BEFORE UPDATE OR DELETE ON policy_scope_versions
    FOR EACH ROW EXECUTE FUNCTION immutable_policy_scope_version()
    """)


def downgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
        LOCK TABLE policy_scope_versions, notification_policies IN ACCESS EXCLUSIVE MODE;
        IF (SELECT count(*) FROM policy_scope_versions)
             + (SELECT count(*) FROM notification_policies) > 0 THEN
            RAISE EXCEPTION 'notification policy history present; refusing destructive downgrade';
        END IF;
    END $$;""")
    op.drop_index("ix_notification_jobs_policy_version", table_name="notification_jobs")
    op.drop_constraint(
        "fk_notification_jobs_policy_version", "notification_jobs", type_="foreignkey"
    )
    op.drop_column("notification_jobs", "policy_version_id")
    # 两表互持 FK（psv→policies 的 policy_id 与 policies→psv 的 active_version），
    # 先斩断 active_version 约束再按序删表。
    op.drop_constraint(
        "fk_notification_policies_active_version",
        "notification_policies",
        type_="foreignkey",
    )
    op.drop_index("uq_notification_policies_scope", table_name="notification_policies")
    op.drop_index("ix_notification_policies_scope", table_name="notification_policies")
    op.drop_index("uq_notification_policies_enabled_default", table_name="notification_policies")
    op.drop_index("uq_notification_policies_enabled_scope", table_name="notification_policies")
    # psv→policies 的 policy_id FK 随 psv 表删除，无残留依赖。
    op.execute("DROP TRIGGER immutable_policy_scope_version ON policy_scope_versions")
    op.execute("DROP FUNCTION immutable_policy_scope_version()")
    op.drop_table("policy_scope_versions")
    op.drop_table("notification_policies")
