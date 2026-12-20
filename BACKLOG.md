# BACKLOG.md — 研发任务清单

当前分支、联调与验收状态见[项目状态](docs/PROJECT_STATUS.md)。

> 候选实施计划，详细设计 PR #6 @ 90fbfab03cdbea5d312f4b41a010ae845879935b；规划时 main 为 f6329d7142ce8724443978d207f96bc53a4453dd。实际 Issue 创建日期 2026-12-17。真实用户测试、业务确认及生产审批未完成。

GitHub Issues 为状态权威，本文是创建时静态快照；全部28项open，均未宣称完成。编号与依赖来自实际GitHub Issue。未指定负责人、工期、milestone；Sprint通过稳定标题与本表表达。优先级为需求本身（治理/基建/验收无独立FR）。

| 任务 | Issue | 阶段 | 主FR数量 | 直接依赖 | 状态（创建时） |
|---|---|---|---:|---|---|
| G-01 真实用户体验与业务/技术决策确认 | [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) | 治理 | 0 | — | 待实施 |
| S0-01 后端工程骨架与本地开发环境 | [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8) | S0 | 1 | — | 已合入 main |
| S0-02 Vue SPA 工程骨架与类型契约 | [#9](https://github.com/hutong236/OpsPulse_monitor/issues/9) | S0 | 1 | [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8) | 已合入 main |
| S0-03 身份、会话、RBAC 与业务范围 | [#10](https://github.com/hutong236/OpsPulse_monitor/issues/10) | S0 | 1 | [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8)、[#9](https://github.com/hutong236/OpsPulse_monitor/issues/9) | 已合入 main |
| S0-04 工程 CI、依赖与真实数据库测试基建 | [#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) | S0 | 0 | [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8)、[#9](https://github.com/hutong236/OpsPulse_monitor/issues/9) | 已合入 main |
| S1-01 Prometheus 接入、目标映射与最小配置发布 | [#12](https://github.com/hutong236/OpsPulse_monitor/issues/12) | S1 | 1 | [#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)、[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) | 已合入 main |
| S1-02 资源监控、指标查询和健康投影基础 | [#13](https://github.com/hutong236/OpsPulse_monitor/issues/13) | S1 | 6 | [#12](https://github.com/hutong236/OpsPulse_monitor/issues/12) | 已合入 main |
| S2-01 Alertmanager 纳管与持久化 Webhook Inbox | [#14](https://github.com/hutong236/OpsPulse_monitor/issues/14) | S2 | 2 | [#12](https://github.com/hutong236/OpsPulse_monitor/issues/12)、[#13](https://github.com/hutong236/OpsPulse_monitor/issues/13) | 已合入 main |
| S2-02 告警身份、代次、事件化与详情 | [#15](https://github.com/hutong236/OpsPulse_monitor/issues/15) | S2 | 4 | [#14](https://github.com/hutong236/OpsPulse_monitor/issues/14) | 已合入 main |
| S3-01 规则草稿、阈值模板与预览校验 | [#16](https://github.com/hutong236/OpsPulse_monitor/issues/16) | S3 | 4 | [#15](https://github.com/hutong236/OpsPulse_monitor/issues/15) | 已合入 main |
| S3-02 配置发布、逐集群核验、回滚与版本快照 | [#17](https://github.com/hutong236/OpsPulse_monitor/issues/17) | S3 | 1 | [#16](https://github.com/hutong236/OpsPulse_monitor/issues/16)、[#12](https://github.com/hutong236/OpsPulse_monitor/issues/12) | 已合入 main |
| S4-01 告警处置、聚合、认领与源残留 | [#18](https://github.com/hutong236/OpsPulse_monitor/issues/18) | S4 | 7 | [#17](https://github.com/hutong236/OpsPulse_monitor/issues/17) | 已合入 main |
| S4-02 人工告警与资源/节点关联 | [#19](https://github.com/hutong236/OpsPulse_monitor/issues/19) | S4 | 1 | [#18](https://github.com/hutong236/OpsPulse_monitor/issues/18) | 已合入 main |
| S5-01 通知渠道、默认值班组、发送任务与站内消息 | [#20](https://github.com/hutong236/OpsPulse_monitor/issues/20) | S5 | 2 | [#18](https://github.com/hutong236/OpsPulse_monitor/issues/18)、[#19](https://github.com/hutong236/OpsPulse_monitor/issues/19) | 已合入 main |
| S5-02 升级调度、通知静默及恢复归档 | [#21](https://github.com/hutong236/OpsPulse_monitor/issues/21) | S5 | 2 | [#20](https://github.com/hutong236/OpsPulse_monitor/issues/20) | 已合入 main |
| S6-01 统一工作台、健康摘要与风险下钻 | [#22](https://github.com/hutong236/OpsPulse_monitor/issues/22) | S6 | 7 | [#21](https://github.com/hutong236/OpsPulse_monitor/issues/21)、[#13](https://github.com/hutong236/OpsPulse_monitor/issues/13) | 已合入 main |
| S6-02 报表统计、原始投递对账与授权下钻 | [#23](https://github.com/hutong236/OpsPulse_monitor/issues/23) | S6 | 3 | [#21](https://github.com/hutong236/OpsPulse_monitor/issues/21) | 已合入 main |
| S6-03 应用拓扑 CRUD、状态高亮与节点抽屉 | [#24](https://github.com/hutong236/OpsPulse_monitor/issues/24) | S6 | 3 | [#19](https://github.com/hutong236/OpsPulse_monitor/issues/19)、[#13](https://github.com/hutong236/OpsPulse_monitor/issues/13) | 已合入 main |
| S6-04 MVP 集成验收与质量门槛 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | S6 | 0 | [#22](https://github.com/hutong236/OpsPulse_monitor/issues/22)、[#23](https://github.com/hutong236/OpsPulse_monitor/issues/23)、[#24](https://github.com/hutong236/OpsPulse_monitor/issues/24)、[#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) | 待实施 |
| S7-01 AM 维护窗口、逐目标 Silence 与对账 | [#26](https://github.com/hutong236/OpsPulse_monitor/issues/26) | S7 | 1 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S7-02 资源分组与响应、多维报表增强 | [#27](https://github.com/hutong236/OpsPulse_monitor/issues/27) | S7 | 4 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S7-03 增强规则与完整规则变更审计 | [#28](https://github.com/hutong236/OpsPulse_monitor/issues/28) | S7 | 2 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S7-04 拓扑影响范围、依赖分析与定位建议 | [#29](https://github.com/hutong236/OpsPulse_monitor/issues/29) | S7 | 3 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S7-05 业务级通知路由与策略增强 | [#30](https://github.com/hutong236/OpsPulse_monitor/issues/30) | S7 | 1 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S7-06 完整操作审计与平台运行日志 | [#31](https://github.com/hutong236/OpsPulse_monitor/issues/31) | S7 | 2 | [#25](https://github.com/hutong236/OpsPulse_monitor/issues/25) | 已合入 main |
| S8-01 系统配置、低健康引导与恢复/原因复盘 | [#32](https://github.com/hutong236/OpsPulse_monitor/issues/32) | S8 | 3 | [#27](https://github.com/hutong236/OpsPulse_monitor/issues/27)、[#31](https://github.com/hutong236/OpsPulse_monitor/issues/31) | 已合入 main |
| S8-02 飞书通知渠道插件 | [#33](https://github.com/hutong236/OpsPulse_monitor/issues/33) | S8 | 1 | [#30](https://github.com/hutong236/OpsPulse_monitor/issues/30) | 已合入 main |
| S8-03 容量、安全、灾备与生产发布评审 | [#34](https://github.com/hutong236/OpsPulse_monitor/issues/34) | S8 | 0 | [#26](https://github.com/hutong236/OpsPulse_monitor/issues/26)、[#27](https://github.com/hutong236/OpsPulse_monitor/issues/27)、[#28](https://github.com/hutong236/OpsPulse_monitor/issues/28)、[#29](https://github.com/hutong236/OpsPulse_monitor/issues/29)、[#30](https://github.com/hutong236/OpsPulse_monitor/issues/30)、[#31](https://github.com/hutong236/OpsPulse_monitor/issues/31)、[#32](https://github.com/hutong236/OpsPulse_monitor/issues/32)、[#33](https://github.com/hutong236/OpsPulse_monitor/issues/33)、[#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) | Phase 1 已合入；生产评审待批 |
| S8-04 DD-05 默认收件人推断与恢复通知实现 | [#75](https://github.com/hutong236/OpsPulse_monitor/issues/75) | S8 | 2 | [#20](https://github.com/hutong236/OpsPulse_monitor/issues/20)、[#21](https://github.com/hutong236/OpsPulse_monitor/issues/21) | 已合入 main |
| S8-05 DD-07 K8s Operator 配置写入适配器 | [#76](https://github.com/hutong236/OpsPulse_monitor/issues/76) | S8 | 3 | D09 Accepted、[#12](https://github.com/hutong236/OpsPulse_monitor/issues/12)、[#17](https://github.com/hutong236/OpsPulse_monitor/issues/17) | 已合入 main |
| S9-01 前端界面基线对齐（令牌、布局与交互契约） | [#82](https://github.com/hutong236/OpsPulse_monitor/issues/82) | S9 | 0 | [#22](https://github.com/hutong236/OpsPulse_monitor/issues/22)、[#23](https://github.com/hutong236/OpsPulse_monitor/issues/23)、[#24](https://github.com/hutong236/OpsPulse_monitor/issues/24) | 待实施 |

总计31项（含 S8-04/S8-05 生产实现任务与 S9-01 界面整改），63个唯一主FR，41 P0、19 P1、3 P2。S0–S7 与 S8-01/02/04/05 已交付合入 main；S8-03 与治理 #7、#25 终验保持开放。治理、S0 CI、MVP、发布门槛与界面整改不直接占FR；不通过这些任务提高FR完成数。每任务详细范围、非目标、文件、验收、风险见其Issue。只有主FR已实现、验收证据及依赖满足且评审合并，才可关闭。
