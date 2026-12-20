# PLAN.md — V1.0 工程实施路线

> 候选实施计划，详细设计 PR #6 @ 90fbfab03cdbea5d312f4b41a010ae845879935b；规划时 main 为 f6329d7142ce8724443978d207f96bc53a4453dd。实际 Issue 创建日期 2026-12-17。真实用户测试、业务确认及生产审批未完成。

## 1. 交付策略

采用垂直业务切片而非先做全量数据库、再做全量前端。每Sprint交付可运行后端、必要迁移、OpenAPI、前端和测试。FRS §8.3 保持唯一主Sprint；依赖骨架先行不算FR完成。41 P0 S0～S6，GLOBAL-03与NOTIFY-03 P1前置；S7 P1增强，S8 P2与配置/发布评审。计划不指定日期、工期、负责人或容量承诺，待团队确认。

## 2. 前置及并行门槛

详细设计 PR #6 与实施规划 PR #35 均已合入 main。实际进度见[项目状态](PROJECT_STATUS.md)。治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) 可先组织真实用户测试及决策确认，S0不受未决业务影响的技术验证可并行。审批未完成不得越过对应实现/验收门槛；具体见 [ADR](adr/README.md)。真实用户未执行，不能报告需求冻结。S6验收阻塞S7完整增强，S8-03为生产发布前评审门槛，不等同生产部署指令。

| 阶段 | 任务 | 退出标准 |
|---|---|---|
| 治理 | [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) | 五角色真实测试及业务/技术决策记录，关键阻塞闭环 |
| S0 | [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8)、[#9](https://github.com/hutong236/OpsPulse_monitor/issues/9)、[#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)、[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) | 真实DB与迁移、可运行API/SPA、五角色授权、CI/OpenAPI |
| S1 | [#12](https://github.com/hutong236/OpsPulse_monitor/issues/12)、[#13](https://github.com/hutong236/OpsPulse_monitor/issues/13) | 真实Prom scrape与查询、资源映射、健康投影基础、刷新 |
| S2 | [#14](https://github.com/hutong236/OpsPulse_monitor/issues/14)、[#15](https://github.com/hutong236/OpsPulse_monitor/issues/15) | 真实AM Webhook、持久raw、代次/去重、列表详情、异常隔离 |
| S3 | [#16](https://github.com/hutong236/OpsPulse_monitor/issues/16)、[#17](https://github.com/hutong236/OpsPulse_monitor/issues/17) | 规则预览/发布/核验/回滚与历史快照，E2E-01至事件预验收 |
| S4 | [#18](https://github.com/hutong236/OpsPulse_monitor/issues/18)、[#19](https://github.com/hutong236/OpsPulse_monitor/issues/19) | 认领关闭、固定聚合、源残留、人工登记；通知意图持久接口 |
| S5 | [#20](https://github.com/hutong236/OpsPulse_monitor/issues/20)、[#21](https://github.com/hutong236/OpsPulse_monitor/issues/21) | 默认渠道、站内、升级/静默、E2E-01全链，人工联验 |
| S6 | [#22](https://github.com/hutong236/OpsPulse_monitor/issues/22)、[#23](https://github.com/hutong236/OpsPulse_monitor/issues/23)、[#24](https://github.com/hutong236/OpsPulse_monitor/issues/24)、[#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 工作台、报表、拓扑P0、41 P0及前置P1实际验收 |
| S7 | [#26](https://github.com/hutong236/OpsPulse_monitor/issues/26)、[#27](https://github.com/hutong236/OpsPulse_monitor/issues/27)、[#28](https://github.com/hutong236/OpsPulse_monitor/issues/28)、[#29](https://github.com/hutong236/OpsPulse_monitor/issues/29)、[#30](https://github.com/hutong236/OpsPulse_monitor/issues/30)、[#31](https://github.com/hutong236/OpsPulse_monitor/issues/31) | 维护、分组、报表、规则/拓扑/路由增强、完整审计日志 |
| S8 | [#32](https://github.com/hutong236/OpsPulse_monitor/issues/32)、[#33](https://github.com/hutong236/OpsPulse_monitor/issues/33)、[#34](https://github.com/hutong236/OpsPulse_monitor/issues/34)、[#75](https://github.com/hutong236/OpsPulse_monitor/issues/75)（S8-04 DD-05 实现）、[#76](https://github.com/hutong236/OpsPulse_monitor/issues/76)（S8-05 DD-07 Operator 适配器） | 系统配置、P2、DD-05/DD-07 批准语义实现、容量安全灾备及生产评审 |
| S9 | [#82](https://github.com/hutong236/OpsPulse_monitor/issues/82)（S9-01 界面基线对齐，主FR数量0） | 前端令牌/布局/交互契约落实：侧栏布局、确认弹窗、分页、URL回写、时间时区、抽屉与向导化；不占FR，不以设计代替验收 |

~~~mermaid
flowchart TD
  G["#7 真实用户 / 决策"]
  A["S0 #8-11 工程基础"] --> B["S1 #12-13 资源接入"]
  B --> C["S2 #14-15 事件化"]
  C --> D["S3 #16-17 规则发布"]
  D --> E["S4 #18-19 告警处置"]
  E --> F["S5 #20-21 通知"]
  F --> H["S6 #22-24 工作台/报表/拓扑"]
  H --> M["#25 MVP验收"]
  G --> M
  M --> N["S7 #26-31 增强"]
  N --> P["S8 #32-33 配置/P2"]
  P --> Q["#34 发布评审"]
  G --> Q
  M --> R["S9 #82 界面基线对齐"]
~~~

图为阶段关键链，实际依赖以Issue及BACKLOG为准；#24可在其S4/S1依赖完成后与S5/S6其他任务并行准备，仍在S6主验收。

## 3. DoR / DoD

直接依赖表示前置切片的代码、接口及阶段测试已合并并可供联调，不要求前置Issue的所有跨阶段联验均已关闭。例如 #14 接收切片可供 #15 实现，#14 在联合验收完成前保持open；#16/#17、#19/#20/#24 同理。后置Issue代码可合并以提供验收证据，不得提前关闭；阶段验收 #25 前所有主FR需真实通过。这样避免“前置Issue等待后置联验、后置Issue等待前置关闭”的流程死锁。

Ready：设计/规划合并；Issue Plan完成、相关ADR已批准或明确不依赖、依赖交付满足、测试数据/环境可用；责任人及估算由团队安排。Done：所有该Issue主FR真实通过（阶段性契约明确后续联验，最终不可漏），迁移/接口/前端一致，CI、异常、安全、回退及文档证据完整，评审合并；不以设计/原型/Mock代替真实验收。未通过门槛保持open，不虚填工时和完成率。

## 4. 风险与控制

| 风险 | 控制 |
|---|---|
| 未批准业务规则 | #7，逐项ADR；对应实现及验收阻塞 |
| 真实Prom/AM/配置适配器不可用 | #12/#14/#17真实沙箱，UNKNOWN阻断写入 |
| 数据权限/并发错误 | #10/#15/#18/#19，复合FK与真实DB测试 |
| 真实渠道供应商未确定 | #20/#21 mock/批准沙箱，不宣称生产外发 |
| 流量与存储规模未知 | #34实测，4C8G40G非容量承诺 |
| 真实用户未参与 | #7现场匿名任务，不把17项浏览器CI当满意度 |
| 生产合规/DR未批准 | #34真实恢复、安全与网络评审，禁止自动生产部署 |

## 5. 首个可执行任务

建议从 [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8) S0-01 开始（在规划评审合并之后）。先独立Issue Plan、S0版本/许可证及技术ADR、确认本地/CI依赖环境；再建立最小后端与DB启动链。下一项 [#9](https://github.com/hutong236/OpsPulse_monitor/issues/9)、[#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)、[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11)。不直接同时实施S1–S8。