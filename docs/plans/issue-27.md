# S7-02 · #27 资源分组与响应、多维报表增强

基线 main 92da2cc。FR-DASH-04 / FR-RES-05 / FR-RPT-04 / FR-RPT-05（P1）。设计 01 §2（:23 分组表契约、:41 alert_events claimed_at/created_severity、:96 报表口径）、02（:84-85 分组路由、:156-159 工作台/报表契约）、06（:31/:35/:42）、07（:28 聚合授权）；PRD §5.4.8（:340-355 统计口径）；FRS :167/:193-197/:334-335/:364/:398-400。E2E-07/08/09。依赖 #25 按 PLAN §3 候选先行（同 #29/#31/#26 前例）。非目标：不做 P2 恢复时长、健康引导、自研动态基线。

## 需决策项的处理（研究第 9 节）

1. **窗口可配置性**（PRD :389「可配置时间窗默认近 7 日」vs FRS :167「近 7 个自然日」）：实现为 `days` 参数默认 7、范围 1–31，默认满足 FRS 原文，参数满足 PRD 可配置；无 ADR 前不改默认值。
2. **分组权限**：复用 `resource.read/manage` 成对（设计 02:84-85 原文 + 前端 routes.ts:27 已绑 resource.manage），不新增权限点。
3. **业务+资源维度**：「业务」即 scope。单 scope 请求下 scope 维恒定；`group_by` 支持组合 `day,severity,resource,group`（business 维度即请求 scope 本身，管理员跨 scope 留待全局报表 S8——设计未细化，不在本 Issue 扩散）。
4. **分组重叠计数去重**（FRS :197）：group 维度聚合计数一律 `count(DISTINCT resource_id)`。

## 十维审查与步骤

1. 需求。分组 CRUD/同域成员/列表分组过滤；工作台近 7 自然日首次认领均值（认领落窗、未认领排除、无样本 null、业务时区自然日）；报表 P1/P2 创建占比（created_severity 口径、分母 0 null）；多维下钻至少「时间+级别」「业务+资源（组）」两维；授权聚合（scope 求交、越权 403+审计）。
2. 架构。迁移 0016 两新表（expand-only）；新域 backend/app/domains/resource/groups.py；dashboard/report 扩展现有 summary.py/alerts.py 单语句模式；不新建 dashboard 域目录（现状即 report/summary.py）。
3. 模块。0016：resource_groups(id,scope_id,name,created_at,deleted_at?)+resource_group_members(group_id,resource_id)；U(scope_id,name)、PK(group_id,resource_id) 双复合 FK 同域校验；backend/app/api/v1/resource_groups.py+schemas；reports.py 加 group_by/resource_id/group_id 参数；dashboards.py summary 加 avg_response；前端 ResourceGroupEditor 挂 settings-resources、ResourcesView 分组过滤、SummaryCards 平均响应卡、ReportsView/ReportDrillDown 占比与下钻。
4. 数据。0016 expand-only；降级带数据保护（有行拒绝）；六处清单：ci_migrate_cycle HEAD、test_migrations 版本+表清单、test_rules 两处白名单、reset_identity TRUNCATE、全仓 grep 兜底、make lint。
5. API。GET/POST /resource-groups（Q scope_id,search；I scope_id,name,resource_ids[]）；GET/PATCH/DELETE /resource-groups/{id}（V name,resource_ids[]；引用未清 409）；GET /resources 加 group_id 过滤；GET /dashboard/summary 加 days；GET /reports/alerts 加 group_by/severity 已有/resource_id/group_id；drilldown 同谓词同口径。
6. 安全。resource.read/manage (permission,scope) 成对覆盖全部路由；成员资源必须同域（复合 FK+服务端校验）；聚合 SQL 强制 scope 谓词（含 COUNT）；越权 403+DENIED 审计（沿用 _audit_denied 模式）；下钻 report.read+alert.read 成对。
7. 并发。组名唯一冲突 409 NAME_CONFLICT；成员写走单事务全量替换（PATCH resource_ids[] 全量语义）；同事务审计。
8. 性能。单语句聚合（复用 _ratio NULLIF 模式）；avg_response 走 ix_alert_events_claimed + created 索引；下钻复用现有预算与 LIMIT。
9. 测试。先写测试。真实 PG：分组 CRUD/搜索/成员同域校验/越权 403+审计/引用 409/列表分组过滤；avg_response 认领样本均值、未认领排除、无样本 null、7 日落窗边界、days 参数；占比 created_severity 口径、零分母 null；group_by 两维聚合、分组重叠去重、授权拒绝；跨午夜半开区间（复用 test_report_alerts 模式）。前端 vitest：分组编辑器、平均响应卡、占比与下钻。
10. 回退。0016 降级有数据拒绝；前端移除视图注册即占位；/resources group 参数缺省不影响既有调用。

## 证据化审查

- 表契约：docs/design/01-数据库详细设计.md:23（resource_groups/members）；口径 :96；alert_events claimed_at :41。
- 路由契约：docs/design/02-API接口详细设计.md:84-85（分组）、:156-159（工作台/报表/drilldown）。
- 统计口径：docs/PRD-统一监控告警平台-V1.0.md:340-355（:342/:347/:352/:355）。
- 权限：docs/design/07-权限与安全详细设计.md:28（聚合授权）；catalog.py:40-55。
- FRS：功能需求 :167/:193-197/:334-335/:364/:398-400/:430。
- 代码现状：report/summary.py:103-160、report/alerts.py:127-243、resource/service.py:111、dashboards.py:23-37、reports.py:28-78、0006_alert_eventization.py:115/245-255。
- 测试参照：test_report_alerts.py:280-345（null/403/审计/422 模式）、test_dashboard_summary.py、test_openapi.py:25-111（path 集合锁定）。

## 验收

- [ ] E2E-07/08 相关：快照一致性、跨午夜、零分母 null、跨域隔离、分组 S7 扩展。
- [ ] 四个 FR 与设计逐项核对，测试证据完整。
- [ ] OpenAPI/TS 同步、CI 通过；DEVELOPMENT/README 迁移与回退说明。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。

## 复核记录

（实现与独立审查后填写）

### 独立评审整改（2026-12-19，评审结论 changes_requested → 已整改）

评审对象 392f91c（首轮 CI run 50464680071 三 job 绿）。四项 FR 符合性判定通过、需决策项处置如实；三项 P1 与部分 P2 整改：

- **P1-1**（members 缺复合 FK 同域兜底）：0016 成员表增加 scope_id 列 + `(group_id,scope_id)→resource_groups` 与 `(resource_id,scope_id)→resources` 两个复合 FK（先例 0007 rule_targets）；服务写入双写 scope_id；测试补"绕过服务直插跨域成员被 DB 拒绝"（IntegrityError 断言）。
- **P1-2**（PATCH/DELETE 越权 404 且漏 DENIED 审计）：拆分可见性门 `_locked_visible`（404 掩码）与动作门 `_require_manage`（403 + DENIED 审计，含 object_id），与 resource 域先例一致；测试补只读用户对可见组 PATCH/DELETE 双 403 + DENIED ≥2。
- **P1-3**（DEVELOPMENT 条目缺失）：补 S7-02 章节（迁移依赖/测试命令/回退约束/口径说明）。
- **P2-5**：分组搜索 LIKE 转义对齐 resource 域 `_like` 惯例。**P2-4**：NAME_CONFLICT details 补 reason/field 提示。**P2-6**：group_id/resource_id 过滤谓词同时作用于卡片计数（卡片与 breakdown 同口径），测试补 group 过滤下 created_count==2 断言。**P2-7**：补 days=2 自然日边界断言（昨日认领样本计入）。
- **P2-8**（前端裸 UUID 输入）与 **P2-4 部分**（部分唯一索引需契约变更）：记录为后续迭代，不在本 Issue 扩散。

整改后验证：真实 PG 3/3（含新增 FK 兜底/越权 403 审计/卡片口径/自然日边界断言）；回归 migrations/openapi/identity/dashboard/report 37 通过；ci_migrate_cycle ok；make lint 通过。

### 复审整改（2026-12-19，复审结论 changes_requested → 已整改）

复审核验三项 P1 落地成立、无新 FR 缺口；阻塞项与 P2 口径残留处置：

- **阻塞项**（复审指出整改引入的回归）：列表侧 LIKE 转义只改了 `_LIST_SQL`，`_COUNT_SQL` 仍收原始输入 → 通配符搜索下 total 与 items 口径分裂。已提取共用 `escaped_search` 两处同源，补 `search="50%"` 字面搜索 total==0/items==[] 断言。
- **P2**（severity+group 组合卡片未过滤）：`_filtered_event_counts` 补 rid/gid 谓词（与 _CARDS_SQL 同口径），补 severity=P1+group 组合 created_count==1 断言。
- **P2**（raw 家族口径）：产品口径决策——raw 指标恒为 scope 级，DEVELOPMENT.md 口径声明已限定（raw 不随 group/resource 过滤变化），完整 raw 维过滤留待口径确认后另立任务。
- 复审 risk 观察（DENIED 断言计数精度、审计嵌套连接池）记录知悉，≥ 方向断言安全。

整改后验证：真实 PG 3/3；make lint 通过。

### 终审（2026-12-19，结论 approved）

终审针对 4f61e82（复审阻塞项 + P2 口径整改）核验全部通过：escaped_search 单点提取使口径分裂结构性不可再现（ESCAPE 子句与转义顺序匹配、空搜索统一 None 分支）；_filtered_event_counts 谓词与 _CARDS_SQL e CTE 逐字同构、调用点 keyword-only 传参向后兼容、combo 断言在 function 作用域 fixture 隔离下确定成立；DEVELOPMENT.md raw 口径限定与 r CTE/_filtered_raw_counts 实现一致（无 rid/gid）。无新引入问题。非阻塞观察：wildcard 断言判别力有限（结构性修复已独立核验）、真实 PG 3/3 声明按记录采信。终审记录由协调者补记，合并待用户单次授权。

### 浏览器端到端验证（2026-12-19，真实链路 vite preview + uvicorn + 独立 PG 库）

- 分组编辑器：创建「数据库组」（2 成员）成功；列表显示成员数；非空组删除按钮禁用（引用保护）。
- 资源列表分组过滤：全量 3 资源 → 按 group 过滤后仅显示组内 2 个（组外 standalone-node 被排除）。
- 工作台平均响应卡：有认领样本显示「平均响应 1.0 小时」（样本构造三事件认领差均 1h，均值正确）。
- 报表：P1/P2 占比卡显示 66.67%（创建时高等级 2 ÷ 3，created_severity 口径）；多维下钻表 + 维度选择存在。
- **验证中发现并修复 UI bug**：下钻维度列判定误用中文标签与英文 key 比较，维度值显示为空——改为 {key,label} 结构遍历渲染（cellValue 处理 null → "—"）。修复后 TS/eslint/vitest 111/111 通过，重建 preview 已生效。
- 验证服务已停止。
