"""审计查询索引（S7-06 / #31）。expand-only，降级仅删索引，不动数据。"""

import sqlalchemy as sa
from alembic import op

revision = "0014_audit_query_indexes"
down_revision = "0013_topology_graphs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_audit_action_time",
        "audit_logs",
        ["action", "occurred_at"],
    )
    op.create_index(
        "ix_audit_object",
        "audit_logs",
        ["object_type", "object_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_object", table_name="audit_logs")
    op.drop_index("ix_audit_action_time", table_name="audit_logs")
