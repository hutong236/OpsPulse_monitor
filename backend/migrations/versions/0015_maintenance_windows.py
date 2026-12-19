"""AM 维护窗口与逐目标 Silence 状态（S7-01 / #26）。expand-only，降级 DROP TABLE。"""

from alembic import op

revision = "0015_maintenance_windows"
down_revision = "0014_audit_query_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE maintenance_windows(
      id uuid PRIMARY KEY,
      scope_id uuid NOT NULL REFERENCES scopes(id),
      starts_at timestamptz NOT NULL,
      ends_at timestamptz NOT NULL,
      matcher jsonb NOT NULL,
      state text NOT NULL CHECK(state IN
        ('PENDING','ACTIVE','PARTIAL','FAILED','ENDING','ENDED')),
      preview_hash text NOT NULL,
      idempotency_key text NOT NULL,
      version bigint NOT NULL DEFAULT 1,
      created_by uuid REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      CHECK(starts_at < ends_at),
      UNIQUE(scope_id,idempotency_key),
      UNIQUE(scope_id,id)
    )""")
    op.execute("""
    CREATE TABLE maintenance_silences(
      id uuid PRIMARY KEY,
      window_id uuid NOT NULL REFERENCES maintenance_windows(id),
      am_id uuid NOT NULL REFERENCES am_clusters(id),
      silence_id text,
      desired_state text NOT NULL CHECK(desired_state IN ('SILENCED','EXPIRED')),
      applied_state text NOT NULL DEFAULT 'PENDING' CHECK(applied_state IN
        ('PENDING','ACTIVE','FAILED','EXPIRED')),
      error_code text,
      version bigint NOT NULL DEFAULT 1,
      UNIQUE(window_id,am_id)
    )""")
    op.execute("CREATE INDEX ix_mw_scope_state ON maintenance_windows(scope_id,state,starts_at)")
    op.execute("CREATE INDEX ix_ms_window ON maintenance_silences(window_id)")


def downgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
        LOCK TABLE maintenance_silences, maintenance_windows IN ACCESS EXCLUSIVE MODE;
        IF (SELECT count(*) FROM maintenance_silences)
             + (SELECT count(*) FROM maintenance_windows) > 0 THEN
            RAISE EXCEPTION 'maintenance history present; refusing destructive downgrade';
        END IF;
    END $$;""")
    op.execute("DROP INDEX IF EXISTS ix_ms_window")
    op.execute("DROP INDEX IF EXISTS ix_mw_scope_state")
    op.execute("DROP TABLE IF EXISTS maintenance_silences")
    op.execute("DROP TABLE IF EXISTS maintenance_windows")
