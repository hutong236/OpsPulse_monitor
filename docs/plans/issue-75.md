# S8-04 · #75 DD-05 默认收件人推断与恢复通知实现

基线 main e41fdb5。依据：ADR 登记 §12 批准的 DD-05 语义（e41fdb5，所有者 2026-12-20 批准）+ 主归属 FR-NOTIFY-03/04（#21/#20 已交付）。通知域现状：`delivery.plan()` 为 local/test 专用合成入口（显式 user_id，无自动收件人选择）；EVENT_RECOVERED 意图已入箱但无消费者；升级 ROLES 常量不变。

## 未决决策边界与解释钉定

- §12 语义"FIRST_ONCALL→SECOND_OWNER→P1/P2 逐级 MANAGER→P1 终点 APP_OWNER，沿用既有升级阈值"钉定为：**收件人梯子**（取第一个有合格当值成员的层级），逐级顺序 FIRST_ONCALL→SECOND_OWNER→MANAGER→APP_OWNER 终点；升级阶段阈值（P1_UNCLAIMED_5/P2_UNCLAIMED_15 等）与 escalation ROLES 常量**不变**（"沿用既有阈值"= 不新增升级阶段）。此解释随本 Plan 在 #75 留评供所有者复核。
- EVENT_RECOVERED 消费生成两类站内任务（INBOX only）：恢复通知（原始收件人集合）+ 待归档通知（resource owner，缺省 APP_OWNER）；收件人集合可重叠，去重靠 ON CONFLICT 键。产品若要求合并为单通知，随评审反馈调整。
- 真实外发不在范围（供应商审批标记下次测试）；默认 ROUTES 不变；停机补发不做（DD-05 保留项）。
- D04 已 Accepted：运行健康口径不变更。
- **manual.recover 不产生 EVENT_RECOVERED 意图**（评审 requirement_gaps 钉定）：全仓唯一生产入箱点为自动恢复路径（engine.py:784）；手动恢复只取消不 enqueue——手动恢复事件无恢复/待归档通知。是否补齐留所有者裁决，不默认扩展。

## 十维审查与步骤（要点）

1. 需求。三块：①默认收件人梯子推断（生产入口，替代 local/test 专用 plan 的显式 user 限制）②EVENT_RECOVERED 消费 → 恢复通知（原始收件人集合，站内）③待归档通知（resource owner 缺省 APP_OWNER，站内）。
2. 架构。新增 `notification/recipients.py`：`resolve_default_recipients(conn, scope_id, severity)`（梯子纯查询）+ `resolve_original_recipients(conn, event_id)`（INITIAL 任务去重收件人）+ `resolve_archive_recipient(conn, resource_id)`；`delivery.py` 增生产入口 `plan_default(engine, event_id)`（消费 EVENT_CREATED）与 `plan_recovery(engine, event_id)`（消费 EVENT_RECOVERED），复用 eligible 过滤与任务插入（stage 扩展 'RECOVERY'/'ARCHIVE'）。
3. 模块。recipients.py 新增；delivery.py 增两入口与 stage 常量；worker/main.py 不改（process 循环直接覆盖新任务，claim 已按 simulated 过滤，INBOX 任务 simulation=False 才认领——生产 worker 认领站内任务确认现有语义）。intents 状态推进 CONSUMED（现枚举含 PENDING/CANCELLED，需迁移扩枚举或复用现有状态集——核对 0011 迁移 CHECK 约束后定，expand-only）。
4. 数据。意图 status **实有 CHECK** `ck_alert_intents_status`（0009:181，三值枚举——初判「无 CHECK」经实测证伪）：迁移 0021_recipient_intake expand-only 扩 CONSUMED/SKIPPED_MUTED/SKIPPED_NO_RECIPIENT，降级守卫要求无新状态行。notification_jobs.stage 无值 CHECK（0011 仅 DEFAULT，0020 仅约束 TEST⇔event_id NULL），RECOVERY/ARCHIVE 携 event_id 直接合法。
5. API。零新增契约（收件人推断为系统行为，审计可追溯）；INBOX 任务经既有 inbox 接口可见。
6. 安全。eligible 复用（alert.read/inbox.read 成对校验）；推断路径写审计（actor SYSTEM，含梯子命中层级）供追溯；无明文秘密。
7. 并发。消费幂等：intent 按 dedupe_key 唯一，任务按 (event_id,stage,recipient,channel) 冲突跳过；FOR UPDATE OF e 沿用。
8. 性能。梯子查询按 scope 索引；无新增高频路径。
9. 测试。先写 `test_default_recipients.py`：梯子逐级回退表驱动（每级有/无合格成员）、终点 APP_OWNER、INBOX-only、恢复通知收件人集合=INITIAL 去重、待归档 owner 缺省 APP_OWNER、muted 事件跳过、重复消费幂等、非 local/test 环境拒绝入口（plan_default 为生产入口不做该限制——与 plan 区分）。真实 PG16。
10. 回退。迁移降级恢复枚举（要求无 CONSUMED/RECOVERY/ARCHIVE 行）；recipients.py 独立可回退；交付后 plan() 保留不删（合成夹具兼容）。

## 证据化审查（锚点）

- delivery.py:1 docstring"无自动收件人选择"（本任务正是补齐该能力）；:63 plan() local/test 限制；:86 任务插入 ON CONFLICT；:28 eligible()
- policy.py:580 resolve_initial / :597 resolve_stage（渠道解析复用，不动）
- escalation.py:17-19 ROLES 常量（不变）
- engine.py:784 EVENT_RECOVERED 入箱；intents.py:53 cancel 逻辑
- 待归档口径：report/summary.py:51 pending_archive = RECOVERED
- contacts/oncall 表：notification_groups(scope_id,role,user_id)（0011:15，CHECK 四角色），contacts(scope_id,user_id,enabled)
- 现状缺口：无生产收件人推断入口；EVENT_RECOVERED 无消费者
- 迁移核对结论：意图 status 无 CHECK（0009:159 仅 default）；jobs.stage 无值 CHECK（0011:33/0020 仅 TEST 约束）→ 零迁移

## 验收

- [ ] 梯子逐级回退与终点 APP_OWNER 表驱动测试全绿（真实 PG16）。
- [ ] 恢复通知站内原收件人集合；待归档通知 owner 缺省 APP_OWNER；INBOX only。
- [ ] 默认 ROUTES/升级阈值回归不变；重复消费幂等。
- [ ] OpenAPI/TS 按需同步；迁移六点清单；CI 通过；Issue 保持开放挂 #25/#7。

## 复核记录

- **独立评审（PR #77 head c2f4b24）结论 changes_requested**：红线 1/2/4/5/6/7 全部 PASS（语义对齐/边界/迁移六点/安全/测试/质量；promtool 本机限制已知）。无 P0。
- **P1-1 整改**：CLOSED 事件 PENDING 意图滞留饿死扫描窗口——`_claim_intent` 生命周期放开 CLOSED（消费侧置 CANCELLED 终态），plan_default/plan_recovery 增 CLOSED 分支；回归测试 test_closed_event_intents_cancelled。
- **P2 整改**：①plan_recovery 补对称审计（originals/archive/resource_id）；②补 5 例测试：空梯子 SKIPPED_NO_RECIPIENT、梯子成员无 inbox.read 整层滤空（梯子按「有成员」选层、授权过滤在其后——语义随本条钉定）、CLOSED 终态、恢复静音跳过、consume_pending_intents 混合消费与幂等；③_claim_intent docstring 排他锁措辞修正；④本节 §4 章体修正（初判零迁移经实测证伪过程如实保留）。
- **边界新增（供所有者裁决）**：manual.recover 不入箱恢复意图——手动恢复事件无恢复/待归档通知。
- 整改后复跑：test_default_recipients 12 例全绿（原 7 + 新 5）；make lint 全绿。
- 实测核对修正 §4：`alert_notification_intents.status` 实有 CHECK `ck_alert_intents_status`（0009:181，三值枚举）——初判"无 CHECK"有误；新增迁移 0021_recipient_intake expand-only 扩枚举（CONSUMED/SKIPPED_MUTED/SKIPPED_NO_RECIPIENT），降级守卫要求无新状态行；六点清单已走（HEAD/两处断言/rules 白名单/feishu roundtrip 断言/全仓 grep/CI）。
- `ck_alert_events_recovered` 要求 RECOVERED 需 resolved_at 非空——测试种子里补 resolved_at。
- 实现顺序调整：测试先行 7 例初跑暴露帮助函数缺陷（_groups 误插全量用户）与登录会话绑定语义（登录必须绑 BOOTSTRAP 会话，切用户需先登出）——均修正后全绿。
- 收件人接口返回 (列表, 命中层级) 元组供审计；psycopg 自动解析 uuid 列，不再二次包装 UUID。
- 消费入口 `consume_pending_intents` 接入 worker tick（main.py），PENDING 意图按创建顺序限量消费。
- 回归：通知五族 40 例全绿 + OpenAPI/迁移/rules（promtool 两例本机 Linux 二进制限制，CI 为准）；make lint 全绿。
