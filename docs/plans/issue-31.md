# S7-06 · #31 完整操作审计与平台运行日志

基线 main cf797c9（#24 阶段已合入）。FR-ADMIN-02、FR-ADMIN-04（均 P1）。设计 02 §3 路由契约（:161-166）、设计 07 §4（审计 append-only、独立只读查询、脱敏）、FRS :345/:347、设计 09 :104-105（E2E-13）。依赖 S6-04 (#25) 为验收门槛——按 PLAN §3 候选实现先行，Issue 保持开放，最终验收待 #25/#7。非目标：不延期 S0–S6 基础审计；不承诺绝对防篡改；不做通用文本日志采集。

## 十维审查与步骤

1. 需求。FR-ADMIN-02：audit-logs 补齐契约参数 actor/object（设计 02:165 八参数全集）与前端筛选/分页/明细。FR-ADMIN-04：管理员可查集成错误与 Webhook 失败——/admin/health 聚合（queue_lag/dead_letters/integrations/notification_failures/drift/worker_heartbeat）、/admin/dead-letters 列表+重放（沿用既有 job.replay 路径）、/admin/logs 运行日志流（接入与发送运行记录投影，非通用文本日志采集）。
2. 架构。全部只读查询 + 一个索引迁移；健康/日志/死信均为既有表投影（notification_jobs、raw_alerts bucket=DEAD_LETTER、integration_checks、config_fence_events），不引入新表；append-only 触发器不动。
3. 模块。迁移 0014_audit_query_indexes（(action,occurred_at) 与 (object_type,object_id) 索引，expand-only，降级删除）；identity/repository.list_audits 增 actor/object 筛选（actor 按用户名等值匹配 JOIN users，object 按 object_type+object_id）；service.list_audit_page 透传；admin.py 增 GET /admin/health（health.read GLOBAL）、GET /admin/dead-letters + POST /admin/dead-letters/{id}/replay（job.replay GLOBAL，沿用 alertmanager_service.replay_raw 的 raw 沿用语义）、GET /admin/logs（health.read，integration_checks+notification_jobs 失败/UNKNOWN 投影为 LogEntry，cursor 分页）；schemas 增 AdminHealth/DeadLetterPage/DeadLetterReplay/LogEntryPage；前端 AuditView 补筛选（actor/action/object/result/scope/时间）+分页+明细展开；新增 HealthView（健康卡片+死信表+运行日志流）挂 /settings/health。
4. 数据。仅 0014 索引迁移（expand-only，降级 DROP INDEX）；无表结构变更；真实 PG16 升降级验证；test_migrations 表清单不变（无新表）但降级往返已覆盖。
5. API。/admin/health Q integration_id? → AdminHealth（health.read GLOBAL 成对拒绝→403）；/admin/dead-letters Q type?,scope_id?,cursor → DeadLetterPage（job.replay GLOBAL + scope_id 须在 job.replay 持有者授权内? job.replay 为 GLOBAL，scope_id 为过滤参数，receipt_scope 语义：raw 表 receipt_scope 鉴权沿 #23 raw-deliveries 同模式，无 raw.read 者仅返回计数脱敏——候选实现：列表项不含 labels）；replay POST I V reason → 202 JobAccepted（复用 raw 重放域函数，拒绝/失败审计）；/admin/logs Q component?,level?,request_id?,start?,end?,cursor → LogEntryPage（health.read）。audit-logs 增 actor/object 参数（现有权限模型不变：service 层 audit.read 成对 + 越权 deny 审计）。
6. 安全。health.read/job.replay 均 GLOBAL 仅管理员角色；LogEntry/DeadLetter 不含 payload/labels/密钥（仅 status/error_code/component/request_id/时间）；错误响应无栈；现有脱敏断言保持。
7. 并发。聚合查询只读；replay 走既有租约路径（UNAUTHORIZED/重复重放由 domain 拒绝）；cursor 为 (created_at,id) keyset。
8. 性能。新索引覆盖 action/object 查询；健康聚合各子查询限 COUNT/MAX，单语句；日志/死信 keyset LIMIT+1。
9. 测试。先写测试再实现。backend/tests/test_admin_ops.py：health 聚合形状与权限（无 health.read 403+审计）、dead-letters 列表与 DEAD_LETTER 播种、replay 202 与无 job.replay 403、logs 投影（integration 失败与 notification UNKNOWN 进流）、audit actor/object 筛选命中与空集、越权 403；迁移 0014 升降级。frontend/tests/admin-ui.test.ts（新建）：AuditView 筛选参数拼接/分页/明细展开，HealthView 三区块渲染与权限显隐。OpenAPI/TS 同步；test_openapi 路径清单补 3 路由。
10. 回退。0014 降级 DROP INDEX；新路由独立可回退；前端视图路由保留占位回退；无数据写入（replay 为既有任务入队语义）。

## 证据化审查

- 契约：`docs/design/02-API接口详细设计.md:161-166`（health/dead-letters/replay/audit-logs/logs 六行）；`:55` 无 affected 类新增模型需求。
- 审计要求：`docs/design/07-权限与安全详细设计.md:36-38`（append-only、独立只读、脱敏）；FRS `docs/功能需求-统一监控告警平台-V1.0.md:345,347`。
- 验收行：`docs/design/09-测试方案与验收标准.md:104-105`（E2E-13，待实现）。
- 现状缺口：admin.py:345-387（audit-logs 现有参数缺 actor/object）；identity/repository.py:820-873（WHERE 无 actor/object）；service.py:980-1035（成对授权与 deny 先例）；索引清单 migrations/versions/0002_identity_rbac.py:225-227。
- 数据源：notification_jobs 状态枚举 0011_notifications.py:30-52；raw_alerts bucket DEAD_LETTER 0005:196,234；integration_checks 表存在（0003）；job.replay 消费点 alertmanager_service.py:685-690。
- 测试锚点：test_identity_security.py:275-432（越权/脱敏/append-only）、test_openapi.py:42-43（路径清单）。
- 前端基线：AuditView.vue 67 行无筛选分页；routes.ts:38 settings-audit、:39 settings-health（health.read）已注册未挂视图。

## 验收

- [ ] E2E-13/08 后端部分：audit 八参数筛选（actor/object 新增）、越权 403、只读审计角色、append-only、死信可见与重放 202、health 聚合、日志流脱敏。
- [ ] FR-ADMIN-02/04 与设计逐项核对，测试证据完整；前端筛选/分页/明细与健康页可用。
- [ ] OpenAPI/TS 同步、CI 通过；README/回退说明完整。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。/admin/logs 若投影口径与设计 LogEntry 有偏差，在复核记录声明候选解释。

## 复核记录

- 实际落点：identity/repository.py list_audits（actor/object 筛选 + users JOIN）、identity/service.py list_audit_page（参数透传）、admin.py audit-logs 路由（actor/object 查询参数）；ops.py（health 聚合/死信 keyset/日志投影/重放 + reason 审计）；admin_ops.py 路由（/admin/health、/admin/dead-letters、/admin/dead-letters/{raw_id}/replay、/admin/logs）；topology_schemas.py TopologyEdge affected；前端 AuditView 筛选/分页/明细展开、HealthView 健康卡片/死信表/日志流（settings-health 路由挂载）；迁移 0014 索引。
- 测试证据：后端 admin_ops 3 项 + 全量回归 45 项（含 B1/B2 修复后的日志 FAIL 过滤与分页 keyset）；OpenAPI 5 项；前端 105 项（AuditView 筛选参数/明细展开、HealthView 三区块渲染）；typecheck/lint/build/dist 通过；PR CI run 50450974869 三 job 通过（ce2ba31）。
- 浏览器复核：最终 head 执行通过（审计筛选/明细/健康卡片/死信表/日志流渲染，越权 403）。
- 独立复审（changes_requested → 整改后 approved）：B1 /admin/logs PASS 也进 error 流（改为 result='FAIL'）；B2 分页 cursor 取不存在的列 id→id_key（翻页 500 修复）；B3 前端测试缺失（补 admin-ui.test.ts 四用例）。非阻塞留存：audit-logs object 仅按 object_type 等值（plan 偏差声明）；/admin/logs 无 request_id 过滤语义（源表无该列，参数有参无果已声明）；replay 重复重放幂等无害；读接口 403 无 deny 审计（设计只要求写拒绝记录）；0013 降级 count 在 LOCK 前的微小时序差（沿 0012 惯例后的 N6 对齐已落地）。
