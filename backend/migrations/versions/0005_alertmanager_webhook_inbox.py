"""Alertmanager 纳管、Webhook batch/raw、租约与测试回执。

Revision ID: 0005_alertmanager_webhook_inbox
Revises: 0004_resources
Create Date: 2026-12-17

expand：只新增表。downgrade 删除本修订的对象，保留 Prometheus、资源与身份表。
DD-03 仍是 Proposed。202 只表示本修订的 raw 已提交，不是事件或通知成功。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_alertmanager_webhook_inbox"
down_revision = "0004_resources"
branch_labels = None
depends_on = None

_BUCKETS = (
    "'PENDING', 'QUARANTINE', 'TEST', 'NEW_EVENT', 'MERGED', 'STALE', "
    "'CLOSED_ACTIVE', 'RESOLVED', 'DEAD_LETTER'"
)


def upgrade() -> None:
    op.create_table(
        "am_clusters",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("api_endpoint", sa.Text(), nullable=False),
        sa.Column("credential_ref", sa.Text()),
        sa.Column("webhook_token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("previous_token_hash", sa.LargeBinary()),
        sa.Column("previous_valid_until", sa.DateTime(timezone=True)),
        sa.Column("config_epoch", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("ready_epoch", sa.BigInteger()),
        sa.Column("status", sa.Text(), nullable=False),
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
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_am_clusters_name"),
        sa.CheckConstraint(
            "api_endpoint ~ '^https://[^[:space:]]+$'",
            name="ck_am_clusters_https",
        ),
        sa.CheckConstraint(
            "credential_ref IS NULL OR credential_ref ~ '^secret://[a-z0-9][a-z0-9._/-]{0,80}$'",
            name="ck_am_clusters_credential_ref",
        ),
        sa.CheckConstraint(
            "octet_length(webhook_token_hash) = 32",
            name="ck_am_clusters_token_len",
        ),
        sa.CheckConstraint(
            "previous_token_hash IS NULL OR octet_length(previous_token_hash) = 32",
            name="ck_am_clusters_previous_len",
        ),
        sa.CheckConstraint(
            "(previous_token_hash IS NULL AND previous_valid_until IS NULL) OR "
            "(previous_token_hash IS NOT NULL AND previous_valid_until IS NOT NULL)",
            name="ck_am_clusters_previous_pair",
        ),
        sa.CheckConstraint("config_epoch >= 1", name="ck_am_clusters_epoch"),
        sa.CheckConstraint(
            "ready_epoch IS NULL OR ready_epoch = config_epoch",
            name="ck_am_clusters_ready_epoch",
        ),
        sa.CheckConstraint(
            "status IN ('REGISTERED', 'ACTIVE', 'DISABLED', 'ISOLATED')",
            name="ck_am_clusters_status",
        ),
        sa.UniqueConstraint("name", name="uq_am_clusters_name"),
    )

    op.create_table(
        "am_scopes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("am_id", sa.Uuid(), sa.ForeignKey("am_clusters.id"), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.UniqueConstraint("am_id", "scope_id", name="uq_am_scopes_pair"),
    )

    op.create_table(
        "prom_am_bindings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id"), nullable=False),
        sa.Column("am_id", sa.Uuid(), sa.ForeignKey("am_clusters.id"), nullable=False),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("prom_id", name="uq_prom_am_bindings_prom"),
    )
    op.create_index("ix_prom_am_bindings_am", "prom_am_bindings", ["am_id"])

    op.create_table(
        "webhook_batches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("am_id", sa.Uuid(), sa.ForeignKey("am_clusters.id"), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("truncated_count", sa.Integer(), nullable=False),
        sa.Column("truncation_marker", sa.Text()),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("alert_count", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.Text()),
        sa.Column("receiver", sa.Text()),
        sa.CheckConstraint("version = '4'", name="ck_webhook_batches_version"),
        sa.CheckConstraint("truncated_count >= 0", name="ck_webhook_batches_truncated"),
        sa.CheckConstraint("alert_count >= 0", name="ck_webhook_batches_count"),
        sa.CheckConstraint(
            "(truncated_count = 0 AND truncation_marker IS NULL) OR "
            "(truncated_count > 0 AND truncation_marker = 'TRUNCATED_ALERTS')",
            name="ck_webhook_batches_marker",
        ),
    )
    op.create_index("ix_webhook_batches_am_time", "webhook_batches", ["am_id", "received_at"])

    op.create_table(
        "webhook_test_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("am_id", sa.Uuid(), sa.ForeignKey("am_clusters.id"), nullable=False),
        sa.Column("prom_id", sa.Uuid(), sa.ForeignKey("prom_clusters.id")),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("config_epoch", sa.BigInteger(), nullable=False),
        sa.Column("marker_hash", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("webhook_batches.id")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("received_at", sa.DateTime(timezone=True)),
        sa.Column("detail", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("octet_length(marker_hash) = 32", name="ck_webhook_receipts_marker"),
        sa.CheckConstraint("config_epoch >= 1", name="ck_webhook_receipts_epoch"),
        sa.CheckConstraint(
            "status IN ('PENDING', 'RECEIVED', 'MISMATCH', 'EXPIRED')",
            name="ck_webhook_receipts_status",
        ),
        sa.UniqueConstraint("marker_hash", name="uq_webhook_receipts_marker"),
    )
    op.create_index("ix_webhook_receipts_am", "webhook_test_receipts", ["am_id", "created_at"])

    op.create_table(
        "raw_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "batch_id",
            sa.Uuid(),
            sa.ForeignKey("webhook_batches.id"),
            nullable=False,
        ),
        sa.Column("item_index", sa.Integer(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "receipt_scope_id",
            sa.Uuid(),
            sa.ForeignKey("scopes.id"),
            nullable=False,
        ),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id"), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column("source_status", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("starts_at_exact", sa.Text(), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("ends_at_exact", sa.Text()),
        sa.Column("labels", postgresql.JSONB(), nullable=False),
        sa.Column("annotations", postgresql.JSONB(), nullable=False),
        sa.Column("original_severity", sa.Text()),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Uuid()),
        sa.Column("rule_version_id", sa.Uuid()),
        sa.Column("event_id", sa.Uuid()),
        sa.Column("bucket", sa.Text(), nullable=False),
        sa.Column("binding_state", sa.Text(), nullable=False),
        sa.Column("isolation_reason", sa.Text()),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("error_code", sa.Text()),
        sa.Column("fingerprint", sa.Text()),
        sa.Column("generator_url", sa.Text()),
        sa.Column(
            "truncation_flags",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("field_truncations", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("item_index >= 0", name="ck_raw_alerts_index"),
        sa.CheckConstraint(
            "char_length(source_key) BETWEEN 1 AND 320",
            name="ck_raw_alerts_source_len",
        ),
        sa.CheckConstraint(
            "char_length(identity_key) BETWEEN 1 AND 128",
            name="ck_raw_alerts_identity_len",
        ),
        sa.CheckConstraint(
            "source_status IN ('FIRING', 'RESOLVED')",
            name="ck_raw_alerts_source_status",
        ),
        sa.CheckConstraint(
            "starts_at_exact ~ "
            "'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
            "(\\.[0-9]{1,9})?(Z|[+-][0-9]{2}:[0-9]{2})$'",
            name="ck_raw_alerts_starts_exact",
        ),
        sa.CheckConstraint("severity IN ('P1', 'P2', 'P3', 'P4')", name="ck_raw_alerts_severity"),
        sa.CheckConstraint(f"bucket IN ({_BUCKETS})", name="ck_raw_alerts_bucket"),
        sa.CheckConstraint(
            "binding_state IN ('UNBOUND', 'QUARANTINE', 'TEST')",
            name="ck_raw_alerts_binding",
        ),
        sa.CheckConstraint(
            "(bucket = 'QUARANTINE' AND binding_state = 'QUARANTINE' "
            "AND isolation_reason IS NOT NULL) OR "
            "(bucket = 'TEST' AND binding_state = 'TEST' AND isolation_reason IS NULL) OR "
            "(bucket NOT IN ('QUARANTINE', 'TEST') AND binding_state = 'UNBOUND' "
            "AND isolation_reason IS NULL)",
            name="ck_raw_alerts_isolation",
        ),
        sa.CheckConstraint(
            "isolation_reason IS NULL OR isolation_reason IN ("
            "'unknown_source', 'missing_source', 'disabled', 'isolated', "
            "'test_marker_unknown')",
            name="ck_raw_alerts_reason",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_raw_alerts_attempts"),
        sa.CheckConstraint(
            "resource_id IS NULL AND rule_version_id IS NULL",
            name="ck_raw_alerts_no_fabricated_binding",
        ),
        sa.UniqueConstraint("batch_id", "item_index", name="uq_raw_alerts_batch_item"),
    )
    op.create_index(
        "ix_raw_alerts_claim",
        "raw_alerts",
        ["available_at", "id"],
        postgresql_where=sa.text("bucket = 'PENDING'"),
    )
    op.create_index(
        "ix_raw_alerts_receipt",
        "raw_alerts",
        ["receipt_scope_id", "received_at", "source_status"],
    )
    op.create_index(
        "ix_raw_alerts_identity",
        "raw_alerts",
        ["source_key", "identity_key", "starts_at"],
    )
    op.create_index("ix_raw_alerts_lease", "raw_alerts", ["lease_until"])
    op.execute(
        sa.text(
            """
            CREATE FUNCTION raw_alerts_guard_origin() RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF NEW.receipt_scope_id IS DISTINCT FROM OLD.receipt_scope_id
                   OR NEW.received_at IS DISTINCT FROM OLD.received_at
                   OR NEW.batch_id IS DISTINCT FROM OLD.batch_id
                   OR NEW.item_index IS DISTINCT FROM OLD.item_index
                THEN
                    RAISE EXCEPTION 'raw alert origin is immutable';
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
            CREATE TRIGGER trg_raw_alerts_origin
            BEFORE UPDATE ON raw_alerts
            FOR EACH ROW
            EXECUTE FUNCTION raw_alerts_guard_origin()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_raw_alerts_origin ON raw_alerts"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS raw_alerts_guard_origin()"))
    op.drop_table("raw_alerts")
    op.drop_table("webhook_test_receipts")
    op.drop_table("webhook_batches")
    op.drop_table("prom_am_bindings")
    op.drop_table("am_scopes")
    op.drop_table("am_clusters")
