"""告警处置、显式 5 分钟同域聚合锁、备注、通知意图出箱与只增保护。

Revision ID: 0009_alert_disposal
Revises: 0008_rule_releases
Create Date: 2026-12-18

expand：
- alert_events 新增 aggregation_key、source_still_firing、close_reason 枚举约束与筛选索引，
  并按当前 ACTIVE 成员回填 source_still_firing。
- 新增 aggregation_locks、alert_notes（只增）、alert_notification_intents（供 S5 出箱）。
- 为 alert_timelines、alert_notes 增加 BEFORE UPDATE OR DELETE 行级只增保护触发器。
downgrade 仅删除 0009 新增对象，不丢失事件、水位、成员与时间线数据。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_alert_disposal"
down_revision = "0008_rule_releases"
branch_labels = None
depends_on = None

_CLOSE_REASONS = "'RESOLVED_CONFIRMED', 'FALSE_POSITIVE', 'DUPLICATE', 'KNOWN_ISSUE', 'OTHER'"
_INTENT_TYPES = (
    "'EVENT_CREATED', 'EVENT_ESCALATED', 'EVENT_CLAIMED', "
    "'EVENT_ASSIGNED', 'EVENT_HANDOVER', 'EVENT_RECOVERED', 'EVENT_CLOSED'"
)


def upgrade() -> None:
    op.add_column("alert_events", sa.Column("aggregation_key", sa.Text(), nullable=True))
    op.add_column(
        "alert_events",
        sa.Column(
            "source_still_firing",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_check_constraint(
        "ck_alert_events_aggregation_key",
        "alert_events",
        "aggregation_key IS NULL OR char_length(aggregation_key) BETWEEN 1 AND 512",
    )
    op.create_check_constraint(
        "ck_alert_events_close_reason",
        "alert_events",
        f"close_reason IS NULL OR close_reason IN ({_CLOSE_REASONS})",
    )
    op.execute(
        sa.text(
            """
            UPDATE alert_events e
            SET source_still_firing = EXISTS (
                SELECT 1
                FROM alert_event_members m
                WHERE m.event_id = e.id
                  AND m.source_state = 'ACTIVE'
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE INDEX ix_alert_events_aggregation
            ON alert_events (scope_id, aggregation_key, created_at, id)
            WHERE aggregation_key IS NOT NULL
              AND lifecycle_status IN ('FIRING', 'PROCESSING')
            """
        )
    )
    op.create_index(
        "ix_alert_events_residual",
        "alert_events",
        ["scope_id", "source_still_firing", "lifecycle_status"],
    )
    op.create_index(
        "ix_alert_events_owner",
        "alert_events",
        ["scope_id", "owner_id"],
    )

    op.create_table(
        "aggregation_locks",
        sa.Column("group_key", sa.Text(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column(
            "last_used_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "char_length(group_key) BETWEEN 1 AND 512",
            name="ck_aggregation_locks_key",
        ),
    )
    op.create_index(
        "ix_aggregation_locks_scope",
        "aggregation_locks",
        ["scope_id", "last_used_at"],
    )

    op.create_table(
        "alert_notes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("timeline_seq", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.CheckConstraint(
            "char_length(body) BETWEEN 1 AND 2000",
            name="ck_alert_notes_body",
        ),
        sa.CheckConstraint("timeline_seq >= 1", name="ck_alert_notes_seq"),
        sa.ForeignKeyConstraint(
            ["scope_id", "event_id"],
            ["alert_events.scope_id", "alert_events.id"],
            name="fk_alert_notes_event",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "timeline_seq"],
            ["alert_timelines.event_id", "alert_timelines.seq"],
            name="fk_alert_notes_timeline",
        ),
    )
    op.create_index(
        "ix_alert_notes_event",
        "alert_notes",
        ["event_id", "created_at", "id"],
    )

    op.create_table(
        "alert_notification_intents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("intent_type", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("lifecycle_status", sa.Text(), nullable=False),
        sa.Column(
            "source_still_firing",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="PENDING"),
        sa.Column("dedupe_key", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.CheckConstraint(
            f"intent_type IN ({_INTENT_TYPES})",
            name="ck_alert_intents_type",
        ),
        sa.CheckConstraint(
            "severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_alert_intents_severity",
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('FIRING', 'PROCESSING', 'RECOVERED', 'CLOSED')",
            name="ck_alert_intents_lifecycle",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'CANCELLED', 'DISPATCHED')",
            name="ck_alert_intents_status",
        ),
        sa.CheckConstraint(
            "char_length(dedupe_key) BETWEEN 1 AND 256",
            name="ck_alert_intents_dedupe",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(payload) = 'object'",
            name="ck_alert_intents_payload",
        ),
        sa.UniqueConstraint("dedupe_key", name="uq_alert_intents_dedupe"),
        sa.ForeignKeyConstraint(
            ["scope_id", "event_id"],
            ["alert_events.scope_id", "alert_events.id"],
            name="fk_alert_intents_event",
        ),
    )
    op.create_index(
        "ix_alert_intents_event",
        "alert_notification_intents",
        ["scope_id", "event_id", "created_at"],
    )
    op.create_index(
        "ix_alert_intents_status",
        "alert_notification_intents",
        ["status", "created_at"],
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION alert_append_only_guard() RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_alert_timelines_append_only
            BEFORE UPDATE OR DELETE ON alert_timelines
            FOR EACH ROW
            EXECUTE FUNCTION alert_append_only_guard()
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_alert_notes_append_only
            BEFORE UPDATE OR DELETE ON alert_notes
            FOR EACH ROW
            EXECUTE FUNCTION alert_append_only_guard()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_alert_notes_append_only ON alert_notes"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_alert_timelines_append_only ON alert_timelines"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS alert_append_only_guard()"))

    op.drop_index("ix_alert_intents_status", table_name="alert_notification_intents")
    op.drop_index("ix_alert_intents_event", table_name="alert_notification_intents")
    op.drop_table("alert_notification_intents")

    op.drop_index("ix_alert_notes_event", table_name="alert_notes")
    op.drop_table("alert_notes")

    op.drop_index("ix_aggregation_locks_scope", table_name="aggregation_locks")
    op.drop_table("aggregation_locks")

    op.drop_index("ix_alert_events_owner", table_name="alert_events")
    op.drop_index("ix_alert_events_residual", table_name="alert_events")
    op.execute(sa.text("DROP INDEX IF EXISTS ix_alert_events_aggregation"))
    op.drop_constraint("ck_alert_events_close_reason", "alert_events", type_="check")
    op.drop_constraint("ck_alert_events_aggregation_key", "alert_events", type_="check")
    op.drop_column("alert_events", "source_still_firing")
    op.drop_column("alert_events", "aggregation_key")
