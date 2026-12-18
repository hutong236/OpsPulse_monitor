# S6-03 · #24 应用拓扑 CRUD、状态高亮与节点抽屉

基线 main 830b455（#22/#23 阶段已合入）。FR-TOPO-01/02、FR-NODE-01（P0）；FR-TOPO-03、FR-NODE-02/03 属 S7（#29）。PRD §5.4.7、设计 01 §2 表契约、02 §3 路由、03 §5 节点口径、06 §2、09 E2E-12/DD-T07、用户旅程 J09。依赖 S4-02 (#19)、S1-02 (#13) 阶段代码均已合入。D08/DD-09 仍 Proposed：拓扑为 P0 S6 范围，图形组件按 DD-09 候选约束评估——本切片用无依赖内联 SVG（原型同方案），不引入 ECharts/图形库，许可证评审留待组件库统一评审。

## 十维审查与步骤

1. 需求。依赖关系图（节点+有向边、缩放平移）；异常高亮（节点状态 §5.4.7：绑定资源与节点直接活动告警取最大，严重>预警>未知>正常，无绑定无活动告警为未知）；节点抽屉（名称、类型、绑定资源列表、关联告警，跳转资源/告警保留筛选）。图影响传播不写资源健康；节点直接告警不扩散至绑定资源状态（E2E-12 状态传播区分）。
2. 架构。新增 topologies/topo_edges/topo_resources 三表 + 扩展 S4 已有的 topology_nodes（补 topology_id/type/layout 列），节点软删沿用既有 deleted_at；物理表名沿用 topology_nodes（S4 既名，与设计 01 的 topo_nodes 记为已声明偏差）。节点状态为读取时计算，不落表。
3. 模块。backend/migrations/versions/0013_topology_graphs.py；backend/app/domains/topology/graphs.py（CRUD+读模型+状态计算）；backend/app/api/v1/topologies.py + topology_schemas.py（7 组路由，operation_id 前缀 topology_）；router.py 挂载；frontend/src/domains/topology/（TopologyView + DependencyGraph SVG + NodeDrawer + GraphEditor）+ deliveredViews 挂载；selection.py 与 manual 流程不动（无图节点继续作为人工登记选点）。
4. 数据。0013：topologies(id,scope_id,name,version)；ALTER topology_nodes ADD topology_id（可空，复合 FK (scope_id,topology_id)→topologies）、type（NOT NULL DEFAULT 'service'）、layout（jsonb 可空）、U(topology_id,id)；topo_edges(id,topology_id,from_node_id,to_node_id + 复合 FK 同图、CHECK from≠to、U(topology_id,from,to))；topo_resources(node_id,resource_id,scope_id + 双复合 FK 同域、U(node_id,resource_id))（DD-T07 复合域）。既有无图节点保持 topology_id NULL 继续服务人工登记。降级带历史保护（沿 0012 LOCK+RAISE 惯例）；test_migrations 期望表清单同步。真实 PG16 升降级循环验证。
5. API。全部 topology.read（读）/topology.manage（写）成对校验默认拒绝；PATCH/DELETE 要求 If-Match 版本（缺失 428、陈旧 409）；节点软删遇边引用或非 CLOSED 事件引用 → 409 NODE_IN_USE；边 from=to 422、重复 409、跨图节点 422（同图同域）；PUT 绑定 resource_ids 整组替换、跨域资源 422（复合域校验）；图删除时存在节点 → 409（先删节点）；越权审计。GET /topologies/{id} 单语句快照返回 nodes[]（含 health、resource_ids、version）+ edges[]，as_of 为响应体字段（实现与设计 02 模型的已声明偏差，TS/OpenAPI 已同步）。
6. 安全。读写分离 + (permission,scope) 成对；绑定/边操作逐对象复核图与节点归属；无外部调用；测试用合成数据。
7. 并发。写路径沿用事件域惯例（版本条件 + FOR UPDATE 图行锁）；读快照单语句；状态计算复用资源有效状态 SQL 片段（与资源列表同一服务）与 alert_event_nodes 活动成员子查询，防多绑定重复计数。
8. 性能。单图快照一次聚合；节点/边数量上限候选（单图 ≤200 节点、≤500 边，超出 422）；构造数据 EXPLAIN 与计时基准记录（P95≤3s 门槛）。
9. 测试。先写测试再实现。backend/tests/test_topology_graph.py：图 CRUD 与重名、节点 CRUD/软删/409 活动/边引用、边校验（自环/跨图/重复）、PUT 绑定替换与跨域 422、版本 428/409、越权 403+审计、节点状态四种取值（绑定资源 CRITICAL、直接 P1 告警、无绑定无告警 UNKNOWN、仅 NORMAL 资源）、传播区分（直接告警不改资源健康）、环可创建、降级历史保护；test_migrations 表清单更新。frontend/tests/topology-ui.test.ts：SVG 节点/边渲染与状态色、点击开抽屉（绑定+关联告警+跳转参数）、manage 才显示编辑器、增删节点边走 mock API、pan/zoom 变换、越权隐藏。OpenAPI 与 TS 类型同步。浏览器复核最终 head。
10. 回退。0013 降级带历史保护；deliveredViews 移除 topology 映射即回归占位页；无图节点与人工登记不受影响。

## 证据化审查

- 表契约与约束：`docs/design/01-数据库详细设计.md:56,72`；物理表清单偏差（topology_nodes vs topo_nodes）与 S4 先建记录：`backend/migrations/versions/0010_manual_alerts.py:12-22`。
- 路由契约：`docs/design/02-API接口详细设计.md:149-155`；模型（version/health/affected）：`:55`（affected 属 S7 影响分析，本切片不返回）。
- 节点状态口径：`docs/PRD-统一监控告警平台-V1.0.md:336-341`、`docs/design/03-告警引擎详细设计.md:65`。
- 前端组件与无依赖约束：`docs/design/06-前端工程详细设计.md:7,38`；原型 SVG 渲染参考 `prototype/index.html:183-185`。
- 验收：`docs/design/09-测试方案与验收标准.md:35,38,85-88`、`docs/功能需求-统一监控告警平台-V1.0.md:283-286`、J09（`docs/用户旅程与需求符合性评审-V1.0.md:179-188`）。
- 事件-节点写点与节点读取现状：`backend/app/domains/alert/manual.py:162-167`、`backend/app/domains/topology/selection.py`、`backend/app/domains/alert/read.py:142-144`；topology.manage 无使用处（首个使用处由本切片建立）。
- 资源状态复用片段：`backend/app/domains/resource/repository.py:78-102`。
- 权限注册与角色矩阵：`backend/app/domains/identity/catalog.py:43,59,83,100,115`。

## 验收

- [ ] E2E-12/DD-T07：图 CRUD、环可创建可渲染、绑定范围（跨域 422）、状态传播区分、节点抽屉跳转、降级历史保护。
- [ ] FR-TOPO-01/02、FR-NODE-01 与设计逐项核对，测试证据完整。
- [ ] CI、OpenAPI/TS 契约、README/迁移与回退说明完整（按适用范围）。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。

## 复核记录

- 实际落点：0013_topology_graphs（三新表 + topology_nodes 扩列 + U(topology_id,id)/U(scope_id,id) 复合 FK + 降级历史保护）；topology/graphs.py（CRUD + 单语句快照 + 节点状态计算，直接告警映射 P1/P2→严重、P3/P4→预警，绑定资源复用资源列表有效状态片段）；topologies.py 七组路由（If-Match 428/409、NODE_IN_USE/GRAPH_NOT_EMPTY/EDGE_EXISTS/NAME_EXISTS 409）；alerts 列表补 node_id 过滤（设计 06 query 约定）；前端 topology 域四文件 + deliveredViews。
- 测试证据：PG16 六项（图 CRUD 与重名 409、节点/边生命周期与活动引用 409、绑定跨域 422 与整组替换、状态四取值矩阵、传播区分（节点直接告警不改写绑定资源证据）、环可建、降级历史保护、越权 403+审计）+ migrations/openapi/dashboard/report/manual 回归共 35 项通过；前端 99 项通过、typecheck/lint/build/dist 通过。
- 整改记录（实现期自查）：快照节点 ID 与入参 UUID 字符串比较；无绑定无告警 best_rank=5 映射 UNKNOWN（初版误归 NORMAL）；写路径节点返回改用同事务连接；_BINDING_FROM 消除双 FROM；审计 result 用 SUCCESS；0003 后 graph 版本列补齐。
- 浏览器复核：最终 head（5ac7415 构建 + 真实 API + 独立 PG16 库）通过——三态拓扑渲染（DB 严重/APP 预警/GW 未知）、抽屉绑定资源与关联告警跳转链接（scope_id+node_id+lifecycle）、编辑器入口齐全；Vitest 覆盖渲染/抽屉/编辑器/越权显隐。
- 本地环境限制同前：promtool/真实 AM/Prom 用例以 CI 为准。
- 独立复审（changes_requested → 整改后 approved）：B1 删图改为仅清除无引用软删节点（带绑定/事件历史 → 409 NODE_IN_USE，历史行保留，两场景测试）；B2 前端补图创建表单、图删除与边删除入口（If-Match），EmptyState 文案如实化；缺口补 alerts node_id 过滤两断言、WARNING 双路径、缩放/删边/删图/建图前端断言；顺手项 IntegrityError→409、预算排除软删节点、0013 先 LOCK 后判断。CI 期间四轮 lint/migrate-cycle 门禁修复（HEAD 常量、E501/F841/format、迁移测试 CI 可移植性），无业务夹带。
- 实现期声明的 as_of 偏差：早前提交信息声称已补 plan 声明但实际遗漏，本条即为补记（复审复验指出后更正）。
- 非阻塞留存（Issue 跟进）：删图成功后前端未自动重拉列表；图改名 UI 缺（API 已有）；patch_node 无法清空 layout；PUT 绑定无 If-Match；拖拽节点后 click 仍触发选中；test_rules head 断言放宽；export_openapi 无 --check 的测试副作用。
