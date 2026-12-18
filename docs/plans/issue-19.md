# #19 · S4-02 人工告警与资源/节点关联

基于 main 3c231e2、#18 / PR #46、PRD §5.4.6、FR-GLOBAL-03、设计 01/02/03/06/07。#7 并行，DD-04 已批准，其他候选不作批准依据。仅实现明确规则，D04 健康策略等未决部分保留验收门槛。排除图编辑、自动告警入口变化、真实发送和外部服务。

## 计划及十项审查

1. 需求。PRD 允许仅节点。覆盖仅资源、仅节点、双选，人工不自动恢复、不计压缩、不写 raw。
2. 架构。alert/intents.py 已有 enqueue_intent，复用同事务通知意图，S5 #20 和 S6 #24 再联验。
3. 模块。backend/app/domains/alert/{read,disposal,manual}.py 分离人工创建与自动 engine。新增 topology 最小节点查询，frontend/src/domains/alerts/{AlertsView,AlertDetailView}.vue 提供授权选择、成功定位和恢复。
4. 数据库。0006 的 ck_alert_events_resource 不允许 BOUND 无资源。在 backend/migrations/versions/0010 增加节点、同域复合 FK 和幂等约束，保留 AUTO 约束，验证旧数据。
5. API。backend/app/api/v1/{alerts,alert_schemas}.py 增加 POST /alerts/manual (201)、授权选项和版本化恢复，同步 backend/openapi/openapi.json 和 frontend/src/api/generated/openapi.ts。
6. 安全。catalog 已有 alert.manual、alert.recover。按动作和域校验全部对象及重放，CSRF、成功同事务审计、失败独立审计。禁止伪造源恢复。
7. 并发。Idempotency-Key 绑定操作者与请求摘要，并发同键只建一次，异载荷 409。复用处置行锁和版本。
8. 性能。资源和节点按授权域过滤，限制选择集并支持查找，检查关联索引，避免全库拉取。
9. 测试。先补 backend/tests/test_manual_alerts.py、test_migrations.py 和 frontend/tests，再迁移、服务、API、Vue。真实 PG16 测 FK、越权、并发、失败回滚、时间线与意图。核对 DD-T07、E2E-06，运行工程 CI、真实浏览器和自动链路回归。
10. 部署回退。先迁移再发布。已有人工记录时禁止破坏性降级，停用入口保留历史，空数据验证升级降级再升级。

验收要求主 FR、独立审查、最新 head CI、跨阶段联验和人工确认全部具备。未完成保持 Draft 和 Issue open。

## 实施与复审记录

- 实际落点另含 `topology/selection.py`、`identity/service.py`、`resource/{evidence,health,repository,service}.py`、`frontend/src/app/AppLayout.vue`、`ManualAlert.vue`、迁移检查脚本及受新增外键影响的测试夹具。未新增拓扑编辑或发送逻辑。
- 初审发现人工事件没有自动成员，直接关闭可能绕过说明校验。补充人工活动状态判断和拒绝测试。详情按域遮蔽节点与人工事件资源关联。只有资源权限时保留活动标识，隐藏事件标识。
- 健康投影同步时推进版本，避免旧指标响应覆盖处置结果。无关键目标时仍核对活动证据。D04 仍待确认。
- 复审发现源端“已恢复”条件曾匹配无成员的人工事件。限定源状态筛选至 AUTO，人工列表显示“不适用”。真实浏览器以合成节点复测登记后触发中、源状态筛选、恢复、关闭及刷新。
- 技术限制为单次最多 100 个节点，候选搜索每页 100 项。节点数量上限属于待评审的请求保护措施，未作为已批准产品规则。首轮本地回归暴露资源只读用户丢失活动标识，保留原断言并追加脱敏结果断言。
