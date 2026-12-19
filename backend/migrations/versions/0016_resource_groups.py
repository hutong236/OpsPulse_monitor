"""资源分组与同域成员（S7-02 / #27）。expand-only，降级带数据保护。

契约：docs/design/01-数据库详细设计.md:23 ——
resource_groups(scope_id,name)；resource_group_members(group_id,resource_id)，
U(scope_id,name)、复合 PK(group_id,resource_id)，连接表两端复合 FK 同域校验。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016_resource_groups"
down_revision = "0015_maintenance_windows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_groups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["scope_id"], ["scopes.id"]),
        sa.UniqueConstraint("scope_id", "id", name="uq_resource_groups_scope_id"),
        sa.UniqueConstraint("scope_id", "name", name="uq_resource_groups_scope_name"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_resource_groups_name"),
    )
    op.create_index(
        "ix_resource_groups_scope_name",
        "resource_groups",
        ["scope_id", "deleted_at", "name"],
    )

    op.create_table(
        "resource_group_members",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        # 复合 FK 同域兜底（设计 01:23；先例 0007 rule_targets）：绕过服务的写入
        # 也无法产生跨域成员。
        sa.ForeignKeyConstraint(
            ["group_id", "scope_id"],
            ["resource_groups.id", "resource_groups.scope_id"],
            name="fk_resource_group_members_group_scoped",
        ),
        sa.ForeignKeyConstraint(
            ["resource_id", "scope_id"],
            ["resources.id", "resources.scope_id"],
            name="fk_resource_group_members_resource_scoped",
        ),
        sa.PrimaryKeyConstraint("group_id", "resource_id", name="pk_resource_group_members"),
    )
    op.create_index(
        "ix_resource_group_members_resource",
        "resource_group_members",
        ["resource_id"],
    )


def downgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
        LOCK TABLE resource_group_members, resource_groups IN ACCESS EXCLUSIVE MODE;
        IF (SELECT count(*) FROM resource_group_members)
             + (SELECT count(*) FROM resource_groups) > 0 THEN
            RAISE EXCEPTION 'resource group history present; refusing destructive downgrade';
        END IF;
    END $$;""")
    op.drop_index("ix_resource_group_members_resource", table_name="resource_group_members")
    op.drop_table("resource_group_members")
    op.drop_index("ix_resource_groups_scope_name", table_name="resource_groups")
    op.drop_table("resource_groups")
