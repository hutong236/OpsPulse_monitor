# S6-02 · #23 报表统计、原始投递对账与授权下钻

基线 main 0adccde（#22 阶段已合入）。FR-RPT-01/02/03、PRD §5.4.8、设计 01 §4.1、02 §3、03 §5、06 §2、09 E2E-07/T13、用户旅程 J10。依赖 S5-02 (#21) 阶段代码已合入。D03（同批完成率与关闭吞吐分离、raw 接收日压缩率、零分母 null）保持 Proposed，仅实现候选口径，不代为批准；FR-RPT-04/05/06 属 #27/#32，不在本切片。

## 十维审查与步骤

1. 需求。今日新增=窗口内事件 created_at 计数（含人工与已关闭）；关闭吞吐=窗口内 closed_at 计数（可含历史）；同批完成率=窗口内创建且 closed_at≤as_of ÷ 窗口内创建数，与吞吐分开呈现，禁止互除；投递压缩率=1−(窗口内 firing raw 中 bucket=NEW_EVENT 条数 ÷ 窗口内 firing raw 持久化条数)，按 raw.received_at 归日，人工与 RESOLVED 投递不参与；分母为 0 一律 null 不填零；窗口内存在 PENDING/DEAD_LETTER 时 settled=false 且比例标注暂定。
2. 架构。只读聚合，无新表、无迁移：raw 侧已有 ix_raw_alerts_receipt(receipt_scope_id,received_at,source_status)，事件侧已有 ix_alert_events_created 与 ix_alert_events_closed；报表域在 #22 的 report/ 内扩展，领域层不依赖 HTTP，跨域只读表与 #22 同先例。
3. 模块。backend/app/domains/report/alerts.py（报表聚合、告警下钻、raw 明细三个读模型）；backend/app/api/v1/reports.py + report_schemas.py（GET /reports/alerts、GET /reports/alerts/drilldown、GET /reports/raw-deliveries，operation_id 前缀 report_）；router.py 挂载；frontend/src/domains/reports/ReportsView.vue + 卡片/下钻/raw 明细组件 + deliveredViews 挂载。
4. 数据。无新表、无索引变更；查询计划用 EXPLAIN 在构造数据上验证并记录。
5. API。/reports/alerts Q scope_id,start,end → 200 Report，权限 report.read (permission,scope) 成对默认拒绝；/reports/alerts/drilldown Q 同窗口 + metric(severity/resource 过滤、page) → page<Alert>，要求 report.read 且 alert.read 成对同时成立，下钻谓词与计数同一 SQL 片段；/reports/raw-deliveries Q scope_id,start,end,bucket,cursor → keyset 分页 RawSummary（不含 labels，防敏感标签外泄），要求全局 raw.read 且 report.read(scope) 成对；隔离与未绑定 raw 的 receipt_scope_id 为隔离范围，天然不进业务范围结果。窗口校验：end>start、跨度 ≤31 自然日候选值、非法 422；时间按 business_timezone 半开区间 [start,end)。
6. 安全。三接口均默认拒绝并审计（沿用 _deny 模式，action=report.alerts / report.drilldown / report.raw_deliveries）；同批完成率下钻只连 created/cohort 口径，不误连关闭吞吐；普通用户无 raw.read 时界面隐藏原始投递入口，服务端仍独立校验。
7. 并发。单请求单事务快照，as_of 取语句 now()；压缩率按接收日归属，跨午夜不改变 raw 归属；settled=false 时响应标注暂定，不把未处理当已压缩。
8. 性能。P95≤3s 门槛：构造数据记录 EXPLAIN 与计时作为基准证据；单请求聚合；下钻 max 100 分页。
9. 测试。先写测试再实现。backend/tests/test_report_alerts.py：J10 样例（5 firing→2 自动、2 自动+1 人工=新增 3、同批 2/3=66.67%、吞吐 5、压缩率 60%）、resolved 与人工 raw 不参与、RESOLVED/QUARANTINE 排除、PENDING/DEAD_LETTER → settled=false、零分母 null、跨午夜半开边界、越权 403+审计、drilldown 三 metric 谓词与计数一致、raw 明细无 raw.read 403、EXPLAIN/计时基准。frontend/tests/reports-ui.test.ts：卡片渲染、null→暂无数据、下钻参数携带 scope_id 与窗口、无 raw.read 隐藏原始投递。OpenAPI 与 TS 类型同步。
10. 回退。deliveredViews 移除 reports 映射即回归占位页；后端路由独立可回滚；无数据写入。

## 证据化审查

- 指标定义：PRD §5.4.8（`docs/PRD-统一监控告警平台-V1.0.md:340`）；J10 数字样例（`docs/用户旅程与需求符合性评审-V1.0.md:196-215`）。
- SQL 形态：设计 01 §4.1（`docs/design/01-数据库详细设计.md:74-96`，CTE 先限授权 scope、业务日服务端 ZoneInfo、半开区间、同快照 as_of、分桶对账）。
- 路由契约：设计 02（`docs/design/02-API接口详细设计.md:157-159`）；前端组件：设计 06（`:42`）。
- raw 表与分桶：`backend/migrations/versions/0005_alertmanager_webhook_inbox.py:22-26`（9 桶枚举）、`:167-172`（receipt_scope_id）、隔离约束 `:236-252`、索引 `:258-276`；入站分类 `backend/app/domains/integration/alertmanager_service.py:840-880`；NEW_EVENT 落桶 `backend/app/domains/alert/engine.py:137,404`。
- 关闭写点：`backend/app/domains/alert/repository.py:1032`（closed_at=clock_timestamp）；索引 `0006:251`。
- 权限：report.read SCOPED、raw.read GLOBAL 仅平台管理员角色（`backend/app/domains/identity/catalog.py:30,73,125-134`）；allows() 语义 `backend/app/domains/identity/authz.py:26-31`。
- 隔离范围常量：QUARANTINE_SCOPE_ID（catalog.py:35），入站未知来源即改挂，业务 scope 报表天然排除。
- 测试夹具：disposal_env→manual→notify 链提供 scope_a/am_a/engine/client/csrf；手工事件 create_bound 模式见 `tests/test_dashboard_summary.py:69-84`；关闭 API 载荷 reason/description + If-Match（`app/domains/alert/disposal.py:351-365`）。

## 验收

- [ ] E2E-07/T13 报表侧：新增 3、关闭 5、同批 2→66.67%；5 raw→2 自动→60%；人工与 resolved 排除、跨午夜与未结算、越权下钻拒绝。
- [ ] FR-RPT-01/02/03 与设计逐项核对，测试证据完整。
- [ ] CI、OpenAPI/TS 契约、README/回退说明完整（按适用范围）。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。

## 复核记录

- 实际落点：report/alerts.py（单语句卡片聚合、drilldown 三口径、raw 明细 keyset 分页）、reports.py + report_schemas.py（operation_id=report_alerts / report_alerts_drilldown / report_raw_deliveries）、frontend/src/domains/reports/ 四文件 + deliveredViews 挂载。无新表、无迁移。
- 候选解释（随 D03 复核）：severity 过滤按对象各自列应用（事件 created_severity、raw 接收快照 severity）；resource 维度与 group_by 留待 S7 多维增强（FR-RPT-05，#27），本切片未实现；比率 round 4 位小数（0.6667 呈现 66.67%）；settled=窗口内无 PENDING/DEAD_LETTER，此时压缩率为暂定值。
- 测试证据：PG16 五项通过（J10 样例 3/5/2→66.67%、5 raw→2→60%、resolved 排除、跨午夜半开、隔离范围排除、未结算 settled=false、零分母 null、越权 403+审计、drilldown 需成对 alert.read、raw 明细需全局 raw.read 且不含 labels/quarantine、性能基准 <3s）；OpenAPI 5 项通过；前端 Vitest 95 项通过、typecheck/lint 通过。
- 浏览器复核：待 PR CI 后在最终 head 执行（沿用 #22 的独立库流程）；Vitest 已覆盖卡片 null、下钻参数与 raw 权限显隐。
- 本地环境限制同 #22：promtool/真实 AM/Prom 用例以 CI 为准。
- 独立复审（changes_requested，已整改）：①B1——前端 dayBounds 用 UTC 墙钟拼 +08:00 致窗口仅 16 小时，改为按日历日直接构造次日 00:00+08:00，测试断言 end−start==24h 且跨月（12-31→01-01）；②B2——下钻分页按钮只递增页码不加载，改为调用 load 的 handler 并补 page=2 请求与替换断言；③B3——severity 过滤与不过滤两条路径 firing 口径分叉且 TEST 桶无法对账，统一显式排除 bucket='TEST'（测试回执属平台自检数据，业务报表口径不含；明细接口保留 TEST 供对账查看），并补两路径一致性、对账闭合（分桶求和+新增=总数）与 settled 断言（未过滤路径）；④顺手项——naive datetime 422（原 500）、drilldown 补 business_timezone、卡下钻改 watch route.query（同路由 query 变化生效）、drilldown/raw 拒绝审计断言补齐。整改后本机复跑：后端 report 5 项、前端 96 项全过。
- 风险留存（复审 N4，随 D03 定稿明确）：severity 过滤路径一次请求多条语句（READ COMMITTED 各自快照），as_of 取首语句；卡片主路径单语句不受影响。
- 仓库级建议（复审提出，非本 Issue 范围，留待后续维护任务）：scripts/export_openapi.py 无 --check 运行会覆写入库 artifact，test_export_script_two_processes_match 存在掩盖契约漂移的副作用，建议改 --check 或写临时文件。
