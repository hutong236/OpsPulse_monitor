"""飞书渠道（S8-02 / #33）。放宽 channels.kind 与 notification_jobs.channel_kind 枚举，
notification_jobs.event_id 允许 NULL 以承载独立 TEST 测试任务；降级要求无 FEISHU 渠道与 TEST 任务。
"""

from __future__ import annotations

from alembic import op

revision = "0020_feishu_channel"
down_revision = "0019_system_settings"
branch_labels = None
depends_on = None

_ORIGINAL_CHANNEL_KINDS = "('WECOM', 'SMS', 'EMAIL')"
_ORIGINAL_JOB_KINDS = "('INBOX', 'WECOM', 'SMS', 'EMAIL')"


def upgrade() -> None:
    op.execute("ALTER TABLE channels DROP CONSTRAINT channels_kind_check")
    op.execute(
        "ALTER TABLE channels ADD CONSTRAINT channels_kind_check "
        "CHECK (kind IN ('WECOM', 'SMS', 'EMAIL', 'FEISHU'))"
    )
    op.execute("ALTER TABLE notification_jobs DROP CONSTRAINT notification_jobs_channel_kind_check")
    op.execute(
        "ALTER TABLE notification_jobs ADD CONSTRAINT notification_jobs_channel_kind_check "
        "CHECK (channel_kind IN ('INBOX', 'WECOM', 'SMS', 'EMAIL', 'FEISHU'))"
    )
    op.execute("ALTER TABLE notification_jobs ALTER COLUMN event_id DROP NOT NULL")
    op.execute(
        "ALTER TABLE notification_jobs ADD CONSTRAINT ck_notification_jobs_test_task "
        "CHECK ((stage = 'TEST') = (event_id IS NULL))"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM channels WHERE kind = 'FEISHU') THEN
                RAISE EXCEPTION 'FEISHU channel present, disable entry instead';
            END IF;
            IF EXISTS (SELECT 1 FROM notification_jobs WHERE stage = 'TEST') THEN
                RAISE EXCEPTION 'TEST notification jobs present, disable entry instead';
            END IF;
        END
        $$
        """
    )
    op.execute("ALTER TABLE notification_jobs DROP CONSTRAINT ck_notification_jobs_test_task")
    op.execute("ALTER TABLE notification_jobs ALTER COLUMN event_id SET NOT NULL")
    op.execute("ALTER TABLE notification_jobs DROP CONSTRAINT notification_jobs_channel_kind_check")
    op.execute(
        "ALTER TABLE notification_jobs ADD CONSTRAINT notification_jobs_channel_kind_check "
        f"CHECK (channel_kind IN {_ORIGINAL_JOB_KINDS})"
    )
    op.execute("ALTER TABLE channels DROP CONSTRAINT channels_kind_check")
    op.execute(
        "ALTER TABLE channels ADD CONSTRAINT channels_kind_check "
        f"CHECK (kind IN {_ORIGINAL_CHANNEL_KINDS})"
    )
