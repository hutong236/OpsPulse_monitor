"""身份、会话、RBAC、审计与幂等键。

Revision ID: 0002_identity_rbac
Revises: 0001_platform_schema
Create Date: 2026-12-17

expand：只新增表和种子，不改 0001。downgrade 删除本修订的对象。
Issue #10 写明表名 idempotency_keys；设计 01 的同义名称是 idempotency_requests。
种子不含用户和口令。DD-02 / DD-06 仍是 Proposed。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.domains.identity.catalog import PERMISSIONS, QUARANTINE_SCOPE_ID, SYSTEM_ROLES, stable_id

revision = "0002_identity_rbac"
down_revision = "0001_platform_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scopes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("kind IN ('BUSINESS', 'QUARANTINE')", name="ck_scopes_kind"),
        sa.CheckConstraint("char_length(code) BETWEEN 2 AND 64", name="ck_scopes_code_len"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_scopes_name_len"),
        sa.CheckConstraint("code = lower(code)", name="ck_scopes_code_lower"),
        sa.UniqueConstraint("code", name="uq_scopes_code"),
    )
    op.create_index(
        "uq_scopes_single_quarantine",
        "scopes",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("kind = 'QUARANTINE'"),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auth_epoch", sa.BigInteger(), nullable=False, server_default="1"),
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
        sa.CheckConstraint("username = lower(username)", name="ck_users_username_lower"),
        sa.CheckConstraint(
            "username ~ '^[a-z][a-z0-9._-]{2,63}$'",
            name="ck_users_username_shape",
        ),
        sa.CheckConstraint("char_length(display_name) BETWEEN 1 AND 128", name="ck_users_name_len"),
        sa.CheckConstraint("char_length(password_hash) >= 20", name="ck_users_password_hash"),
        sa.CheckConstraint("auth_epoch >= 1", name="ck_users_epoch"),
    )
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)

    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
        sa.CheckConstraint("code = lower(code)", name="ck_roles_code_lower"),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9._-]{1,63}$'", name="ck_roles_code_shape"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 128", name="ck_roles_name_len"),
        sa.UniqueConstraint("code", name="uq_roles_code"),
    )

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("binding", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("binding IN ('SCOPED', 'GLOBAL')", name="ck_permissions_binding"),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9._-]{1,63}$'", name="ck_permissions_code"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )

    op.create_table(
        "user_roles",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "role_id", sa.Uuid(), sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id", name="pk_user_roles"),
    )
    op.create_table(
        "role_permissions",
        sa.Column(
            "role_id", sa.Uuid(), sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "permission_id",
            sa.Uuid(),
            sa.ForeignKey("permissions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
    )
    op.create_table(
        "role_scopes",
        sa.Column(
            "role_id", sa.Uuid(), sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "scope_id", sa.Uuid(), sa.ForeignKey("scopes.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.PrimaryKeyConstraint("role_id", "scope_id", name="pk_role_scopes"),
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("csrf_hash", sa.LargeBinary(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("auth_epoch", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("kind IN ('BOOTSTRAP', 'USER')", name="ck_sessions_kind"),
        sa.CheckConstraint(
            "(kind = 'BOOTSTRAP' AND user_id IS NULL AND auth_epoch = 0) OR "
            "(kind = 'USER' AND user_id IS NOT NULL AND auth_epoch >= 1)",
            name="ck_sessions_kind_user",
        ),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
    )
    op.create_index("ix_sessions_user_revoked", "sessions", ["user_id", "revoked_at"])
    op.create_index("ix_sessions_expires", "sessions", ["expires_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("scope_id", sa.Uuid(), sa.ForeignKey("scopes.id", ondelete="RESTRICT")),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("object_type", sa.Text(), nullable=False),
        sa.Column("object_id", sa.Uuid()),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("before", postgresql.JSONB()),
        sa.Column("after", postgresql.JSONB()),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "actor_type IN ('USER', 'SYSTEM', 'ANONYMOUS')",
            name="ck_audit_actor_type",
        ),
        sa.CheckConstraint(
            "result IN ('SUCCESS', 'FAILURE', 'DENIED')",
            name="ck_audit_result",
        ),
    )
    op.create_index("ix_audit_scope_time", "audit_logs", ["scope_id", "occurred_at"])
    op.create_index("ix_audit_request", "audit_logs", ["request_id"])
    op.create_index("ix_audit_actor_time", "audit_logs", ["actor_id", "occurred_at"])
    op.execute(
        sa.text(
            """
            CREATE FUNCTION audit_logs_reject_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'audit_logs is append-only';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER audit_logs_append_only
            BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION audit_logs_reject_mutation()
            """
        )
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_key", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("status_code", sa.Integer()),
        sa.Column("response", postgresql.JSONB()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("char_length(key) BETWEEN 1 AND 200", name="ck_idempotency_key_len"),
        sa.CheckConstraint("char_length(request_hash) = 64", name="ck_idempotency_hash_len"),
        sa.UniqueConstraint(
            "actor_key",
            "operation",
            "key",
            name="uq_idempotency_actor_operation_key",
        ),
    )
    _seed()


def _seed() -> None:
    bind = op.get_bind()
    for item in PERMISSIONS:
        bind.execute(
            sa.text(
                """
                INSERT INTO permissions (id, code, name, binding)
                VALUES (:id, :code, :name, :binding)
                """
            ),
            {"id": item.id, "code": item.code, "name": item.name, "binding": item.binding},
        )
    for role in SYSTEM_ROLES:
        bind.execute(
            sa.text(
                """
                INSERT INTO roles (id, code, name, system)
                VALUES (:id, :code, :name, true)
                """
            ),
            {"id": role.id, "code": role.code, "name": role.name},
        )
        for code in role.permissions:
            bind.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (role_id, permission_id)
                    VALUES (:role_id, :permission_id)
                    """
                ),
                {"role_id": role.id, "permission_id": stable_id("permission", code)},
            )
    bind.execute(
        sa.text(
            """
            INSERT INTO scopes (id, code, name, kind, enabled)
            VALUES (:id, 'quarantine', '待绑定隔离域', 'QUARANTINE', true)
            """
        ),
        {"id": QUARANTINE_SCOPE_ID},
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.execute(sa.text("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs"))
    op.drop_table("audit_logs")
    op.execute(sa.text("DROP FUNCTION IF EXISTS audit_logs_reject_mutation()"))
    op.drop_table("sessions")
    op.drop_table("user_roles")
    op.drop_table("role_scopes")
    op.drop_table("role_permissions")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_table("scopes")
