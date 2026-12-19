# S7-05 · #30 业务级通知路由与策略增强

基线 main e98b652。FR-NOTIFY-05（P1）。验收核心三条（PRD:321、系统设计:245、设计 05:11 三处一致）：**业务 scope 优先匹配 → 默认兜底 → 冲突拒绝启用**。设计 01:49（策略版本化契约）、02:134-136（策略路由）、05:11/27/52（路由决策/重解/预检作废）、07:22/28。E2E-13。依赖 #25 按 PLAN §3 候选先行（同 #26/#27 前例）。非目标：不做飞书与生产渠道承诺；不越过 DD-05 未决线（默认收件范围待批准——delivery_enabled 仍全链路 False，外发仍禁）。

## 结构性分歧决策（研究报告第 6 节三项）

1. **策略表模型**：按设计 01:49 新建 `notification_policies` + 不可变版本表（0017），承载 enabled/active_version/stage_routes/recovery_enabled/content_hash；**旧 policy_versions（#21 预检快照）保留不动**——预检链路（config.check/draft）继续工作，新旧版本表互不干扰，避免不可变表 ALTER。默认策略以 scope_id IS NULL 表达（部分唯一索引）。
2. **组模型**：不重建 oncall_groups 实体表。#20 已交付 notification_groups 角色映射（四角色完整性校验 + PUT /contacts 全量替换）并有测试；设计的 /oncall-groups CRUD 形态与现状分歧**记录为偏离**，组完整性校验复用现有实现（FR 验收核心是路由三条，非组 CRUD 形态）。
3. **渠道模型**：不重建渠道实例。stage_routes 引用现有三渠道 kind（WECOM/SMS/EMAIL/INBOX），渠道验证沿用 config_epoch/verified_epoch 与 CHANNELS 白名单。

## 十维审查与步骤

1. 需求。业务 scope 启用策略优先匹配路由；无匹配走全局默认启用策略；冲突（同 scope 第二启用/默认第二启用）被部分唯一索引与应用层双重拒绝；启用前 validate 预检（等级/阶段/渠道 verified/收件人组完整/重复匹配，复用 config.check issues）；策略变更后 jobs 可追溯版本（policy_version_id）且失败任务支持管理员显式重解（仅 simulated+test/local，不重发 SENT）。
2. 架构。新域模块 backend/app/domains/notification/policy.py（启用/验证/路由解析 resolve_routes）；0017 迁移 expand-only；路由解析挂 delivery.plan 与 escalation.preview（local/test 合成链路），无匹配回退现有常量 ROUTES（向后兼容）。
3. 模块。0017：notification_policies(id,scope_id NULL,enabled,active_version_id,version,created_at) + policy_scope_versions(id,policy_id,number,stage_routes JSONB,recovery_enabled,content_hash,snapshot JSONB,created_at，不可变 trigger) + notification_jobs ADD COLUMN policy_version_id（可空）+ 两条部分唯一索引（每 scope 至多一个启用；默认至多一个启用）。API：POST /notification-policies/{id}/validate、POST /notification-policies/{id}/enable、POST /notification-policies/{id}/disable、GET /notification-policies/{id}、POST /notification-policies（创建草稿=新结构）；retry 门禁扩展。
4. 数据。0017 expand-only；旧表零改动；六处清单（test_rules 单处白名单以 grep 兜底确认）。
5. API。全部 policy.manage 成对 + 同域校验：POST /notification-policies（I scope_id?,stage_routes,recovery_enabled）→ 201 草稿；GET /{id}；POST /{id}/validate → 200 {issues,current,conflicts}；POST /{id}/enable → 200（冲突 409 POLICY_CONFLICT、缺渠道/收件人 422 VALIDATION_ERROR）；POST /{id}/disable → 200。retry（FAILED + simulated + test/local）扩展：策略版本已失效时允许显式重解（理由审计沿用）。
6. 安全。policy.manage (permission,scope) 成对；默认策略操作要求 policy.manage 且调用者为全局或对应 scope（默认策略 scope NULL——允许任一持有 policy.manage 的 scope 管理员管理默认策略？**决策：默认策略属于全局配置，要求 policy.manage 对任意 scope + 全局可见性由既有 admin 界面承载；实现为允许任一 policy.manage 持有者操作默认策略（审计 scope_id=None）**。stage_routes 引用校验（渠道 kind 白名单、角色四值）。审计同事务（enable/disable/create）。
7. 并发。启用动作 CAS（notification_policies.version乐观）+ 部分唯一索引兜底并发双启用；draft 版本号乐观冲突沿用；resolve_routes 读走单查询（scope 优先，miss 再默认）。
8. 性能。路由解析 ≤2 次索引查询（scope 启用 + 默认启用）；部分唯一索引同时服务路由查询。
9. 测试。先写测试。真实 PG：scope 策略启用后 plan/preview 用 stage_routes 渠道；无 scope 策略走默认策略；scope 与默认均无 → 常量回退；同 scope 第二启用 409（并发双启用被索引拒绝）；默认第二启用 409；缺渠道/收件人 enable 422；渠道变更后 validate current=false；retry 在策略版本失效后显式重解成功且审计；跨 scope 操作默认策略审计 scope_id=None；前端策略页启用/冲突展示。
10. 回退。0017 expand-only 回退 DROP 新表/列；路由解析无策略时回退常量——前端隐藏入口即回归。

## 证据化审查

- FRS：功能需求 :315-317（FR-NOTIFY-05 原文）、:323、:363（NOTIFY 契约行）、:404（E2E-13）。
- PRD：:321（路由三条核心）、:319（幂等）、系统设计 :245。
- 设计：05:11（路由决策原文）、05:27（重解）、05:52（预检作废）、01:49（表契约）、01:52（jobs 字段）、02:134-136（路由）、07:22/28。
- 现状：delivery.py:14/57-93（硬编码路由）、escalation.py:16-20/155、config.py:18-109（预检/draft/快照）、0011:26-29/73-77（旧版本表）、notification_schemas.py:66-93。
- 测试参照：test_notifications.py:130-184/292-361（预检/draft 模式）、test_notification_escalation.py。
- Journey：评审 :304（FR-NOTIFY-05 P）、G11（:244；整改 :28）。

## 验收

- [ ] E2E-13 相关：业务路由优先/默认兜底/冲突拒绝可观测、失败重解、无收件人不显示就绪。
- [ ] FR-NOTIFY-05 与设计逐项核对（含偏离声明：组实体与渠道实例模型不重建），测试证据完整。
- [ ] OpenAPI/TS 同步、CI 通过；DEVELOPMENT 迁移与回退说明。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 与 DD-05。

## 复核记录

（实现与独立审查后填写）

### 独立评审整改（2026-12-19，评审结论 changes_requested → 已整改）

评审对象 d47ec67（首轮 CI run 50473960175 三 job 绿）。三项 P1 与 P2 处置：

- **P1-1**：escalation preview 路由解析改用 `event.scope_id`（原误用 API 查询参数，与 stages 落库口径不一致），并在循环外一次解析；补判别测试（不传 scope_id 预检 → stages.channels 用策略路由 INBOX 覆盖常量 WECOM+SMS）。
- **P1-2**：`get_policy` 读取授权收紧与写侧同口径（scope 策略严格成对、默认策略任一 policy.manage 持有、404 掩码）。
- **P1-3**：前端 loadPolicy 改只读（新增 `GET /notification-policies?scope_id=` 列表端点）；enable/disable 响应统一 `NotificationPolicyState`（消除前端响应形状错配崩溃）；启用按钮禁用条件绑定 latest 草稿存在性。
- **P2-1/2**：stage_routes/snapshot 改 JSONB；补不可变 trigger（UPDATE/DELETE 拒绝，0011 前例同款）。**P2-3**：DEVELOPMENT S7-05 章节与本复核记录补齐（含 /scoped 子路径偏离声明）。**P2-4**：scope-vs-default 判别断言（并存时 scope 事件走 WECOM 而非默认 INBOX）、preview 判别测试。**P2-5**：解析移出 stage 循环。**P2-6**：scope_id 部分唯一索引防并发首建双行。**P2-7**（TOCTOU）记录为管理操作可接受风险。
- **声明修正**：enable 的"CAS 乐观"实为行锁实现（无 expected_version 入参），语义等价；POLICY_CONFLICT 的 IntegrityError→409 路径在单 policy 模型下为防御性代码（不可达），保留并声明。

整改后验证：真实 PG 5/5（新增 preview 判别与 scope 优先判别）；回归 notifications/escalation/openapi/migrations/identity 通过；前端 TS/eslint/vitest 通过。

### 复审整改（2026-12-19，复审结论 changes_requested → 已整改）

复审核验 P1-1/P1-2 落地成立、判别测试通过（评审员实测 5/5 与 23/23/13/13/9/9）；一项阻塞与 P2 处置：

- **[B1] P1**（整改引入）：GET /notification-policies 声明 `list[NotificationPolicyState]` 而服务层返回 `{"items": [...]}` → 运行时 500。已修：服务层直接返回数组；补 `test_list_policies_shape_and_visibility`（数组形状 + latest_number 字段 + 默认口径 + reader 404 掩码）。
- **[N1] P2**：默认策略唯一索引原为 id 列唯一索引（恒空转）——改常量表达式 `(1) WHERE enabled AND scope_id IS NULL`，文档措辞随实修正。
- **[N3] P2**：c621510 时点 openapi 快照陈旧由 2125402 补救；本记录补记该时间线。
- **[N4] P2**：删除无引用的 `NotificationPolicyEnable` schema。
- **[N2]/[N5] P2**：trigger/守卫测试与前端策略区块 vitest 记录为后续迭代（trigger 行为已由复审实测验证）。
- 风险观察（preview INITIAL 用常量与 plan 策略路由不一致）记录为另立 Issue 候选，不属本 Issue 范围。

整改后验证：真实 PG 6/6（新增列表形状用例）；migrations 9/9（含 roundtrip 与 trigger 实测）；openapi check 通过；前端 111/111、TS、eslint 0 error；make lint 通过。

### 浏览器端到端验证（2026-12-19，真实链路 vite preview + uvicorn + 独立 PG 库）

- 通知策略页（settings-notifications）策略区块：加载策略（GET 列表只读，无创建副作用——P1-3 整改验证）→ 显示「策略 … 未启用 · 最新草稿 v1」。
- 预检：issues 空、can_enable、提示「可启用。」。
- 启用：状态切「已启用（v1）」，按钮切为 停用；DB 核验 notification_policies.enabled=true、active_version_id 非空；审计 draft/enable SUCCESS 且 scope_id 为真实业务域。
- 验证服务已停止。
