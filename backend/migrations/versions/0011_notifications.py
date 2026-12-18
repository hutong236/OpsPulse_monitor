"""Scoped contacts, synthetic delivery ledger and private inbox."""

from alembic import op

revision = "0011_notifications"
down_revision = "0010_manual_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE contacts(
      scope_id uuid REFERENCES scopes(id), user_id uuid REFERENCES users(id),
      enabled boolean NOT NULL DEFAULT true, config_epoch bigint NOT NULL DEFAULT 1,
      endpoint_refs jsonb NOT NULL DEFAULT '{}', PRIMARY KEY(scope_id,user_id))""")
    op.execute("""CREATE TABLE notification_groups(
      scope_id uuid NOT NULL, role text NOT NULL CHECK(role IN
        ('FIRST_ONCALL','SECOND_OWNER','MANAGER','APP_OWNER')), user_id uuid NOT NULL,
      PRIMARY KEY(scope_id,role,user_id),
      FOREIGN KEY(scope_id,user_id) REFERENCES contacts(scope_id,user_id))""")
    op.execute("""CREATE TABLE channels(
      kind text PRIMARY KEY CHECK(kind IN ('WECOM','SMS','EMAIL')),
      enabled boolean NOT NULL DEFAULT false, credential_ref text, endpoint_ref text,
      config_epoch bigint NOT NULL DEFAULT 1, verified_epoch bigint,
      CHECK(verified_epoch IS NULL OR (verified_epoch=config_epoch AND enabled)))""")
    op.execute("""CREATE TABLE policy_versions(
      scope_id uuid REFERENCES scopes(id),version bigint NOT NULL,
      snapshot jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(scope_id,version))""")
    op.execute("""CREATE TABLE notification_jobs(
      id uuid PRIMARY KEY, scope_id uuid NOT NULL, event_id uuid NOT NULL,
      recipient_user_id uuid NOT NULL, stage text NOT NULL DEFAULT 'INITIAL',
      interval_key text NOT NULL DEFAULT '-',channel_kind text NOT NULL
        CHECK(channel_kind IN ('INBOX','WECOM','SMS','EMAIL')),
      simulated boolean NOT NULL, CHECK(simulated=(channel_kind<>'INBOX')),
      status text NOT NULL DEFAULT 'PENDING' CHECK(status IN
        ('PENDING','LEASED','SENDING','SENT','FAILED','RETRY_WAIT','UNKNOWN',
         'CANCELLED','SKIPPED_MUTED','SKIPPED_AUTH','SIMULATED')),
      CHECK(status<>'SENT' OR NOT simulated),
      scheduled_at timestamptz NOT NULL DEFAULT now(),
      available_at timestamptz NOT NULL DEFAULT now(),
      lease_token uuid, lease_until timestamptz,
      CHECK((status IN ('LEASED','SENDING'))=(lease_token IS NOT NULL)),
      CHECK((lease_token IS NULL)=(lease_until IS NULL)),
      attempt_count integer NOT NULL DEFAULT 0, version bigint NOT NULL DEFAULT 1,
      provider_key text UNIQUE NOT NULL, last_error text,
      UNIQUE(event_id,stage,recipient_user_id,channel_kind,interval_key),
      UNIQUE(id,recipient_user_id,scope_id,event_id),
      FOREIGN KEY(scope_id,event_id) REFERENCES alert_events(scope_id,id),
      FOREIGN KEY(scope_id,recipient_user_id) REFERENCES contacts(scope_id,user_id))""")
    op.execute("""CREATE INDEX ix_notify_due
      ON notification_jobs(simulated,status,available_at,id)""")
    op.execute("""CREATE INDEX ix_notify_lease ON notification_jobs(lease_until)
        WHERE lease_until IS NOT NULL""")
    op.execute("""CREATE TABLE notification_attempts(
      job_id uuid REFERENCES notification_jobs(id),attempt_no integer NOT NULL,
      started_at timestamptz NOT NULL DEFAULT clock_timestamp(),lease_token uuid UNIQUE NOT NULL,
      provider_key text NOT NULL, PRIMARY KEY(job_id,attempt_no))""")
    op.execute("""CREATE TABLE notification_results(
      lease_token uuid PRIMARY KEY REFERENCES notification_attempts(lease_token),
      result text NOT NULL, finished_at timestamptz NOT NULL DEFAULT clock_timestamp())""")
    op.execute("""CREATE TABLE inbox_messages(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), job_id uuid UNIQUE NOT NULL,
      event_id uuid NOT NULL,scope_id uuid NOT NULL,recipient_user_id uuid NOT NULL,
      subject text NOT NULL,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      read_at timestamptz,
      FOREIGN KEY(job_id,recipient_user_id,scope_id,event_id)
      REFERENCES notification_jobs(id,recipient_user_id,scope_id,event_id))""")
    op.execute("""CREATE INDEX ix_inbox_user_time ON inbox_messages
        (recipient_user_id,created_at DESC,id)""")
    op.execute("""CREATE INDEX ix_inbox_unread ON inbox_messages
        (recipient_user_id,scope_id,created_at DESC,id) WHERE read_at IS NULL""")
    op.execute("""CREATE FUNCTION immutable_notify_log() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'immutable notification history'; END $$""")
    for table in ("policy_versions", "notification_attempts", "notification_results"):
        op.execute(f"""CREATE TRIGGER immutable_log BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION immutable_notify_log()""")


def downgrade() -> None:
    op.execute("""LOCK TABLE contacts,channels,policy_versions IN ACCESS EXCLUSIVE MODE""")
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM contacts) OR EXISTS(SELECT 1 FROM channels)
           OR EXISTS(SELECT 1 FROM policy_versions) THEN
          RAISE EXCEPTION 'preserve notification history';
        END IF;
    END $$""")
    for table in (
        "inbox_messages",
        "notification_results",
        "notification_attempts",
        "notification_jobs",
        "policy_versions",
        "channels",
        "notification_groups",
        "contacts",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION immutable_notify_log()")
