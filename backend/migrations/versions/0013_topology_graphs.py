"""拓扑图、边与节点资源绑定（S6-03 / #24，DD-T07 复合域）。

物理表名沿用 S4 既有的 topology_nodes（设计 01 记名 topo_nodes，偏差已在
docs/plans/issue-24.md 声明）；既有无图节点保持 topology_id NULL，继续作为
人工登记选点。降级带历史保护：图/边/绑定表存在数据时拒绝执行。

expand 策略：topology_nodes 加列均可空或带默认值，旧代码不受影响；
topo_edges 复合 FK 依赖 U(topology_id,id) 约束，NULL topology_id 行不参与。
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_topology_graphs"
down_revision = "0012_escalation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE TABLE topologies (
                id uuid PRIMARY KEY,
                scope_id uuid NOT NULL REFERENCES scopes(id),
                name text NOT NULL,
                version bigint NOT NULL DEFAULT 1,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now(),
                CONSTRAINT ck_topologies_name CHECK (char_length(trim(name)) BETWEEN 1 AND 128),
                CONSTRAINT uq_topologies_scope_id UNIQUE (scope_id, id),
                CONSTRAINT uq_topologies_scope_name UNIQUE (scope_id, name)
            )
            """
        )
    )
    op.execute(sa.text("CREATE INDEX ix_topologies_scope ON topologies (scope_id, name, id)"))
    op.execute(
        sa.text(
            """
            ALTER TABLE topology_nodes
                ADD COLUMN topology_id uuid,
                ADD COLUMN type text NOT NULL DEFAULT 'service',
                ADD COLUMN layout jsonb,
                ADD COLUMN version bigint NOT NULL DEFAULT 1,
                ADD CONSTRAINT fk_nodes_graph FOREIGN KEY (scope_id, topology_id)
                    REFERENCES topologies(scope_id, id),
                ADD CONSTRAINT ck_nodes_type CHECK (char_length(type) BETWEEN 1 AND 64),
                ADD CONSTRAINT uq_nodes_graph UNIQUE (topology_id, id)
            """
        )
    )
    op.execute(sa.text("CREATE INDEX ix_nodes_graph ON topology_nodes (topology_id, id, name)"))
    op.execute(
        sa.text(
            """
            CREATE TABLE topo_edges (
                id uuid PRIMARY KEY,
                topology_id uuid NOT NULL REFERENCES topologies(id),
                from_node_id uuid NOT NULL,
                to_node_id uuid NOT NULL,
                version bigint NOT NULL DEFAULT 1,
                created_at timestamptz NOT NULL DEFAULT now(),
                CONSTRAINT fk_edges_graph FOREIGN KEY (topology_id)
                    REFERENCES topologies(id),
                CONSTRAINT fk_edges_from FOREIGN KEY (topology_id, from_node_id)
                    REFERENCES topology_nodes(topology_id, id),
                CONSTRAINT fk_edges_to FOREIGN KEY (topology_id, to_node_id)
                    REFERENCES topology_nodes(topology_id, id),
                CONSTRAINT ck_edges_distinct CHECK (from_node_id <> to_node_id),
                CONSTRAINT uq_edges_triple UNIQUE (topology_id, from_node_id, to_node_id)
            )
            """
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_edges_graph ON topo_edges "
            "(topology_id, from_node_id, to_node_id)"
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TABLE topo_resources (
                node_id uuid NOT NULL,
                resource_id uuid NOT NULL,
                scope_id uuid NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (node_id, resource_id),
                CONSTRAINT fk_tr_nodes FOREIGN KEY (scope_id, node_id)
                    REFERENCES topology_nodes(scope_id, id),
                CONSTRAINT fk_tr_resources FOREIGN KEY (scope_id, resource_id)
                    REFERENCES resources(scope_id, id)
            )
            """
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_tr_node ON topo_resources "
            "(scope_id, node_id, resource_id)"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            DO $$
            DECLARE
                total bigint;
            BEGIN
                SELECT (SELECT count(*) FROM topo_resources)
                     + (SELECT count(*) FROM topo_edges)
                     + (SELECT count(*) FROM topologies)
                     + (SELECT count(*) FROM topology_nodes WHERE topology_id IS NOT NULL)
                  INTO total;
                IF total > 0 THEN
                    LOCK TABLE topo_resources, topo_edges, topologies,
                       topology_nodes IN ACCESS EXCLUSIVE MODE;
                    RAISE EXCEPTION 'topology history present; refusing destructive downgrade';
                END IF;
            END $$;
            """
        )
    )
    op.execute(sa.text("DROP TABLE topo_resources"))
    op.execute(sa.text("DROP TABLE topo_edges"))
    op.execute(sa.text("DROP INDEX ix_nodes_graph"))
    op.execute(
        sa.text(
            """
            ALTER TABLE topology_nodes
                DROP CONSTRAINT uq_nodes_graph,
                DROP CONSTRAINT fk_nodes_graph,
                DROP COLUMN topology_id,
                DROP COLUMN type,
                DROP COLUMN layout,
                DROP COLUMN version
            """
        )
    )
    op.execute(sa.text("DROP INDEX ix_topologies_scope"))
    op.execute(sa.text("DROP TABLE topologies"))
