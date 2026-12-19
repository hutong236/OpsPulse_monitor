# S7-04 · #29 拓扑影响范围、依赖分析与定位建议

基线 main 0156a34（#24 阶段已合入）。FR-TOPO-03、FR-NODE-02、FR-NODE-03（均 P1）。总体设计 §9（`docs/系统设计-统一监控告警平台-V1.0.md:294`：遍历 visited 防环、受影响边≠自身故障、仅授权节点/边）、PRD §5.4.7、设计 02 模型 `edges[].affected`、设计 06 `/topology` P1 增量、用户旅程 J09。依赖 S6-04 (#25) 为验收门槛——按 PLAN §3 以候选实现先行合入提供验收证据，Issue 保持开放，最终验收待 #25/#7。

## 十维审查与步骤

1. 需求。FR-TOPO-03：异常节点（CRITICAL/WARNING）下游边标记「受影响」（仅展示）；FR-NODE-02：节点上下游列表；FR-NODE-03：内置建议文案（MySQL/认证/MQ 三场景 + 通用兜底，尾注「示例，不代表根因」）。
2. 架构。影响标记为读取时投影：快照 SQL 增加节点 best_rank 与边三元组输出，Python 内 BFS（seen 集合初始含全部异常节点，沿边向下游，防循环），边 affected = 起点已被波及；不落库、不新增路由、不新增权限码（随 GET /topologies/{id} 走 topology.read，设计 02 §3 路由表无分析专用路由）。图影响传播不写资源健康（既有断言保持）。
3. 模块。backend/app/domains/topology/graphs.py（快照增加 rank/边数据 + `_affected_edges` 纯函数 + 建议模板映射函数）；frontend DependencyGraph.vue（受影响边虚线 `stroke-dasharray: 6 4`、颜色 #d09028、图例补「虚线：可能受影响」）；NodeDrawer.vue（新增上游/下游清单与处理建议区块，props 增 edges）；测试三处。
4. 数据。无新表、无迁移、无新依赖（建议文案为模块常量，来源 PRD:452）。
5. API。无新路由。GET /topologies/{id} 响应的 edges[] 增加 `affected: bool`，nodes[] 增加逐节点输入给前端_drawer_ 的直接上下游由前端从 edges 计算（原型同方案，直连一级清单）；TS/OpenAPI 同步。
6. 安全。随快照 topology.read 成对校验，遍历只在已授权图内进行；建议文案为静态模板不含敏感数据；无外部调用。
7. 并发。快照仍单语句；BFS 在响应组装阶段对已取回数据做纯计算，无额外查询。
8. 性能。BFS O(V+E)，单图 ≤200 节点/≤500 边预算内可忽略；无新增查询。
9. 测试。先写测试再实现。backend/tests/test_topology_graph.py 新增：链式传播（DB 异常→下游边 affected=true、再下游节点可达）、无异常图全 false、环图（A↔B 带异常源）防循环有限步收敛、隔离图互不影响；建议文案映射断言（database/gateway/mq/兜底）。frontend/tests/topology-ui.test.ts：受影响边虚线样式断言、抽屉上下游清单、建议文案与免责尾注、mock 快照补 affected 字段。
10. 回退。前端样式分支与抽屉区块独立可回退；后端快照字段为增量输出；无迁移、无数据写入。

## 证据化审查

- 传播契约：`docs/系统设计-统一监控告警平台-V1.0.md:294`（visited 防环、受影响≠自身故障、仅授权）；`docs/PRD-统一监控告警平台-V1.0.md:338`。
- 输出契约：`docs/design/02-API接口详细设计.md:55`（edges[].affected 既有字段；无 analysis 路由）。
- 建议文案：`docs/PRD-统一监控告警平台-V1.0.md:452`（MySQL 主库→连接数/慢SQL/连接池；认证超时→网关错误率+DB；MQ 堆积→消费者与延迟）；原型兜底文案 `prototype/index.html:185`。
- 验收行：`docs/design/09-测试方案与验收标准.md:87-90`（均 P1/S7，入口 /topologies/{id}，E2E-12）。
- 代码基线：`backend/app/domains/topology/graphs.py:44-111`（快照，边输出无 affected）、`:173`（topology.read 门控）；`frontend/src/domains/topology/DependencyGraph.vue:194-208`（边渲染无受影响分支）；`NodeDrawer.vue`（无上下游/建议区块）。
- 复用测试手法：`tests/test_topology_graph.py:89-138`（set_evidence/bind/node_alert/make_node）；环图 `:477-487`。

## 验收

- [ ] FR-TOPO-03：异常源下游边标记 affected，环图收敛，无异常图全 false。
- [ ] FR-NODE-02：抽屉显示直接上游/下游清单（来自快照边）。
- [ ] FR-NODE-03：按类型映射三场景文案 + 兜底，含「示例，不代表根因」尾注。
- [ ] OpenAPI/TS 同步（affected 字段）、前端测试与浏览器复核通过。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。

## 复核记录

- 实际落点：graphs.py 快照节点输出增加 best_rank（响应前剔除）、`_affected_edge_ids` BFS（seen 防循环，边 affected = 起点被波及）、`suggestion_for` 三场景模板 + 兜底；TopologyEdge 契约增加 affected；前端受影响边 #d09028 虚线 + 图例、抽屉上游/下游清单与定位建议区块。无新表/迁移/路由/权限码。
- 测试证据：后端拓扑 12 项（影响链传播、无异常链全 false、环收敛、文案映射四型、B1/B2 回归）+ openapi 5 项；前端 101 项（受影响边 data-affected/虚线断言、建议尾注断言）；make lint rc=0；PR CI run 50441749357 三 job 通过（285f89e）。
- 独立复审（approved）：BFS 语义与原型等价、契约无 best_rank 残留、建议文案与 PRD:452 一致、可访问性三重区分（颜色+虚线+data 属性）、无红线违反。要求合入前补齐：复核记录（本条）与 PROJECT_STATUS 同步（已随本提交落地）；补两条缺口测试（隔离图互不影响、抽屉下游清单内容）——已落地。
- 非阻塞留存（随 Issue 跟进）：建议文案前后端双份常量易漂移（可由后端下发）；写路径响应读取整图快照成本随图预算放大需重估；_edge_item 不校验 graph_id 一致性（既有形态）；受影响边箭头仍灰色观感不一致。
- 浏览器复核：最终 head 执行通过（三态渲染/抽屉跳转链接/编辑器入口，截图存证）。
- 最终验收保持挂 #25/#7 门槛，Issue 保持开放。
