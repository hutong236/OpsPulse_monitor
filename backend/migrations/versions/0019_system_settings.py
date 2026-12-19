"""系统配置表（S8-01 / #32）。只存平台级配置聚合与版本，不含业务数据；降级删表。

保留策略等未审批语义只以建议值记录，不触发任何清理（D10/DD-10 仍 Proposed）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0019_system_settings"
down_revision = "0018_compound_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column(
            "updated_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("char_length(key) BETWEEN 1 AND 64", name="ck_system_settings_key"),
        sa.CheckConstraint("jsonb_typeof(value) = 'object'", name="ck_system_settings_value"),
        sa.CheckConstraint("version >= 1", name="ck_system_settings_version"),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
