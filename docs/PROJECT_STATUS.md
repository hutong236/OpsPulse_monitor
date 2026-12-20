# OpsPulse Monitor · 2026-12-20 研发简报

## 主线与活动任务

- 本简报 as_of 2026-12-20，main d8356ba（S8-01 已合入）。S5–S7 及 S8-01 已阶段合入：[PR #49](https://github.com/hutong236/OpsPulse_monitor/pull/49)（#21）、[PR #50](https://github.com/hutong236/OpsPulse_monitor/pull/50)（#22）、[PR #51](https://github.com/hutong236/OpsPulse_monitor/pull/51)（#23）、[PR #52](https://github.com/hutong236/OpsPulse_monitor/pull/52)（#24）、[PR #54](https://github.com/hutong236/OpsPulse_monitor/pull/54)（#29）、[PR #55](https://github.com/hutong236/OpsPulse_monitor/pull/55)（#31）、[PR #56](https://github.com/hutong236/OpsPulse_monitor/pull/56)（#26）、[PR #58](https://github.com/hutong236/OpsPulse_monitor/pull/58)（#27）、[PR #60](https://github.com/hutong236/OpsPulse_monitor/pull/60)（#30）、[PR #62](https://github.com/hutong236/OpsPulse_monitor/pull/62)（#28）与 [PR #65](https://github.com/hutong236/OpsPulse_monitor/pull/65)（#32，merge commit d8356ba，主线 CI run 50503688103 通过）；PR #53、#57、#59、#61、#63、#64 为文档同步。各合并提交的主线 CI 均通过。main ruleset 要求单次 --admin 授权合入。
- 活动分支：issue/33-feishu-channel-r2（[PR #66](https://github.com/hutong236/OpsPulse_monitor/pull/66)，head 407cc5f，CI 三 job 通过 run 50509914198，浏览器闭环验证通过，待单次合并授权）。S7 六项与 S8-01 均已阶段合入（见任务队列）。旧远程分支 issue/33-feishu-channel 因 rebase 被新分支取代，待清理。
- 开发与独立审查使用本地 Agent。未派发云端任务，Cloud 默认环境未列出关联仓库。已验证 #19 阶段合入流程。此前记录的每小时本机巡检已不存在（2026-12-19 确认：本机自动化、crontab、LaunchAgents/LaunchDaemons 与运行进程中均无对应任务）。依次核对活动会话、Issue、PR、head 和 CI run，避免重复开发。
- S9-01 界面基线对齐三阶段已全部合入 main（2026-12-20）：03341a7（[PR #83](https://github.com/hutong236/OpsPulse_monitor/pull/83)，PR1+2a）、aab1314（[PR #84](https://github.com/hutong236/OpsPulse_monitor/pull/84)，PR2b）、ec66915（[PR #86](https://github.com/hutong236/OpsPulse_monitor/pull/86)，PR3；原 PR #85 因 base 未重定落在了堆叠分支，经 #86 对 main 交付）。最终主线 Engineering CI run 50613999443 通过。计划与实测记录见 [docs/plans/issue-82.md](plans/issue-82.md)；[#82](https://github.com/hutong236/OpsPulse_monitor/issues/82) 保持 open，待真实用户走查后关闭。合并遗留分支（issue/82-frontend-ui-baseline、issue/82-pr2b-interaction、issue/82-pr3-pages）待清理。
- #20 仅显式合成收件人验证。D07、DD-05、DD-10 和供应商审批仍待确认。禁止真实发送、推断默认接收组或重放历史通知。

## 任务队列

GitHub #7–34 均 open（截至 2026-12-19）。DONE 为零。#26、#27、#28、#30 曾因功能 PR 正文使用 `Closes #n` 在合并时被自动关闭，已于 2026-12-19 重开并留评论；阶段交付 PR 按 CONTRIBUTING 仅用 `Refs #n`。以下按可联调和最终验收分开记录。

| Issue | 状态 | 证据与下一步 |
|---|---|---|
| #7 | WAITING_APPROVAL | DD-04 已接受，其余 19 项 Proposed。需实际业务审批和真实用户 UAT |
| #8–11 | TESTING | PR #36–39 已合并，工程、权限、CI 供联调，逐项核实最终验收 |
| #12–15 | TESTING | PR #40–43 已合并，资源接入和事件化仍需跨阶段联验 |
| #16–18 | TESTING | PR #44–46 已合并，规则发布、处置与源残留仍需验收 |
| #19 | TESTING | PR #47 已合入，保持开放，待 #20、#24 联验与人工验收 |
| #20 | TESTING | [首轮代码 CI](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50306330200) 对应 76669d6，PR #48 已合入，保持开放，待 DD-05 和供应商审批 |
| #21 | TESTING | PR #49 已合入 d0048b3，主线 CI 通过。仅验证窗口与阶段，不自动投递。D07、DD-05 保持未决 |
| #22 | TESTING | [PR #50](https://github.com/hutong236/OpsPulse_monitor/pull/50) 已合入 0adccde，主线 CI 通过。工作台/下钻/静默口径可用；跨阶段联验与最终验收保持开放 |
| #23 | TESTING | PR #51 已合入 830b455，主线 CI 通过。报表/下钻/raw 明细可用。D03 保持 Proposed，settled 暂定值重算机制留待对账任务 |
| #24 | TESTING | [PR #52](https://github.com/hutong236/OpsPulse_monitor/pull/52) 已合入 67daaaba，主线 CI 通过。图 CRUD/状态高亮/节点抽屉可用；非阻塞留存见 [计划](plans/issue-24.md) 复核记录，随 Issue 跟进 |
| #29 | TESTING | S7-04 候选先行：[PR #54](https://github.com/hutong236/OpsPulse_monitor/pull/54) 已合入 cf797c9，主线 CI 通过（run 50444345193）。受影响边/上下游清单/定位建议可用（后端拓扑 12 项 + OpenAPI 5 项 + 前端 101 项 + 浏览器复核）；独立复审 approved 与非阻塞留存见 [计划](plans/issue-29.md)。最终验收挂 #25/#7 |
| #25 | BLOCKED | 等待 #7、#22–24、41 项 P0 和前置 P1 实际验收 |
| #26 | TESTING | S7-01 候选先行：[PR #56](https://github.com/hutong236/OpsPulse_monitor/pull/56) 已合入 36de9ef，主线 CI 三 job 通过（run 50461108732）。维护窗口/逐目标 Silence/对账可用（真实 AM v0.28.1 沙箱 10 用例 + 浏览器端到端）；两轮独立评审整改、复审终修与终审 approved 记录见 [计划](plans/issue-26.md)。最终验收挂 #25/#7 |
| #27 | TESTING | S7-02 候选先行：[PR #58](https://github.com/hutong236/OpsPulse_monitor/pull/58) 已合入 98d3cf6，主线 CI 通过（run 50469575551）。资源分组/平均响应/P1P2 占比/多维下钻可用（真实 PG 3 用例 + 前端 111 + 浏览器端到端）；三轮评审与终审 approved 记录见 [计划](plans/issue-27.md)。最终验收挂 #25/#7 |
| #30 | TESTING | S7-05 候选先行：[PR #60](https://github.com/hutong236/OpsPulse_monitor/pull/60) 已合入 984b385，主线 CI 通过（run 50477659472）。业务路由三条核心可用（scope 优先/默认兜底/冲突拒绝，真实 PG 6 用例 + 浏览器端到端）；两轮评审整改记录见 [计划](plans/issue-30.md)。最终验收挂 #25/#7 与 DD-05 |
| #28 | TESTING | S7-03 候选先行：[PR #62](https://github.com/hutong236/OpsPulse_monitor/pull/62) 已合入 4dc956b，主线 CI 通过（run 50489450689）。COMPOUND 组合条件（and on(instance) 同资源 join）与规则 ID 维度审计筛选可用（真实 PG 用例 + 浏览器端到端）；三轮评审整改记录见 [计划](plans/issue-28.md)。最终验收挂 #25/#7 与 G10；promtool 仅下发/CI 环境强制 |
| #31 | TESTING | S7-06 候选先行：[PR #55](https://github.com/hutong236/OpsPulse_monitor/pull/55) 已合入 d367f35，主线 CI 通过（run 50453955973）。审计 actor/object 筛选、健康聚合、死信重放与运行日志流可用（后端 admin_ops 3 项 + 全量回归 45 项 + OpenAPI 5 项 + 前端 105 项 + 浏览器复核）；独立复审 changes_requested → 整改后 approved，记录见 [计划](plans/issue-31.md)。最终验收挂 #25/#7 |
| #32 | TESTING | S8-01 候选先行：[PR #65](https://github.com/hutong236/OpsPulse_monitor/pull/65) 已合入 d8356ba，主线 CI 通过（run 50503688103）。系统配置（版本 CAS + 审计 + 脱敏）、低健康引导、恢复时长与关闭原因分布可用（后端 20 例 + 前端 121 + 浏览器复核）；独立评审 approved、P2 整改，记录见 [计划](plans/issue-32.md)。最终验收挂 #25/#7；保留策略生效待 D10/DD-10 单独审批 |
| #33 | TESTING | S8-02 候选先行：[PR #66](https://github.com/hutong236/OpsPulse_monitor/pull/66) 已合入 325261c，主线 CI 通过（run 50515047158）。飞书渠道适配器、引用脱敏、独立 TEST 测试发送与 verified 回写可用（后端 7 例 + 通知家族回归 + 前端 124 + 浏览器闭环）；独立评审 changes_requested → P0/P1/P2 整改完成，记录见 [计划](plans/issue-33.md)。最终验收挂 #25/#7 与供应商审批；错误码表待复核 |
| #34 | TESTING | S8-03 Phase 1 并行基线已交付合入：[PR #69](https://github.com/hutong236/OpsPulse_monitor/pull/69) 已合入 b69c0b4，主线 CI 通过（run 50547681441，分支头 run 50547235754）。合成容量基准工具（9 例真实 PG16 单元测试 + [本机基线证据](acceptance/capacity-baseline-2026-12-20.md)）、运维手册候选骨架、[ADR-021](adr/ADR-021-production-deployment.md) 部署草案（Proposed）；独立评审 changes_requested → 两项 P1 整改，记录见 [计划](plans/issue-34.md)。全量范围（DD-T09/T10 按批准值实测、全量真实测试、安全评审、自监控、PITR 演练、生产审批记录）剩余门槛：供应商/合规审批与真实渠道/网络（D10/DD-10 保持 Proposed）、五角色 UAT（J00–J11）与批准决定实现待办（DD-05 默认收件人/恢复通知、DD-07 Operator 适配器、digest 钉扎/许可证评审）；批次 A/B 12 项 + 批次 C 二次输入（D04/DD-05/DD-06/DD-07 Accepted、DD-10 自监控 EMAIL）与 D09/数值已由所有者 2026-12-20 批准（[ADR 登记 §9–§12](adr/README.md)，20 项中 18 项 Accepted）；决策包与处置见 #7 评论 7871330199/7875824947/7876379726/7876570110 |

## #19 验证记录

本地独立审查至 4165289，已整改直接关闭说明、关联可见性、旧健康刷新覆盖和人工源筛选。详见[计划与复审](plans/issue-19.md)。本地 PG16 相关测试 37 通过，另两项真实服务测试交 Linux CI。前端 84 通过，OpenAPI 5 通过。Chromium 使用构建后的 Vue、真实 API 和单独 PG16 测试库，合成节点验证顶栏登记、源筛选、恢复、关闭与刷新。未发送真实通知。真实用户 UAT、#20、#24 仍待执行。

[首轮实现检查](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50303537060) 对应 ca7d5fd。后端失败两项，OpenAPI 路径集缺少新增接口、资源脱敏后缺少活动标识。4165289 分别修复一次，保留原断言。修复后完整结果和最终 SHA 持久化在 PR #47，避免为写入自身 SHA 反复触发工作流。[最终 PR CI 50304084371](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50304084371) 通过，已完成授权合入和主线复验。

## 一致性核对

详细设计 PR #6 和实施规划 PR #35 已合并。FRS 编号与优先级、设计 09 与 ISSUE_MAP 主 Sprint 核对一致，共 63 项唯一 FR（41 P0、19 P1、3 P2）。AGENTS 的仅原型说明、规划初始 SHA 和 BACKLOG 创建时状态早于工程 PR，README 曾止于 #16。以合并记录与实际代码校正进度，保留历史依据和 ADR 状态。#19 的 S4 测试不代替 #20 渠道和 #24 拓扑联验。禁止真实发送。
