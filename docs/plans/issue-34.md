# S8-03 · #34 容量、安全、灾备与生产发布评审 —— Phase 1 并行基线

基线 main f53ff29（PR #68 为纯文档在审，不构成本任务依赖）。本 Issue 全范围依赖 #26–#33（均已合入）与 #7 生产审批（RPO/RTO 数值、供应商/合规、五角色 UAT）未决；按"未决项仅允许不依赖该决策的技术验证"原则，本计划只启动**不依赖任何审批的 Phase 1 并行部分**，其余范围（全量真实测试、权限与安全评审、独立自监控、备份 PITR 实际演练、生产网络与渠道审批）保持待审批，不在本 PR 范围。

## 未决决策边界（不越过）

- 不代批 ADR：部署 ADR 仅以 Proposed 草案落地，批准角色/日期留空；RPO/RTO 沿用设计 08 候选值（≤15min/≤60min）并显式标注"待批准"。
- 不宣称生产容量：容量基准是**方法学验证 + 本机合成基线**，产出实测口径与记录模板；4C8G40G 仍为 D10 候选非承诺，本机结果不得外推为生产结论。
- 不生产部署：不触碰 deploy/ 生产配置语义、不执行真实发布、不真实外发；运维手册为候选骨架，安装/恢复命令与 deploy/ 现有 Compose 候选一致。
- 不伪造验收：DD-T09/10、Chrome/Edge 兼容、真实用户与生产审批记录全部留待审批输入到位后执行。

## 范围（Phase 1 三项交付）

1. **合成容量基准**（DD-T09 前置方法学）：`backend/scripts/capacity_benchmark.py` 独立压测工具——按设计 08 §4 候选曲线（1000 资源/10 万历史事件/20 并发读/10 firing/s 稳态/100/s 突发 60s）对运行中栈合成注入，实测 API P95、接收 P95、积压排空、DB 增长，输出 JSON 指标报告；CI 不跑全量基准（运行时长），只跑其单元测试。
2. **运维手册骨架**：`docs/runbooks/production.md`——按设计 08 §5 章节清单（安装/配置/启动/巡检/升级/故障/回退/恢复/责任人）与 §3 恢复演练序列（隔离旧 Worker→恢复 DB/制品→校验水位→三路对账→恢复调度→样例验证）落候选骨架，含 RPO/RTO 实测记录模板（数值留空待批准）。
3. **部署 ADR 草案**：`docs/adr/ADR-021-production-deployment.md`——按模板新增独立 ADR 文件，关联 D09/D10/DD-07/DD-10，结构化列出生产部署待决项（计算形态、备份/PITR 方案、独立自监控渠道、网络/供应商/合规输入清单），状态 Proposed；`docs/adr/README.md` 增索引行。

## 十维审查与步骤（要点）

1. 需求。Issue #34 范围中可并行项即上述三项；DD-T09 负载压测与 DD-T10 备份恢复需批准值实测，本阶段只交付可先行的方法学与记录载体。
2. 架构。基准工具走真实通道：`POST /integrations/alertmanager/{am_id}/webhook`（Bearer webhook token，`alertmanager.py:252`）注入 AM v4 JSON；`platform_source_id` 匹配已注册逻辑源（`alertmanager_service.py:895` _source_decision）避免隔离噪声；隔离路径同为真实写路径，一并计入。读负载打 GET /dashboard/summary、/reports/alerts（report.read 预算路径）。
3. 模块。`backend/scripts/capacity_benchmark.py`（种子、负载曲线、并发读采样、排空观测、指标输出）；领域与 API 层零改动；文档三份新增 + ADR 索引一行。
4. 数据。无迁移、无 schema 变更；种子写专用基准库（创建 `opspulse_bench`），不污染 opspulse/opspulse_test；脚本自带清理说明。
5. API。零契约变更，OpenAPI/TS 不同步。
6. 安全。基准用合成数据与合成 token（`secret://` 引用形态），无真实 IP/凭证/联系人；ADR 与手册不含真实内部信息；工具默认绑定 127.0.0.1。
7. 并发。读负载 20 线程池采样；注入按曲线节流；排空观测轮询 raw_pending/队列滞后（只读查询，不与业务事务竞争）。
8. 性能。工具自身开销与测量口径在验收文档中说明（P95 采样窗口、时钟源）；基线结果仅本机记录。
9. 测试。先写 `backend/tests/test_capacity_benchmark.py`：负载曲线生成（稳态/突发边界）、P95/percentile 计算、种子与清理幂等（真实 PG16）、指标 JSON 结构；全量基准本地实跑一轮，证据落 `docs/acceptance/capacity-baseline-2026-12-20.md`（含硬件、命令、原始输出、限制声明）。
10. 回退。纯新增文件 + 索引一行，revert 单提交即回；无数据回滚需求。

## 证据化审查（锚点）

- 设计 08:67 容量基准候选口径（1000 资源/10 万历史/20 并发读/10 firing/s/100/s 突发 60s；raw/day 公式）；08:54 RPO≤15min/RTO≤60min 候选与恢复演练序列；08:71 运行手册章节清单
- 设计 09:15 可靠性/性能门槛（工作台 P95≤3s、容量及 RPO/RTO 候选指标实测待批准）；09:38 DD-T09/T10 定义
- `alertmanager.py:252` webhook 路由（Bearer token、413/503）；`alertmanager_service.py:895` _source_decision（platform_source_id/隔离）
- `test_alertmanager_webhook.py:225` _post_webhelper、:262 AM v4 payload 形态
- ADR TEMPLATE.md 章节；README §4 门槛分配（生产专属 D09/D10/DD-07/DD-10 留 #34）
- 现状缺口：docs/runbooks/、docs/acceptance/ 不存在；无容量基准工具；ADR 无独立部署文件

## 验收

- [x] 基准工具单元测试真实 PG16 通过（9/9）；全量基准本机实跑一轮并留原始输出证据（acceptance 誊录 + /tmp 日志）；口径限制声明完整。
- [x] 运维手册骨架覆盖设计 08 §5 全部章节与 §3 恢复序列，标注候选状态与待批准输入。
- [x] ADR-021 草案按模板完整，状态 Proposed、批准字段留空；ADR 索引同步（§8）。
- [x] CI 三 job 通过（PR #69 run 50542392123，整改提交后由分支头 CI 复验）；README/DEVELOPMENT 已同步；Issue 保持开放挂 #7 与生产审批。

## 复核记录

- **独立评审（针对 PR #69 head bc4fd37）结论 changes_requested**：红线 1/3/4/5/7 全部 PASS（不代批、无秘密、边界不越过、代码质量、技术正确性）；誊录数字与原始证据逐项一致且算术自洽（22,100=15,500+6,600、113,200=100,000+2×6,600、56,600=50,000+6,600 去重）。无 P0。
- **P1 整改（acceptance 文档）**：①版本指针 c6a431b → 23566ee（成功轮依赖其后 resume/读权限修复）；②运行上下文改为两轮并列对照表并撤销"接收延迟对积压规模敏感"的反向归因（差异驱动指向 DB 翻搅/索引膨胀与身份去重路径，明确不作单因素归因）。
- **P2 整改**：①报告 JSON 剔除 webhook_token（仅本机状态文件保留）；②采样静默窗口 0.2s → 5s（覆盖读 P99 3.7s，避免在途样本漏计）；③空壳 test_report_json_shape 替换为 ReadSampler.summary() 键结构 + 错误路径真实断言，冗余断言移除。
- **P2 留存（不改本 PR）**：PROJECT_STATUS #33 行"待合并授权"由在审 docs PR #68 负责同步，#68 与本 PR 均合入后消除。
- 评审 requirement_gaps 闭环：CI 三 job 由 PR #69 run 50542392123 全绿留痕（评审时点 run 尚未出结果）；本条即复核记录回填。
- 整改后复跑：`make lint` 全绿（186 文件）；`pytest tests/test_capacity_benchmark.py` 9/9（真实 PG16）。轻量复审通过：两处 P1 修正与 /tmp 原始日志逐项核对一致，token 剔除后 grep 全 diff 无 XIoe 前缀字符串。
