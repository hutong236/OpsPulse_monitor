"""COMPOUND 组合条件与审计筛选（S7-03 / #28）。expand 0016。

- rule_versions：ADD conditions JSONB（COMPOUND 模式子句集），放行 mode COMPOUND；
  旧 THRESHOLD/PROMQL 与存量数据零改动。降级在 COMPOUND 行存在时拒绝。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0018_compound_rules"
down_revision = "0017_notification_routing"
branch_labels = None
depends_on = None

_OLD_TEMPLATE = (
    "(mode = 'THRESHOLD' AND metric IN ('cpu', 'memory') "
    "AND operator IN ('>', '>=', '<', '<=', '==') "
    "AND threshold ~ '^(100(\\.0{1,4})?|[0-9]{1,2}(\\.[0-9]{1,4})?)$') "
    "OR (mode = 'PROMQL' AND metric IS NULL AND operator IS NULL "
    "AND threshold IS NULL)"
)
_NEW_TEMPLATE = (
    "(mode = 'THRESHOLD' AND metric IN ('cpu', 'memory') "
    "AND operator IN ('>', '>=', '<', '<=', '==') "
    "AND threshold ~ '^(100(\\.0{1,4})?|[0-9]{1,2}(\\.[0-9]{1,4})?)$' "
    "AND conditions IS NULL) "
    "OR (mode = 'PROMQL' AND metric IS NULL AND operator IS NULL "
    "AND threshold IS NULL AND conditions IS NULL) "
    "OR (mode = 'COMPOUND' AND metric IS NULL AND operator IS NULL "
    "AND threshold IS NULL AND conditions IS NOT NULL)"
)
_OLD_MODE = "mode IN ('THRESHOLD', 'PROMQL')"
_NEW_MODE = "mode IN ('THRESHOLD', 'PROMQL', 'COMPOUND')"


def upgrade() -> None:
    op.add_column(
        "rule_versions",
        sa.Column("conditions", postgresql.JSONB(), nullable=True),
    )
    op.drop_constraint("ck_rule_versions_template", "rule_versions", type_="check")
    op.drop_constraint("ck_rule_versions_mode", "rule_versions", type_="check")
    op.create_check_constraint("ck_rule_versions_mode", "rule_versions", _NEW_MODE)
    op.create_check_constraint("ck_rule_versions_template", "rule_versions", _NEW_TEMPLATE)


def downgrade() -> None:
    # COMPOUND 行存在（组合条件历史）时拒绝降级，保留历史不可变版本。
    op.execute("""
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM rule_versions WHERE mode = 'COMPOUND') THEN
            RAISE EXCEPTION 'compound rule history present; refusing destructive downgrade';
        END IF;
    END $$;""")
    op.drop_constraint("ck_rule_versions_template", "rule_versions", type_="check")
    op.drop_constraint("ck_rule_versions_mode", "rule_versions", type_="check")
    op.create_check_constraint("ck_rule_versions_mode", "rule_versions", _OLD_MODE)
    op.create_check_constraint("ck_rule_versions_template", "rule_versions", _OLD_TEMPLATE)
    op.drop_column("rule_versions", "conditions")
