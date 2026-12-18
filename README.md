# OpsPulse Monitor

统一监控告警平台（V1.0），基于 Prometheus 与 Alertmanager 的企业内网监控管理平面。

> 当前阶段：详细设计与工程实施规划评审。仓库尚未包含生产应用实现或部署脚本；新增独立用户旅程 HTML 原型及模型自检。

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

仓库同时包含 HTML 原型、S0 工程骨架与身份 RBAC、S1 的 Prometheus 接入和资源监控、S2 的 Alertmanager 纳管与 Webhook v4 原始收件、告警身份/代次事件化，以及 S3 的规则草稿。后端提供 FastAPI、真实 PostgreSQL/Alembic、服务端会话、CSRF、五角色授权、集群登记、目标映射、受控文件发布、资源 CRUD、模板指标查询、健康投影、Alertmanager 绑定、token 轮换、提交后才返回的 202、raw 水位事件化，以及不可变规则版本、阈值模板和只读预览。前端提供可构建的 Vue 3 SPA、真实登录页、接入页、资源监控页、告警列表与详情、规则编辑页、顶栏刷新和由 OpenAPI 生成的类型。它不包含规则发布/回滚、认领关闭、最小聚合、真实通知、工作台或生产部署，也没有本地身份切换。生产工程 CI 在 `.github/workflows/engineering.yml`，与原型 CI 分开；CI 通过不是生产验收。DD-04 已由仓库所有者于 2026-12-18 批准，其余 19 项 ADR 仍为 Proposed。Issue #12、#13、#14、#15 与 #16 保持打开。本地命令见 [DEVELOPMENT.md](DEVELOPMENT.md)。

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
| [ADR登记](docs/adr/README.md) | 20项业务与技术候选决策 |

[研发 Issues](https://github.com/hutong236/OpsPulse_monitor/issues)；首个工程任务 [#8 S0-01](https://github.com/hutong236/OpsPulse_monitor/issues/8)。详细设计与实施规划均需评审合并后启动正式研发，真实用户体验及审批仍未完成。
