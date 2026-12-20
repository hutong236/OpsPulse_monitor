"""DD-05 收件人推断与恢复通知：意图状态枚举扩 CONSUMED/SKIPPED_*（expand-only）。

Revision ID: 0021_recipient_intake
Revises: 0020_feishu_channel
Create Date: 2026-12-20

#75：plan_default/plan_recovery 消费意图后置 CONSUMED；静音/无合格收件人置
SKIPPED_MUTED/SKIPPED_NO_RECIPIENT。降级要求无新状态行（先清批次或回滚
消费结果），恢复原三值枚举。
"""

from __future__ import annotations

from alembic import op

revision = "0021_recipient_intake"
down_revision = "0020_feishu_channel"
branch_labels = None
depends_on = None

_ORIGINAL_STATUSES = "('PENDING', 'CANCELLED', 'DISPATCHED')"
_EXTENDED_STATUSES = (
    "('PENDING', 'CANCELLED', 'DISPATCHED', 'CONSUMED', 'SKIPPED_MUTED', 'SKIPPED_NO_RECIPIENT')"
)


def upgrade() -> None:
    op.execute("ALTER TABLE alert_notification_intents DROP CONSTRAINT ck_alert_intents_status")
    op.execute(
        "ALTER TABLE alert_notification_intents ADD CONSTRAINT ck_alert_intents_status "
        f"CHECK (status IN {_EXTENDED_STATUSES})"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM alert_notification_intents
                WHERE status IN ('CONSUMED', 'SKIPPED_MUTED', 'SKIPPED_NO_RECIPIENT')
            ) THEN
                RAISE EXCEPTION
                    'consumed/skipped intents present, clear intake records instead';
            END IF;
        END
        $$
        """
    )
    op.execute("ALTER TABLE alert_notification_intents DROP CONSTRAINT ck_alert_intents_status")
    op.execute(
        "ALTER TABLE alert_notification_intents ADD CONSTRAINT ck_alert_intents_status "
        f"CHECK (status IN {_ORIGINAL_STATUSES})"
    )
