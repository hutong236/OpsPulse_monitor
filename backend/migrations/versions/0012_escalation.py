"""Isolated notification window and preview history. No production delivery hooks."""

from alembic import op

revision = "0012_escalation"
down_revision = "0011_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE notification_windows(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), scope_id uuid NOT NULL REFERENCES scopes(id),
      starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL CHECK(ends_at>starts_at),
      resource_id uuid, severity text CHECK(severity IN ('P1','P2','P3','P4')),
      all_scope boolean NOT NULL DEFAULT false, enabled boolean NOT NULL DEFAULT true,
      version bigint NOT NULL DEFAULT 1 CHECK(version>0),
      FOREIGN KEY(scope_id,resource_id) REFERENCES resources(scope_id,id),
      CHECK(all_scope=(resource_id IS NULL AND severity IS NULL)))""")
    op.execute("""CREATE INDEX ix_windows_scope ON notification_windows
         (scope_id,ends_at,starts_at,id)""")
    op.execute("""CREATE TABLE notification_stages(
      scope_id uuid NOT NULL,event_id uuid NOT NULL,stage text NOT NULL,
      interval_key text NOT NULL DEFAULT '-', due_at timestamptz NOT NULL,
      recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      channels text[] NOT NULL, muted boolean NOT NULL,roles jsonb NOT NULL,
      PRIMARY KEY(event_id,stage,interval_key),
      FOREIGN KEY(scope_id,event_id) REFERENCES alert_events(scope_id,id),
      CHECK((stage='MUTE_END')=(interval_key<>'-')))""")
    op.execute("""CREATE TABLE notification_observations(
      scope_id uuid NOT NULL,event_id uuid NOT NULL,
      observed_start timestamptz NOT NULL, observed_end timestamptz NOT NULL,
      PRIMARY KEY(event_id,observed_start), CHECK(observed_start<observed_end),
      FOREIGN KEY(scope_id,event_id) REFERENCES alert_events(scope_id,id))""")
    op.execute("""CREATE TRIGGER immutable_stage BEFORE UPDATE OR DELETE
        ON notification_stages FOR EACH ROW EXECUTE FUNCTION immutable_notify_log()""")


def downgrade() -> None:
    op.execute("""LOCK TABLE notification_windows,notification_stages,notification_observations
        IN ACCESS EXCLUSIVE MODE""")
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM notification_windows) OR EXISTS(SELECT 1 FROM notification_stages)
           OR EXISTS(SELECT 1 FROM notification_observations) THEN
          RAISE EXCEPTION 'preserve window history';
        END IF;
    END $$""")
    for table in ("notification_observations", "notification_stages", "notification_windows"):
        op.drop_table(table)
