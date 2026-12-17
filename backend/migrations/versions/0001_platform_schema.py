"""平台 schema 标记。

Revision ID: 0001_platform_schema
Revises:
Create Date: 2026-12-17

本迁移只建立骨架标记表。身份、会话、审计和业务表属于后续 Issue。
revision 以 alembic_version 为唯一权威，不在本表重复保存版本号。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_platform_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_schema_meta",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="ck_platform_schema_meta_singleton"),
    )
    op.execute(sa.text("INSERT INTO platform_schema_meta (id) VALUES (1)"))


def downgrade() -> None:
    op.drop_table("platform_schema_meta")
