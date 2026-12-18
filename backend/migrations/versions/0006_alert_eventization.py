"""告警身份、事件、成员与时间线。

Revision ID: 0006_alert_eventization
Revises: 0005_alertmanager_webhook_inbox
Create Date: 2026-12-18

expand：新增事件化表，并给 raw 补上可空的事件/资源外键。
downgrade 删除这些对象，回到 0005。receipt_scope_id 的不可变触发器保持不动。
DD-04 已批准：created_severity 不可更新。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_alert_eventization"
down_revision = "0005_alertmanager_webhook_inbox"
branch_labels = None
depends_on = None

_REASONS = (
    "'unknown_source', 'missing_source', 'disabled', 'isolated', "
    "'test_marker_unknown', 'severity_conflict', 'resource_conflict', "
    "'scope_conflict', 'source_untrusted'"
)
_OLD_REASONS = "'unknown_source', 'missing_source', 'disabled', 'isolated', 'test_marker_unknown'"


def upgrade() -> None:
    op.create_table(
        "alert_identities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id")),
        sa.Column("mapping_state", sa.Text()),
        sa.Column("bound_severity", sa.Text()),
        sa.Column("severity_anomaly", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latest_starts_at", sa.DateTime(timezone=True)),
        sa.Column("latest_starts_at_exact", sa.Text()),
        sa.Column("generation_status", sa.Text()),
        sa.Column("current_member_id", sa.Uuid()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retire_after", sa.DateTime(timezone=True)),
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
            "char_length(source_key) BETWEEN 1 AND 320",
            name="ck_alert_identities_source",
        ),
        sa.CheckConstraint(
            "char_length(identity_key) BETWEEN 1 AND 128",
            name="ck_alert_identities_key",
        ),
        sa.CheckConstraint(
            "mapping_state IS NULL OR mapping_state IN ('BOUND', 'PENDING_BIND')",
            name="ck_alert_identities_mapping",
        ),
        sa.CheckConstraint(
            "bound_severity IS NULL OR bound_severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_alert_identities_severity",
        ),
        sa.CheckConstraint(
            "(mapping_state IS NULL AND bound_severity IS NULL AND resource_id IS NULL) OR "
            "(mapping_state = 'PENDING_BIND' AND bound_severity IS NOT NULL "
            "AND resource_id IS NULL) OR "
            "(mapping_state = 'BOUND' AND bound_severity IS NOT NULL "
            "AND resource_id IS NOT NULL)",
            name="ck_alert_identities_binding",
        ),
        sa.CheckConstraint(
            "generation_status IS NULL OR generation_status IN ('ACTIVE', 'RESOLVED')",
            name="ck_alert_identities_generation",
        ),
        sa.CheckConstraint(
            "("
            "latest_starts_at IS NULL AND latest_starts_at_exact IS NULL "
            "AND generation_status IS NULL AND current_member_id IS NULL"
            ") OR ("
            "latest_starts_at IS NOT NULL AND latest_starts_at_exact IS NOT NULL "
            "AND generation_status IS NOT NULL AND current_member_id IS NOT NULL"
            ")",
            name="ck_alert_identities_watermark",
        ),
        sa.CheckConstraint("version >= 1", name="ck_alert_identities_version"),
        sa.UniqueConstraint("source_key", "identity_key", name="uq_alert_identities_k"),
    )
    op.create_index("ix_alert_identities_scope", "alert_identities", ["scope_id"])

    op.create_table(
        "alert_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False, server_default="AUTO"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("alertname", sa.Text()),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text()),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id")),
        sa.Column("created_severity", sa.Text(), nullable=False),
        sa.Column("current_severity", sa.Text(), nullable=False),
        sa.Column("lifecycle_status", sa.Text(), nullable=False),
        sa.Column("notification_muted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("assignee_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("claimed_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("last_firing_at", sa.DateTime(timezone=True)),
        sa.Column("repeat_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("close_reason", sa.Text()),
        sa.Column("close_description", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("mapping_state", sa.Text(), nullable=False),
        sa.Column("severity_anomaly", sa.Boolean(), nullable=False, server_default=sa.false()),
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
        sa.CheckConstraint("source_type IN ('AUTO', 'MANUAL')", name="ck_alert_events_source"),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 256", name="ck_alert_events_title"),
        sa.CheckConstraint(
            "created_severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_alert_events_created_severity",
        ),
        sa.CheckConstraint(
            "current_severity IN ('P1', 'P2', 'P3', 'P4')",
            name="ck_alert_events_current_severity",
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('FIRING', 'PROCESSING', 'RECOVERED', 'CLOSED')",
            name="ck_alert_events_lifecycle",
        ),
        sa.CheckConstraint(
            "mapping_state IN ('BOUND', 'PENDING_BIND', 'QUARANTINE')",
            name="ck_alert_events_mapping",
        ),
        sa.CheckConstraint(
            "(mapping_state = 'BOUND' AND resource_id IS NOT NULL) OR "
            "(mapping_state <> 'BOUND' AND resource_id IS NULL)",
            name="ck_alert_events_resource",
        ),
        sa.CheckConstraint("repeat_count >= 0", name="ck_alert_events_repeat"),
        sa.CheckConstraint("version >= 1", name="ck_alert_events_version"),
        sa.CheckConstraint(
            "(owner_id IS NULL AND claimed_at IS NULL) OR "
            "(owner_id IS NOT NULL AND claimed_at IS NOT NULL)",
            name="ck_alert_events_owner_pair",
        ),
        sa.CheckConstraint(
            "lifecycle_status <> 'PROCESSING' OR owner_id IS NOT NULL",
            name="ck_alert_events_processing",
        ),
        sa.CheckConstraint(
            "lifecycle_status <> 'RECOVERED' OR resolved_at IS NOT NULL",
            name="ck_alert_events_recovered",
        ),
        sa.CheckConstraint(
            "lifecycle_status <> 'CLOSED' OR closed_at IS NOT NULL",
            name="ck_alert_events_closed",
        ),
        sa.CheckConstraint(
            "lifecycle_status <> 'FIRING' OR ("
            "resolved_at IS NULL AND closed_at IS NULL AND owner_id IS NULL)",
            name="ck_alert_events_firing",
        ),
        sa.CheckConstraint(
            "char_length(source_key) BETWEEN 1 AND 320",
            name="ck_alert_events_source_key",
        ),
        sa.CheckConstraint(
            "char_length(identity_key) BETWEEN 1 AND 128",
            name="ck_alert_events_identity_key",
        ),
        sa.UniqueConstraint("scope_id", "id", name="uq_alert_events_scope_id"),
    )
    op.execute(
        sa.text(
            """
            ALTER TABLE alert_events
            ADD COLUMN severity_rank smallint GENERATED ALWAYS AS (
                CASE current_severity
                    WHEN 'P1' THEN 1
                    WHEN 'P2' THEN 2
                    WHEN 'P3' THEN 3
                    WHEN 'P4' THEN 4
                END
            ) STORED NOT NULL
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION alert_events_guard_created_severity() RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF NEW.created_severity IS DISTINCT FROM OLD.created_severity THEN
                    RAISE EXCEPTION 'created_severity is immutable';
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_alert_events_created_severity
            BEFORE UPDATE ON alert_events
            FOR EACH ROW
            EXECUTE FUNCTION alert_events_guard_created_severity()
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE INDEX ix_alert_events_list
            ON alert_events (scope_id, lifecycle_status, severity_rank, created_at DESC, id)
            """
        )
    )
    op.create_index("ix_alert_events_created", "alert_events", ["scope_id", "created_at"])
    op.create_index("ix_alert_events_closed", "alert_events", ["scope_id", "closed_at"])
    op.create_index("ix_alert_events_claimed", "alert_events", ["scope_id", "claimed_at"])
    op.create_index("ix_alert_events_resolved", "alert_events", ["scope_id", "resolved_at"])
    op.create_index("ix_alert_events_resource", "alert_events", ["resource_id"])
    op.create_index("ix_alert_events_source", "alert_events", ["scope_id", "source_key"])

    op.create_table(
        "alert_event_members",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "identity_id",
            sa.Uuid(),
            sa.ForeignKey("alert_identities.id"),
            nullable=False,
        ),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("starts_at_exact", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Uuid()),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id")),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("severity_anomaly", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("original_severity", sa.Text()),
        sa.Column("source_state", sa.Text(), nullable=False),
        sa.Column("last_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("raw_id", sa.Uuid(), sa.ForeignKey("raw_alerts.id")),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("annotations", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint(
            "severity IN ('P1', 'P2', 'P3', 'P4')", name="ck_alert_members_severity"
        ),
        sa.CheckConstraint(
            "source_state IN ('ACTIVE', 'RESOLVED', 'SUPERSEDED')",
            name="ck_alert_members_state",
        ),
        sa.CheckConstraint(
            "(source_state = 'ACTIVE' AND resolved_at IS NULL) OR "
            "(source_state = 'RESOLVED' AND resolved_at IS NOT NULL) OR "
            "(source_state = 'SUPERSEDED')",
            name="ck_alert_members_resolved",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(labels) = 'object' AND jsonb_typeof(annotations) = 'object'",
            name="ck_alert_members_json",
        ),
        sa.UniqueConstraint(
            "source_key",
            "identity_key",
            "starts_at_exact",
            name="uq_alert_members_generation",
        ),
        sa.UniqueConstraint("identity_id", "id", name="uq_alert_members_identity_id"),
        sa.ForeignKeyConstraint(
            ["scope_id", "event_id"],
            ["alert_events.scope_id", "alert_events.id"],
            name="fk_alert_members_event",
        ),
    )
    op.execute(
        sa.text(
            """
            CREATE UNIQUE INDEX uq_alert_members_one_active
            ON alert_event_members (identity_id)
            WHERE source_state = 'ACTIVE'
            """
        )
    )
    op.create_index(
        "ix_alert_members_event_state",
        "alert_event_members",
        ["event_id", "source_state"],
    )
    op.create_index(
        "ix_alert_members_resource",
        "alert_event_members",
        ["resource_id", "source_state", "severity"],
    )
    op.create_foreign_key(
        "fk_alert_identities_current_member",
        "alert_identities",
        "alert_event_members",
        ["id", "current_member_id"],
        ["identity_id", "id"],
    )

    op.create_table(
        "alert_timelines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("metadata", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("seq >= 1", name="ck_alert_timelines_seq"),
        sa.CheckConstraint(
            "actor_type IN ('USER', 'SYSTEM')",
            name="ck_alert_timelines_actor",
        ),
        sa.CheckConstraint("jsonb_typeof(metadata) = 'object'", name="ck_alert_timelines_meta"),
        sa.UniqueConstraint("event_id", "seq", name="uq_alert_timelines_seq"),
        sa.ForeignKeyConstraint(
            ["scope_id", "event_id"],
            ["alert_events.scope_id", "alert_events.id"],
            name="fk_alert_timelines_event",
        ),
    )
    op.create_index("ix_alert_timelines_event", "alert_timelines", ["event_id", "seq"])

    op.create_table(
        "alert_raw_outcomes",
        sa.Column("raw_id", sa.Uuid(), sa.ForeignKey("raw_alerts.id"), primary_key=True),
        sa.Column("result_bucket", sa.Text(), nullable=False),
        sa.Column("binding_state", sa.Text(), nullable=False),
        sa.Column("isolation_reason", sa.Text()),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("alert_events.id")),
        sa.Column("member_id", sa.Uuid(), sa.ForeignKey("alert_event_members.id")),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id")),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.CheckConstraint(
            "result_bucket IN ("
            "'NEW_EVENT', 'MERGED', 'STALE', 'CLOSED_ACTIVE', 'RESOLVED', 'QUARANTINE')",
            name="ck_alert_outcomes_bucket",
        ),
        sa.CheckConstraint(
            "binding_state IN ('UNBOUND', 'QUARANTINE', 'TEST')",
            name="ck_alert_outcomes_binding",
        ),
    )

    op.drop_constraint("ck_raw_alerts_no_fabricated_binding", "raw_alerts", type_="check")
    op.create_check_constraint(
        "ck_raw_alerts_rule_version_empty",
        "raw_alerts",
        "rule_version_id IS NULL",
    )
    op.create_foreign_key(
        "fk_raw_alerts_event",
        "raw_alerts",
        "alert_events",
        ["event_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_raw_alerts_resource",
        "raw_alerts",
        "resources",
        ["resource_id"],
        ["id"],
    )
    op.drop_constraint("ck_raw_alerts_reason", "raw_alerts", type_="check")
    op.create_check_constraint(
        "ck_raw_alerts_reason",
        "raw_alerts",
        f"isolation_reason IS NULL OR isolation_reason IN ({_REASONS})",
    )


def downgrade() -> None:
    op.drop_constraint("fk_raw_alerts_resource", "raw_alerts", type_="foreignkey")
    op.drop_constraint("fk_raw_alerts_event", "raw_alerts", type_="foreignkey")
    op.execute(
        sa.text(
            """
            UPDATE raw_alerts
            SET event_id = NULL,
                resource_id = NULL,
                bucket = 'PENDING',
                binding_state = 'UNBOUND',
                isolation_reason = NULL,
                lease_token = NULL,
                lease_until = NULL,
                processed_at = NULL
            WHERE event_id IS NOT NULL
               OR resource_id IS NOT NULL
               OR isolation_reason IN (
                    'severity_conflict', 'resource_conflict',
                    'scope_conflict', 'source_untrusted'
               )
            """
        )
    )
    op.drop_constraint("ck_raw_alerts_reason", "raw_alerts", type_="check")
    op.create_check_constraint(
        "ck_raw_alerts_reason",
        "raw_alerts",
        f"isolation_reason IS NULL OR isolation_reason IN ({_OLD_REASONS})",
    )
    op.drop_constraint("ck_raw_alerts_rule_version_empty", "raw_alerts", type_="check")
    op.create_check_constraint(
        "ck_raw_alerts_no_fabricated_binding",
        "raw_alerts",
        "resource_id IS NULL AND rule_version_id IS NULL",
    )
    op.drop_table("alert_raw_outcomes")
    op.drop_table("alert_timelines")
    op.drop_constraint(
        "fk_alert_identities_current_member",
        "alert_identities",
        type_="foreignkey",
    )
    op.execute(sa.text("DROP INDEX IF EXISTS uq_alert_members_one_active"))
    op.drop_table("alert_event_members")
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_alert_events_created_severity ON alert_events"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS alert_events_guard_created_severity()"))
    op.drop_table("alert_events")
    op.drop_index("ix_alert_identities_scope", table_name="alert_identities")
    op.drop_table("alert_identities")
