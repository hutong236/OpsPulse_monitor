# S6-01 · #22 统一工作台、健康摘要与风险下钻

基线 main d0048b3（#21 阶段已合入，main CI 50316881972 通过）。FR-GLOBAL-01、FR-DASH-01/02/03/05/06/07、PRD §4.2/§5.4.1、FRS 4.2、设计 01 §4.1、02 §3/§4、03 §5、06 §2/§3、09 E2E-07。依赖 S1-02 (#13) 与 S5-02 (#21) 阶段代码均已合入。D03/D04/DD-08/DD-09 保持 Proposed，只实现候选口径，不代为批准；FR-DASH-04（平均响应）与 FR-DASH-08（健康引导）属 #27/#32，不在本切片。

## 十维审查与步骤

1. 需求。8 卡片字段同一快照：resource_total、health_rate（无资源 null 不冒充 0/100%）、active_total、muted_active、actionable_active、pending_archive、closed_source_active；另含近 7 日趋势（business_timezone 自然日创建事件数）、重点风险对象（严重>预警，可点击）、最新告警（跳既有 `/alerts/:eventId` 详情路由）。活动口径 FIRING/PROCESSING；待归档=RECOVERED；残留=CLOSED 且 EXISTS 活动成员。
2. 架构。只读聚合，无新表、无调度器。新建 backend/app/domains/report/ 承载 summary 读模型；卡片计数单语句同快照，一资源一行投影，活动/静默/残留用 EXISTS 成员子查询防多成员重复计数；下钻与告警列表共用同一 scope/过滤谓词（设计 01 §4.1「工作台与列表同一服务」）。
3. 模块。backend/app/domains/report/（summary 聚合）、backend/app/api/v1/dashboards.py + dashboard_schemas.py（GET /dashboard/summary，operation_id=dashboard_summary）；alerts 列表新增 `muted` 参数（backend/app/api/v1/alerts.py、alert/read.py、alert/repository.py）；notification/windows.py 暴露只读静默匹配条件供 summary 与列表复用；frontend/src/domains/dashboard/（DashboardView + SummaryCards/TrendChart/RiskList/LatestAlerts）+ router.ts deliveredViews 挂载。
4. 数据。不新建表。若趋势/风险查询计划缺索引，新增 0013 expand-only 索引迁移（真实 PG16 升降级循环验证），否则无迁移。
5. API。GET /api/v1/dashboard/summary Q scope_id（必填）→ 200 Summary，权限 dashboard.read，(permission,scope) 成对校验默认拒绝，越权审计沿用 `_deny` 模式；时间取 business_timezone，响应带 as_of。alerts 列表 `muted=true` = active 且命中静默窗口；`muted=false` = active 且未命中。快捷筛选冲突（如 muted 与 lifecycle=CLOSED 组合）422。
6. 安全。summary 仅 dashboard.read；下钻到告警/资源分别由既有 alert.read/resource.read 页面鉴权，深链接由 API 复核；不触碰 raw.read（#23 范围）；无外部调用、无真实通知。
7. 并发。静默判定为读取时按 as_of 评估 notification_windows（enabled、区间覆盖、scope/severity/resource 匹配），不改写 alert_events.notification_muted（该列无写者，且 #21 明确窗口记录从不改变事件状态；生产调度待审批）。此口径为实现层候选解释，与设计 02 字面谓词的差异记录在案，待 D07/DD-05 批准时复核；同响应内卡片计数单语句保证快照一致。
8. 性能。P95≤3s 为运行门槛：本地构造数据记录 EXPLAIN 与计时作为基准证据；单请求聚合，前端不逐资源串行；scope+时间索引按查询计划确认。
9. 测试。先写测试再实现。backend/tests/test_dashboard_summary.py：R01 样例（四资源正常/严重/未知/预警各一，严重 P1 恢复且采集新鲜 → 健康率 25%→50%，活动 2→1，待归档 0→1，归档不改健康率）、R02（活动 P1 静默 → 活动1 静默1 需响应0，健康仍严重）、卡片=列表 count 一致（含 muted 下钻）、无资源 null、残留计数、跨午夜自然日趋势、越权 422/403、快捷筛选冲突 422；alerts muted 参数专项。frontend/tests/dashboard-ui.test.ts：null→暂无数据、卡片→下钻链接参数、刷新取消前次请求并保留 as_of。OpenAPI 与 TS 类型同步。浏览器复核：构建后 Vue + 真实 API + 独立 PG16 库验证 E2E-07 工作台部分（J01）；报表侧数字属 #23。趋势图用无依赖内联 SVG，ECharts 引入留待 DD-09 许可证/体积评审通过后单独变更。
10. 回退。router deliveredViews 移除 /dashboard 映射即回归占位页；后端路由/参数独立可回滚；无数据写入，无破坏性降级。

## 证据化审查

- 卡片口径与 SQL 形态：设计 01 §4.1（`docs/design/01-数据库详细设计.md:96`）、设计 02 §4（`:185-197`）。
- 活动成员口径：`backend/app/domains/resource/evidence.py:57-86`（源含 CLOSED 成员、人工仅 FIRING/PROCESSING）；残留谓词 `backend/app/domains/alert/repository.py:590-599`。
- 静默窗口匹配：`backend/app/domains/notification/escalation.py:101-155`；窗口记录不改变事件状态：`backend/app/domains/notification/windows.py:1`。
- 静默卡片数据来源缺口：`alert_events.notification_muted` 无写者（0006 建列，全库无 SET），故走窗口评估并记录候选解释。
- 权限与默认拒绝：`backend/app/domains/identity/authz.py:28-31`、`backend/app/domains/alert/read.py:487-501`；dashboard.read 已注册 `backend/app/domains/identity/catalog.py:40`。
- 前端挂载与状态约定：`frontend/src/app/routes.ts:20`、`frontend/src/app/router.ts:30-42`、设计 06 §2/§3；刷新模式 `frontend/src/stores/refresh.ts:4-15`、告警页样板 `frontend/src/domains/alerts/AlertsView.vue`。
- 验收样例：`docs/用户旅程整改与复核-V1.0.md:37-41`（R01/R02/R05）、`docs/用户旅程与需求符合性评审-V1.0.md:82-88`（J01）、`docs/design/09-测试方案与验收标准.md:15,30`（P95≤3s、E2E-07）。

## 验收

- [ ] E2E-07 工作台部分：25%→50% 恢复样例、卡片与下钻一致、无资源 null、残留仍严重、P95≤3s 按基准测量。
- [ ] FR-GLOBAL-01、FR-DASH-01/02/03/05/06/07 与设计逐项核对，测试证据完整。
- [ ] CI、OpenAPI/TS 契约、README/迁移与回退说明完整（按适用范围）。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，跨阶段联验与最终验收待 #25/#7 门槛。

## 复核记录

- 实际落点：report/summary.py（单语句卡片聚合）、dashboards.py + dashboard_schemas.py（operation_id=dashboard_summary）、notification/windows.py muted_match（共享静默谓词）、alerts 列表 muted 参数与多值 lifecycle（FIRING,PROCESSING）、frontend/src/domains/dashboard/ 四组件、AlertsView 未恢复/静默筛选。无新表、无迁移（ix_alert_events_created 已覆盖趋势查询）。
- 静默口径：alert_events.notification_muted 全库无写者，按 windows.muted_match 读取时评估（与 escalation 匹配同口径）。该候选解释待 D07/DD-05 批准时复核；未写事件表，未引入调度器。
- 初审缺陷与整改：被取消请求抛 ApiError（非 DOMException），旧请求 catch 覆盖新请求状态导致「请求已取消」残留——改为 signal.aborted 静默让位，onMounted 由 scopeId watcher 单一触发；vite preview 补 /api、/health 代理支持构建产物浏览器复核。
- 测试证据：PG16 五项（R01 恢复样例与卡片=列表一致、R02 静默计数与 422 冲突、自然日趋势、空 scope null 与越权审计、性能基准 <3s）通过；前端 91 项全通过；OpenAPI 5 项通过（路径集合同步 /api/v1/dashboard/summary）；构建与 dist 门禁通过。
- 浏览器复核（构建 Vue + 真实 API + 独立 PG16 库 opspulse_e2e22，合成数据）：登录与菜单权限裁剪正常；7 卡片初值 25%/2/1/1/0/0；静默下钻列表 1 条与卡片一致、筛选回填「未恢复+静默中」；未恢复下钻 2 条一致；趋势 12-18=2；风险对象严重→预警排序；最新告警打开详情页；确认恢复+模拟采集新鲜 → 健康率 50%、待归档 1；归档后健康率保持 50%、待归档 0、无残留。未发送真实通知。
- 本地环境限制：promtool 桩与真实 AM/Prom 服务测试在 clean 基线同样失败（可复现、与本次改动无关），按既有边界交 Linux CI。
- 技术验证不替代 D03/D04/DD-08 及治理 #7 审批；跨阶段联验与最终验收保持开放。
- 独立复审（changes_requested，已整改）：①阻塞项——下钻链接未携带 scope_id，多 scope 下卡片与列表计数不一致（FR-DASH-03/设计 02 §4）：SummaryCards/RiskList 链接补 scope_id，AlertsView/ResourcesView 读取并携带 query scope_id，UI 测试断言同步；②顺手项——finally 无条件熄灭 loading 改为仅当前请求生效，补「刷新取消前次请求并保留 as_of」用例；③CI 首跑失败根因——测试克隆 target 的 scrape_interval_seconds=15 使新鲜窗口仅 30 秒，超时即判过期（本地快、CI 慢的时序差异），改为 3600 后与用例语义一致。复审非阻塞项留存：MANUAL 脱敏无直接后端用例（口径复用 alert/read）、趋势图硬编码色值待设计 token 体系、scope 选择器显示 UUID 待 UX 优化、P95 正式基准随阶段验收开放。
