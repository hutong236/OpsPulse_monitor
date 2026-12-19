# S7-03 · #28 增强规则与完整规则变更审计

基线 main cf85b7d。FR-RULE-05/06（P1）。验收核心（FRS :267-273）：**组合条件及业务标签**（动态基线 V1.1 且界面不得提供未实现开关）+ **按规则 ID 维度记录操作者/时间/diff 的可筛选审计**。设计 04:7（组合条件限定同资源 join key，S7 验证）、01:31-33（表契约）、02:103-112、07:21。E2E-10/13。依赖 #25 按 PLAN §3 候选先行（同 #26/#27/#30 前例）。非目标：动态基线（V1.1）、不做"组合规则"（PRD L570 历史口径，以 L435 为准）、不重建组/渠道模型。

## 结构性决策（研究报告缺口 5/9/10 项）

1. **组合条件模型**：新增 mode `COMPOUND`——`conditions JSONB`（2–4 个子句：metric∈{cpu,memory} + operator + threshold），AND 组合，同资源 join key=instance（`and on(instance)`）。旧 THRESHOLD/PROMQL 路径与存量数据零改动（0018 DROP/重建 ck_rule_versions_template 放行 COMPOUND + conditions 校验）。**不做 OR**（设计 04:7 只授权 AND 同资源组合）。
2. **标签选择器**（FRS L245 生效范围属 FR-RULE-01，#16 已交付 TESTING）：不扩大范围；业务标签（labels 输出）#16 已实现。偏离记录。
3. **FR-RULE-06 落点**：审计**写入**已完整（rule.create/update/publish/rollback/reconcile 及 blocked/result/denied）；缺口在**查询筛选**——audit-logs 查询加 `object_id` 精确过滤与 `action_prefix` 族过滤（`rule.%`），前端 AuditView 加两个筛选输入。即"按规则 ID 维度筛选"。
4. **全局 GET /releases 列表**（设计 02:109）：不纳入（per-rule 列表已满足发布历史；范围收敛声明）。
5. **aggregation_label**：维持现状（仅存储），语义并入延期。

## 十维审查与步骤

1. 需求。COMPOUND 组合条件（AND 同资源 join）expr 生成与 promtool 校验；组合条件版本 diff/审计 after 含 conditions；审计按规则 ID（object_id）与规则动作族（rule.%）可筛选；界面无动态基线开关（现有 RulesView 无——合规）。
2. 架构。0018 迁移：rule_versions ADD conditions JSONB（NULL 允许）+ DROP/重建 ck_rule_versions_template（放行 COMPOUND：conditions 非空 + metric/operator/threshold NULL）与 ck_rule_versions_mode（+COMPOUND）；templates.render_compound（子句 `and on(instance)`）；audit repository 查询加 object_id/action_prefix。
3. 模块。templates.py（compile_draft/render_compound/校验）；rule_schemas（CompoundCondition/RuleDraft.conditions）；service.compile_draft 接入 + _audit_after 含 conditions；api rules.py 无新路由（preview 复用）；admin.py + identity/repository.py audit 查询参数；前端 RulesView.vue 组合条件 UI + AuditView 筛选。
4. 数据。0018 expand（DROP CHECK + ADD CHECK + ADD COLUMN）；六处清单。
5. API。无新路由；POST /rules|PATCH|preview 接受 conditions；GET /admin/audit-logs 加 object_id/action_prefix 查询参数。
6. 安全。promtool 校验强制（COMPOUND 生成 expr 必过 promtool check rules，CI 有 promtool）；schema 白名单拒绝未知字段；审计同事务。
7. 并发。沿用乐观锁/preview_hash 闭环，零改动。
8. 性能。expr 长度 4096 上限沿用；audit 筛选走既有 0014 索引（action+occurred_at；action_prefix 用 LIKE 'rule.%' 走 action 前缀扫描——0014 索引 (action, occurred_at) 支持）。
9. 测试。先写测试：COMPOUND expr 生成判别（两条件 and on(instance)）、promtool 语法错误定位（CI）、DDL CHECK 放行/拒绝、审计筛选（object_id + action_prefix）、前端组合条件 UI。本地无 promtool：结构校验降级路径（promql.py L30-33）覆盖生成正确性，promtool 断言在 CI。
10. 回退。0018 降级 DROP conditions 列 + 恢复原 CHECK（COMPOUND 行存在则拒绝）；前端隐藏 COMPOUND 模式即回归。

## 证据化审查

- FRS：功能需求 :267-273（FR-RULE-05/06 原文）、:245（FR-RULE-01 标签选择器属 R1）、:361/:401（契约与 E2E-10）、:443/:459/:462（S7 范围与动态基线 V1.1）。
- PRD：:435-436（组合条件/业务标签 + 变更审计）、:570（组合规则历史口径，以 :435 为准）、:548（审计记平台版本号与下发时间）。
- 设计：04:7（同资源 join key S7 验证、稳定 alertname/保留标签）、01:31-33（表契约）、02:103-112、07:21。
- 现状：templates.py:16-70/119/206-219（单条件生成）、0007:101-109（CHECK 锁死）、service.py:301-378/696-705（preview/审计 after）、identity/repository.py:837-852（审计查询精确匹配）、admin.py:346-383。
- 测试：test_rules.py（promtool=None 降级 :30-33 先例）、test_rule_release.py（真实集群）。
- Journey：评审 :291-292（R05 P / R06 C）、G10（:243、整改 :27）、R11（整改 :47）。

## 验收

- [ ] E2E-10 相关：组合规则错误不下发、部分失败/回滚可见、旧版本 expr 追溯（回归 R11）。
- [ ] FR-RULE-05/06 与设计逐项核对（含偏离声明），测试证据完整。
- [ ] OpenAPI/TS 同步、CI 通过；DEVELOPMENT 迁移与回退说明。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 与 G10 冻结。

## 复核记录

（实现与独立审查后填写）
