# OpsPulse Monitor

统一监控告警平台（V1.0），基于 Prometheus 与 Alertmanager 的企业内网监控管理平面。

> S0–S7 的候选实现已合入 main（截至 779196d），处于阶段验收之前：#7、#25 门槛未过，S8 未开始。工程进度、审批与验收限制见[项目状态](docs/PROJECT_STATUS.md)。HTML 原型独立于正式应用。

## 核心链路

```mermaid
flowchart LR
  E[Exporter / SD] --> P[Prometheus]
  P --> A[Alertmanager]
  A --> O[OpsPulse Monitor]
  O --> N[通知与升级]
  O --> H[认领 / 恢复 / 关闭]
  H --> R[报表复盘]
  O -->|配置发布| P
```

Prometheus 负责采集与规则评估，Alertmanager 负责原生告警分组、抑制、沉默；平台负责纳管、配置、事件化、通知及运维闭环。自动告警仅通过 AM Webhook 接入。

## 文档导航

| 文档 | 说明 |
|---|---|
| [产品需求 PRD V1.0](docs/PRD-统一监控告警平台-V1.0.md) | 产品范围、业务规则、非功能与验收 |
| [功能需求 V1.0](docs/功能需求-统一监控告警平台-V1.0.md) | FR 编号、权限、功能细节、Sprint 切片 |
| [系统设计 V1.0](docs/系统设计-统一监控告警平台-V1.0.md) | 架构、数据模型、接口、事件引擎、可靠性、安全与待评审决策 |
| [用户旅程与需求符合性评审](docs/用户旅程与需求符合性评审-V1.0.md) | 原始12条旅程、63项追溯与12类缺口（历史评审） |
| [用户旅程整改与复核](docs/用户旅程整改与复核-V1.0.md) | 12类缺口修订证据、纸面回归、FR/Sprint一致性检查 |
| [可交互用户旅程原型](prototype/README.md) | 五类角色、12条旅程、本地模拟与验证记录（非生产实现） |
| [用户体验验证计划](prototype/uat/用户体验验证计划.md) | 真实用户任务、判分、记录器与代理复核；真实用户待执行 |
| [系统详细设计](docs/design/README.md) | 8个技术模块、API/数据模型、63项追溯与测试验收（候选） |

建议按 PRD → 功能需求 → 系统设计 → 用户旅程评审与整改复核的顺序阅读。当前三份核心文档已形成一致性修订候选；业务决策、候选技术选型及真实用户验收尚待确认。

## 技术方向

- 前端：Vue 3 SPA。
- 后端：Python + FastAPI（REST /api/v1）。
- 监控底座：Prometheus + Alertmanager。
- 建议评审：PostgreSQL、独立持久化任务 Worker、同域 Session、Compose 开发环境。

## 开发状态

main 已合入 S0 工程骨架、身份与权限，S1 Prometheus 与资源监控，S2 Alertmanager 收件与告警事件化，S3 规则草稿、配置发布、核验和回滚，S4 的告警处置、聚合、源残留和人工登记（[#45](https://github.com/hutong236/OpsPulse_monitor/pull/45)、[#46](https://github.com/hutong236/OpsPulse_monitor/pull/46)、[#47](https://github.com/hutong236/OpsPulse_monitor/pull/47)），S5 通知任务、本人消息中心与升级/静默验证（[#48](https://github.com/hutong236/OpsPulse_monitor/pull/48)、[#49](https://github.com/hutong236/OpsPulse_monitor/pull/49)），S6 工作台、报表统计与应用拓扑（[#50](https://github.com/hutong236/OpsPulse_monitor/pull/50)、[#51](https://github.com/hutong236/OpsPulse_monitor/pull/51)、[#52](https://github.com/hutong236/OpsPulse_monitor/pull/52)），以及 S7 维护窗口、资源分组与报表、增强规则、拓扑分析、通知路由和审计增强（[#54](https://github.com/hutong236/OpsPulse_monitor/pull/54)、[#55](https://github.com/hutong236/OpsPulse_monitor/pull/55)、[#56](https://github.com/hutong236/OpsPulse_monitor/pull/56)、[#58](https://github.com/hutong236/OpsPulse_monitor/pull/58)、[#60](https://github.com/hutong236/OpsPulse_monitor/pull/60)、[#62](https://github.com/hutong236/OpsPulse_monitor/pull/62)），以及 S8 的系统配置、低健康引导与恢复/原因复盘（[#65](https://github.com/hutong236/OpsPulse_monitor/pull/65)）。以上均为阶段交付：对应 Issue 保持开放，最终验收挂 #7 与 #25。工程 CI 与原型 CI 分开。真实通知、生产部署和最终验收仍待完成。运行方式见 [DEVELOPMENT.md](DEVELOPMENT.md)。

原型可下载 prototype/index.html 后直接在浏览器打开。详细设计文档已在当前 main；真实用户 UAT 和正式需求冻结仍未完成。FR-TECH-01 与 FR-TECH-02 都不能因骨架存在而视为验收通过。


## 研发实施入口

| 文件 | 内容 |
|---|---|
| [AGENTS.md](AGENTS.md) | 开发代理工作约束与Issue实施规范 |
| [DEVELOPMENT.md](DEVELOPMENT.md) | 当前可执行原型及生产工程规划 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 分支、提交、评审与验收规范 |
| [BACKLOG.md](BACKLOG.md) | 28个实际Issue与依赖 |
| [实施计划](docs/PLAN.md) | S0～S8及阶段门槛 |
| [需求到Issue追溯](docs/ISSUE_MAP.md) | 63项FR唯一映射 |
| [ADR登记](docs/adr/README.md) | 20项业务与技术候选决策及独立ADR文件 |

[研发 Issues](https://github.com/hutong236/OpsPulse_monitor/issues)；S8 剩余任务仅 [#34 S8-03](https://github.com/hutong236/OpsPulse_monitor/issues/34)（#26–#33 候选均已交付合入 main；Phase 1 并行基线已交付合入 main（b69c0b4）——合成容量基准/运维手册候选骨架/部署 ADR 草案；正式生产发布评审待供应商/合规审批与真实渠道/网络、五角色 UAT 及批准决定实现待办——DD-05 已实现合入 #75、DD-07 Operator 适配器已实现合入 #76，余 digest 钉扎与许可证评审（ADR 20 项中 18 项 Accepted，ADR 登记 §9–§12））。详细设计与实施规划已合入 main，真实用户体验及审批仍未完成。
