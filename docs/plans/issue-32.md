# S8-01 · #32 系统配置、低健康引导与恢复/原因复盘

基线 main 0099930（S7 全部阶段合入）。主交付 FR-ADMIN-03（P1）、FR-DASH-08（P2）、FR-RPT-06（P2）。设计依据：设计 01:60（system_settings）、02:57/156-158/164（Report 与 /admin/settings）、06:44（/settings/system）、07:23/38（settings.manage 与审计）、PRD §5.4.8（PRD:353 恢复时长/关闭原因）、FRS:171/336/346、设计 09:61/102/106（E2E-07/13）。依赖 S7-02（#27，98d3cf6）、S7-06（#31，d367f35）代码均已合入；S6-04（#25）为验收门槛——按 PLAN §3 候选实现先行，Issue 保持开放，最终验收待 #25/#7。

## 未决决策边界（不越过）

- D10/DD-10（保留、RPO/RTO）仍 Proposed：`retention_days` 只记录建议值并标注“未生效、需单独审批”，不实现任何清理任务；影响预览只读。
- D04（健康投影）仍 Proposed：指标过期周期（`STALE_SCRAPE_MULTIPLIER = 2`）不开放配置，只在设置页给出只读说明（设计 06 §2：未交付功能不展示假开关）。
- 低健康率阈值默认 0.8、保留天数下限 90（原型 `prototype/index.html:217`）为候选值，待 G-01（#7）产品确认。
- D03/DD-08 仍 Proposed：恢复时长与关闭原因按候选口径实现，比例 0～1、零分母 null、428/409 约定照旧。

## 十维审查与步骤

1. 需求。FR-ADMIN-03：系统配置（低健康率阈值、保留建议值）带版本与审计；评估周期只读说明；渠道密钥引用脱敏展示，禁止明文。FR-DASH-08：健康率低于阈值时工作台给出“先查严重资源与未恢复告警”的引导与两条快捷链路。FR-RPT-06：窗口内首次恢复事件 `resolved_at − created_at` 均值（未恢复排除）；关闭原因按 `closed_at` 分布，`close_reason IS NULL` 单列为“原因未知”。
2. 架构。配置为单行聚合（`system_settings.key = 'platform'`，value JSON），行级 version CAS；工作台与报表经服务层读取阈值，不经过 HTTP。不引入缓存，不新增队列任务，保留策略不产生任何写入路径。
3. 模块。新增 `backend/app/domains/platform/settings.py`（读取、CAS、脱敏、影响预览）与 `backend/app/api/v1/admin_settings.py`、`admin_settings_schemas.py`；`report/summary.py` 增低健康判定；`report/alerts.py` 增恢复时长、关闭原因分布与 `close_reason` 下钻；前端新增 `domains/admin/SystemSettingsView.vue`、`domains/dashboard/HealthGuidance.vue`、`domains/reports/RecoveryReview.vue`。
4. 数据。新增迁移 `0019_system_settings`：`system_settings(key varchar PK, value jsonb NOT NULL CHECK 对象, updated_by uuid NULL → users ON DELETE SET NULL, version int NOT NULL DEFAULT 1 CHECK ≥ 1)`；无种子行，行不存在时由代码给出缺省值（version 0）。expand-only，降级 DROP TABLE。同步迁移六处（见证据化审查）。
5. API。`GET/PATCH /admin/settings`、`GET /admin/settings/impact`（均 `settings.manage` 全局权限）。PATCH 须带 If-Match：缺失 428，版本不符 409 `VERSION_CONFLICT{current_version}`；请求体 `extra=forbid`，未知字段（含任何密钥字段）422。`DashboardSummary.low_health{threshold,triggered} | null`；`AlertReport.recovery{avg_seconds,sample_count}`、`close_reasons[{reason,count}]`；下钻新增 `metric=close_reason&reason=…`（UNKNOWN 表示 NULL）。全部为增量字段，旧客户端不受影响。
6. 安全。全局 `settings.manage` 校验，拒绝写 DENIED 审计（独立事务）；写请求经 `require_user(write=True)` 校验 CSRF；成功写入与审计同事务（before/after 只含两个配置字段）。渠道 `credential_ref` 只返回掩码（保留末 4 位），响应、审计、日志均无明文；不使用 `type=password` 输入（boundaries 门禁）。SQL 全参数化。
7. 并发。`INSERT … ON CONFLICT (key) DO UPDATE … WHERE system_settings.version = :expected RETURNING version`：并发首次写入仅一方成功，另一方 409，不存在丢失更新。
8. 性能。工作台增加一次主键点查；影响预览按 scope 聚合资源有效状态（复用 `_EFFECTIVE_STATUS`）并限制返回条数；恢复/原因聚合与现有卡片同窗口，走既有 `(scope_id, …)` 索引，不新增索引。
9. 测试。先写测试再实现。后端新增 `tests/test_system_settings.py`：权限与 DENIED 审计、缺省值与脱敏、428/422（明文密钥、下限）、版本冲突与审计 before/after、保留修改不删除任何数据、影响预览。`test_dashboard_summary.py` 增低健康判定（阈值上下、空范围 null、与资源列表 `status=CRITICAL` 计数一致）。`test_report_alerts.py` 增恢复时长窗口（窗口外/未恢复排除）、关闭原因分布（NULL 单列）、原因下钻同口径与 alert.read 成对校验。迁移往返与白名单。前端新增 `tests/settings-ui.test.ts`（掩码展示、If-Match、冲突、预览），扩展 `dashboard-ui.test.ts`（引导文案与两条链路）、`reports-ui.test.ts`（恢复卡片、原因分布与下钻）。OpenAPI 路径集与 TS 类型同步。
10. 回退。迁移降级 DROP `system_settings`（只丢失已记录的配置建议值，无业务数据）；路由与响应字段均为增量，前端把 `settings-system` 从 `deliveredViews` 移除即回到占位页；工作台/报表字段可空，旧前端忽略。

## 证据化审查

- 契约：`docs/design/02-API接口详细设计.md:164`（GET; PATCH /admin/settings，`{settings,version}`，settings.manage，禁止明文秘密）、`:9-12`（If-Match、428、409）、`:57`（Report 含 avg_recovery_seconds）、`:157-158`（/reports/alerts 与 drilldown）。
- 表：`docs/design/01-数据库详细设计.md:60`（system_settings）。
- 口径：`docs/PRD-统一监控告警平台-V1.0.md:353`（恢复时长/关闭原因）、`:393`（DASH-08）、`:481`（ADMIN-03）；`docs/功能需求-统一监控告警平台-V1.0.md:171,336,346`；原型 `prototype/index.html:217`（保留天数 ≥ 90、过期周期 = 2）。
- 权限/审计：`docs/design/07-权限与安全详细设计.md:23,38`。前端：`docs/design/06-前端工程详细设计.md:44` 及 §2“未交付功能不展示假开关”。
- 现状缺口（main 0099930）：无 `system_settings` 表与 `/admin/settings` 路由；`backend/app/domains/identity/catalog.py:70,126` 已有 `settings.manage`（GLOBAL，授予 admin）；`frontend/src/app/routes.ts:36` 已注册 `/settings/system`，`frontend/src/app/router.ts:36-54` 的 deliveredViews 未包含，渲染占位页；`report/summary.py:154` 只返回原始 health_rate；`report/alerts.py` 无恢复/原因聚合，`_METRICS`（:27）仅三个指标。
- 恢复口径依据：`backend/app/domains/alert/engine.py:747-749,768-778` 仅活动态事件被 `_recover` 写 `resolved_at`；RECOVERED 后新代次另建事件（:388-391 → `_open_event`），故单事件的 `resolved_at` 即首次恢复时间。关闭原因枚举 `0009_alert_disposal.py:49-53`，NULL 即 0009 之前的关闭（原因未知）。
- 复用写法：`identity/service.py:1187-1219`（全局权限 `_require`/`_deny`）、`api/preconditions.py:8-18`（parse_if_match）、`rule/repository.py:89-122`（version CAS）、`identity/repository.py:68-108`（insert_audit 同事务）、`api/v1/admin_ops.py`（管理端路由风格）。
- 迁移六处：`backend/scripts/ci_migrate_cycle.py:18,148-172`、`backend/tests/test_migrations.py:126,168` 及表清单、`backend/tests/test_rules.py:13-91,140-148`、`backend/tests/test_identity_security.py:67-118`（reset_identity TRUNCATE）、`Makefile:48-50` lint、全仓 grep `0018_compound_rules`。
- 契约门禁：`backend/tests/test_openapi.py:25-131`（路径集精确相等）；`make openapi` → `make frontend-types`。
- 前端锚点：`SummaryCards.vue:25-97`（卡片链接模板）、`HealthView.vue:22-57`（全局权限门控）、`ReportCards.vue:23-59`、`ReportDrilldown.vue:13-56`、`frontend/tests/dashboard-ui.test.ts:98-123`（挂载范式）、`frontend/tests/boundaries.test.ts:25-38`。

## 验收

- [ ] FR-ADMIN-03：GET/PATCH /admin/settings 与影响预览可用；未授权 403 且有 DENIED 审计；明文密钥 422 且不落库；版本冲突 409；修改保留天数后事件、raw 与水位数据零变化。
- [ ] FR-DASH-08：阈值可配；健康率低于阈值时工作台显示引导与“严重资源”“未恢复告警”两条链路，参数与卡片下钻一致；空范围不显示。
- [ ] FR-RPT-06：恢复时长只统计窗口内首次恢复事件，未恢复排除，零样本 null；关闭原因按 closed_at 分布，原因未知单列；原因下钻与分布同口径。
- [ ] OpenAPI/TS 同步、迁移往返、CI 通过；README/DEVELOPMENT 与回退说明完整。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7，保留策略待单独审批（D10/DD-10）。

## 复核记录

- 独立评审（针对 aef66fe）结论 **approved**，无 P0/P1。红线逐项验证：settings.manage 全局默认拒绝（三端点 DENIED 审计、表零写入）；写审同事务；密钥仅掩码（响应/审计无明文，api_token/credential_ref/password 形态字段 422 不落库）；保留建议值无任何删除路径（五表计数零变化含 notification_jobs/alert_notification_intents 清理落点）；报表新聚合 scope 全过滤、SQL 全参数化；恢复口径经真实 AM webhook 代次用例证明首次 resolved_at 不被改写；CAS 并发首次写入双线程仅一方成功；迁移六处同步无残留 0018 引用；OpenAPI/TS/路径集/boundaries 门禁通过。
- P2 整改（本次提交）：①并发首次写入竞态输家的 409 改为事务内重读真实版本（设计 02:12）；②设置页补通用失败提示分支（对齐 MaintenanceView/AuditView 先例，含 422 可见反馈），并补前端用例；③补 reason 不属于 close_reason 口径的 422 负面用例（created/closed/cohort_closed × reason）。
- P2 记录不改动：设计 02:57 Report 契约与 /admin/settings 增量字段的设计文档回写，随合并后 docs PR 对齐（计划 §5 已声明形状，OpenAPI/TS 为机器契约已同步）；计划 §3 列出的 `domains/reports/RecoveryReview.vue` 实际并入 ReportCards.vue（功能等价、范围更小，清单偏差声明）。
- 测试证据（整改后复跑）：后端 test_system_settings 7 + test_report_recovery 2 + test_dashboard_summary 6 全绿（真实 PG16）；test_openapi 路径集含 /admin/settings 两路由；前端 121/121（settings-ui 6、dashboard 5、reports 6 等），typecheck 通过、lint 0 error（warnings 均为既有文件遗留）；本机全量回归 26 个失败与 main 基线逐条一致（promtool/真实 AM/Prom 缺失），零回归。
- PR CI：run 50501436203（head 1405e10）三 job 全部 success。
- 浏览器复核（真实栈：种子 PG + uvicorn + 构建后 Vue preview，root.admin 会话）：①工作台——低健康引导条出现（阈值 80%、健康率 0%，无关键目标按未知计入非健康的候选口径），两条快捷链路可见；②系统配置——表单渲染、评估口径与保留策略（未生效/PENDING_APPROVAL）说明正确、影响预览（80% 阈值 1/1 范围触发、保留 90 天触及 0 条）、阈值改 0.5 保存生效且旧预览按设计清除；③报表——平均恢复时长 2.2 小时/首次恢复 2 例（种子 20 分钟与 4 小时两例均值）、关闭原因 重复2/误报1/原因未知1（窗口外 KNOWN_ISSUE 排除）、原因未知下钻链接带 metric=close_reason&reason=UNKNOWN 且表格行显示「原因未知」。
- 最终验收保持挂 #25/#7 门槛，Issue 保持开放；保留策略生效待 D10/DD-10 单独审批（#7）。
