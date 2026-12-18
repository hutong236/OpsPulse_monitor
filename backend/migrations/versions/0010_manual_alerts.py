"""Manual registration and scoped node links."""

from alembic import op

revision = "0010_manual_alerts"
down_revision = "0009_alert_disposal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE topology_nodes (
      id uuid PRIMARY KEY, scope_id uuid NOT NULL REFERENCES scopes(id),
      name text NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 256),
      deleted_at timestamptz, UNIQUE(scope_id,id))""")
    op.execute("CREATE INDEX ix_nodes_scope_name ON topology_nodes(scope_id,name,id)")
    op.execute("""CREATE TABLE alert_event_nodes (
      scope_id uuid NOT NULL, event_id uuid NOT NULL, node_id uuid NOT NULL,
      PRIMARY KEY(scope_id,event_id,node_id),
      FOREIGN KEY(scope_id,event_id) REFERENCES alert_events(scope_id,id),
      FOREIGN KEY(scope_id,node_id) REFERENCES topology_nodes(scope_id,id))""")
    op.execute("CREATE INDEX ix_nodes_events ON alert_event_nodes(scope_id,node_id,event_id)")
    # One anchor enforces at least one link even for node-only events.
    op.execute("""ALTER TABLE alert_events
      DROP CONSTRAINT ck_alert_events_resource,
      ADD COLUMN anchor_node_id uuid,
      ADD CONSTRAINT fk_event_anchor FOREIGN KEY(scope_id,id,anchor_node_id)
        REFERENCES alert_event_nodes(scope_id,event_id,node_id) DEFERRABLE INITIALLY DEFERRED,
      ADD CONSTRAINT fk_event_resource FOREIGN KEY(scope_id,resource_id)
        REFERENCES resources(scope_id,id),
      ADD CONSTRAINT ck_alert_events_resource CHECK (
         (source_type='AUTO' AND anchor_node_id IS NULL AND
            (mapping_state='BOUND')=(resource_id IS NOT NULL)) OR
         (source_type='MANUAL' AND mapping_state='BOUND'
           AND (anchor_node_id IS NOT NULL OR resource_id IS NOT NULL)
           AND NOT source_still_firing AND aggregation_key IS NULL))""")


def downgrade() -> None:
    op.execute("LOCK TABLE alert_events,topology_nodes IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM alert_events WHERE source_type='MANUAL')
          OR EXISTS(SELECT 1 FROM topology_nodes) THEN
        RAISE EXCEPTION 'Manual alerts or topology history present, disable entry instead';
      END IF;
    END $$""")
    op.execute("""ALTER TABLE alert_events DROP CONSTRAINT fk_event_anchor,
      DROP CONSTRAINT fk_event_resource, DROP CONSTRAINT ck_alert_events_resource,
      DROP COLUMN anchor_node_id,
      ADD CONSTRAINT ck_alert_events_resource CHECK
      ((mapping_state='BOUND')=(resource_id IS NOT NULL))""")
    op.drop_table("alert_event_nodes")
    op.drop_table("topology_nodes")
