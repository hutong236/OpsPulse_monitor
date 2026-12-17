# Issue #13 实施计划：资源监控、指标查询和健康投影基础

主交付 FR：FR-GLOBAL-02、FR-GLOBAL-05、FR-RES-01、FR-RES-02、FR-RES-03、FR-RES-04。
Issue：[#13](https://github.com/hutong236/OpsPulse_monitor/issues/13)。
基线：`main` @ `88ac9f6d124418a4967bf552e39e910c0a688dda`（`feat(integration): implement Prometheus integration, target mapping and minimal config publish`）。
任务示例分支名是 `feat/issue-13-resource-monitoring`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-316a`，因此实际分支是 `hutong236-sohu-com/issue-13-resource-monitoring-316a`。PR 指向 `main`，正文只使用 `Refs #13`。

本文在编码前落盘。业务语义以 PRD §5.4.1、FRS 与设计 01/02/03/06 为准。D04 与其余 ADR 保持 **Proposed**。不关闭 Issue #13，不把上述 FR 标成已验收。

## 1. 目标

在已合并的 S1-01 Prometheus 接入之上，交付资源对象、与已有目标映射的关联、受控模板指标查询、健康投影和资源监控页。刷新失败保留最后成功值。`up=0`、空样本和陈旧样本不能被判成正常。查询继续走 S1-01 的 HTTPS 白名单、CIDR 和证书校验，不接受调用方拼出来的 PromQL。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| FR-RES-01 | 资源列表：名称、IP、类型、负责人、分页 |
| FR-RES-02 | CPU、内存和运行状态来自同一健康投影与模板查询 |
| FR-RES-03 | 关键词在名称、IP、类型、负责人之间 OR |
| FR-RES-04 | 状态筛选与搜索、环境条件 AND |
| FR-GLOBAL-05 | 只允许 cpu / memory / up 模板的 instant 与 range |
| FR-GLOBAL-02 | 顶栏手动刷新和可配置自动间隔；失败留横幅和最近成功时间 |
| E2E-09 阶段 | 已发布目标关联资源后，模板查询与真实 Prometheus 同时间点的样本一致 |
| E2E-07 阶段 | 列表和刷新读写同一投影，不实现工作台卡片 |
| FR-RES-05 / S6 工作台 | 非目标。主 Issue 仍是 #27 / #22 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。`BACKLOG.md` 写明自己是创建时快照，本计划不改那一列状态。

## 3. 范围

- Alembic `0004_resources`：`resources`、`resource_targets`、`resource_health`。给 `prom_targets` 增加 `(scope_id, id)` 唯一约束，以便复合外键挡住跨域目标。
- `backend/app/domains/resource/`：模板、预算、投影状态机、查询、仓储、服务。领域层不导入 HTTP 框架。
- `backend/app/api/v1/resources.py` 与 OpenAPI、生成的 TS 类型。
- `frontend/src/domains/resources/ResourcesView.vue`、`frontend/src/components/GlobalRefresh.vue`。
- 后端 pytest 与前端 Vitest。真实 Prometheus 复用 `deploy/prometheus/SHA256SUMS`，仓库根用 `Path(__file__).resolve().parents[2]`。
- `README.md`、`DEVELOPMENT.md`。

## 4. 非目标

不做资源分组、工作台、拓扑、告警事件表、规则编辑、Alertmanager。不把活动告警证据接成真实事件，只留 jsonb 挂点。不引入 Redis、Kafka、自建 TSDB、新的 Python 依赖。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不把 ADR 改成 Accepted。不部署生产，不合并 `main`，不关闭 Issue。

## 5. 依赖与未决项

S0-01～S0-04 与 S1-01（#12）已在基线中。本迁移从 `0003_prometheus_integration` expand，不改 `0001`～`0003` 的已有列。

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| D01 / DD-01 | 继续 PostgreSQL 16 + SQLAlchemy/Alembic | Proposed |
| D04 | 健康优先级按 PRD §5.4.1 实现为可回退投影 | Proposed |
| DD-02 | 成对 `(permission, scope)`，读 `resource.read`，写 `resource.manage` | Proposed |
| DD-07 | 查询地址复用 S1-01 白名单，不新增发布适配器 | Proposed |
| DD-08 | 错误体、428/409、机器 OpenAPI | Proposed |
| DD-09 | 继续现有 Vue 页面，不新增组件库或 ECharts | Proposed |
| DD-10 | 测试在本机或 CI 的 PostgreSQL 16 上跑 | Proposed |

文档冲突及处理：

- 设计 01 的 `resource_targets` 直接保存 job/instance。S1-01 已经有 `prom_targets`。本分支的 `resource_targets.target_id` 指向未删除的 `prom_targets`，job/instance 从该行复制，避免两套目标各写各的。
- 设计 02 的指标点记成二元数组。响应使用 `{timestamp, value}`，避免 OpenAPI 把混合数组收成无类型列表。字段仍是资源、指标、单位、序列、观察时间、新鲜度和 `last_good`。
- 设计 03 的告警证据要等 S2/S4 的事件表。本分支只读 `resource_health.active_source_evidence`。空数组表示没有活动证据。测试可以写入合成证据，API 不接受客户端提交证据。
- 全局刷新在 S1 只重拉资源投影。工作台和其他模块仍是占位，不假装已经一起刷新。
- 阈值 80/90、查询窗口 1 小时、步长至少 15 秒、最多 241 个点（`query_range` 闭区间，`3600s/15s` 为 241），最多 8 条序列、查询并发 4、超时 5 秒，都是本分支的候选预算，不是新的已批准 ADR。

## 6. 数据模型与迁移

`0004_resources` 只新增表、检查、索引和一条 `prom_targets` 唯一约束。

| 表 | 作用 | 关键约束 |
|---|---|---|
| resources | 资源 | `U(scope_id, id)`；`ip` 可空 inet；`owner_id` 可空且引用 `users`；软删 `deleted_at`；`I(scope_id, deleted_at, name)` |
| resource_targets | 关联 S1-01 目标 | 复合 FK 到资源和 `prom_targets(scope_id, id)`；部分唯一 `target_id`、`(prom_id, job, instance)`，均只覆盖 `deleted_at IS NULL` |
| resource_health | 投影 | `resource_id` 主键；状态 `NORMAL/WARNING/CRITICAL/UNKNOWN`；新鲜度 `FRESH/STALE/MISSING`；`last_good_metrics` 对象；`active_source_evidence` 数组；`projection_version` 为调度令牌；`applied_version` 为已提交令牌，且 `applied_version <= projection_version` |

创建资源时在同一事务插入投影行：`UNKNOWN`、`MISSING`、版本 1、`applied_version` 0、空 `last_good`、空证据。

`downgrade` 先删这三张表，再删 `uq_prom_targets_scope_id`。身份表和 Prometheus 接入表保留。

回退：把代码退回不含资源路由的修订，并 `alembic downgrade 0003_prometheus_integration`。这一步会丢掉资源行和投影，不丢掉集群、目标和身份。应用回退就是停止 API 进程。

## 7. API 契约

相对 `/api/v1`。列表响应带 `items,total,page,page_size,as_of,business_timezone`。

| 方法及路径 | 权限 | 成功 | 失败 |
|---|---|---|---|
| GET /resources | resource.read | 200 分页 | 显式越权 scope 403；无授权 403 |
| POST /resources | resource.manage | 201 | 跨域目标 422 `CROSS_SCOPE_ASSOCIATION`；目标已被占用 409 `MAPPING_CONFLICT` |
| GET /resources/{id} | resource.read | 200 | 不可见 404 |
| PATCH /resources/{id} | resource.manage | 200 | 缺 If-Match 428；版本不符 409；活动证据 不用于编辑 |
| DELETE /resources/{id} | resource.manage | 204 软删 | 证据里仍有 `source_state=ACTIVE` 时 409 `ACTIVE_REFERENCE` |
| GET /resources/{id}/metrics | resource.read | 200 MetricSeries | 非模板 422 `TEMPLATE_REJECTED`；超预算 422 `QUERY_BUDGET`；地址被拒 422 `ENDPOINT_REJECTED` |
| POST /resources/{id}/refresh | resource.read | 200 资源 | 同上；上游失败仍 200，投影标失败并保留 `last_good` |
| POST /resources/refresh | resource.read | 200 `{items,failures}` | 超过 20 个 id 为 422 `QUERY_BUDGET` |

写资源记入 `audit_logs`，与业务变更同一事务。拒绝记独立事务，不写对象 id。刷新成功或失败也在提交投影的事务里留一条 `resource.refresh`。

资源体包含 `health.status`、`health.observed_at`、`health.metrics_observed_at`、`health.freshness`、`health.reason`、`health.metrics`、`health.last_good_metrics`、`health.refresh_error_code`、`health.active_source_evidence`、`health.projection_version`。

## 8. PromQL 模板、预算、跨域与 SSRF

只接受指标名 `cpu`、`memory`、`up`。表达式由服务端生成：

- `up{job="…",instance="…"}`
- CPU：`100 * (1 - avg by(job, instance)(rate(node_cpu_seconds_total{mode="idle",job="…",instance="…"}[5m])))`
- 内存：`100 * (1 - (node_memory_MemAvailable_bytes{job="…",instance="…"} / node_memory_MemTotal_bytes{job="…",instance="…"}))`

标签值做 PromQL 字符串转义。job/instance 只来自该资源未删除的目标行。返回序列若 job/instance 与目标不一致，丢弃。调用方多传的 `expr` 不参与请求。

预算：

- instant 不接受 start/end/step。
- range 要求 `end > start`，跨度不超过 3600 秒，步长至少 15 秒，闭区间点数不超过 241，序列不超过 8。`3600s/15s` 是 241 个点，仍在预算内。
- 单次批量刷新最多 20 个资源。
- 进程内查询并发默认 4，拿不到名额返回 `QUERY_BUDGET`，且在调度新投影之前拒绝，避免占住令牌却不提交。
- 查询超时使用 `OPSPULSE_PROM_QUERY_TIMEOUT_SECONDS`，默认 5 秒。

每次查询先用 S1-01 的 `authorize_endpoint` 复核集群 `query_endpoint`。非 https、不在白名单、不在 CIDR、环回、链路本地、metadata、DNS 未通过，都在拨号前拒绝。连接仍钉在已校验地址上，不跟随重定向，不继承代理环境变量。拨号发生在数据库事务之外。

## 9. 健康投影

优先级与 PRD §5.4.1 一致：严重、预警、未知、正常。

- 严重：证据中 P1/P2 且 `source_state=ACTIVE`（人工还要求生命周期是 FIRING 或 PROCESSING；自动事件即使生命周期是 CLOSED 也算），或新鲜 CPU/内存 ≥ 90。
- 预警：未达到严重，且存在符合同样规则的 P3/P4，或新鲜 CPU/内存 ≥ 80。
- 未知：没有更高证据，且没有启用的关键目标、关键目标 `up=0`、缺样本、样本早于 2 个 scrape 周期，或刷新失败。
- 正常：每个启用的关键目标都有新鲜的 `up=1`、新鲜有限的 CPU 和内存，且没有上述异常。

陈旧样本只出现在 `metrics` 里，不写进 `last_good_metrics`，也不单独触发阈值。`last_good_metrics` 只在新鲜且有限的成功样本上更新。刷新失败把状态从正常改为未知（除非更高的活动证据），保留原来的 `last_good_metrics`，并写 `refresh_error_code`。

并发：短事务 `SELECT … FOR UPDATE` 后把 `projection_version` 加 1，得到本次令牌。查询结束后仅当 `projection_version` 仍是该令牌且 `applied_version` 还不是该令牌时提交，并把 `applied_version` 设为该令牌。旧令牌和新令牌的第二次提交都匹配 0 行，不能覆盖新状态。

停用资源不查询 Prometheus，投影为未知，保留 `last_good`。删除是软删，并软删关联行。

## 10. 前端

`/resources` 改为已交付页面。搜索框对名称、IP、类型、负责人做后端 OR；状态下拉与环境条件由后端 AND。默认按状态严重度、名称、id 排序，每页默认 20、最大 100。未知、陈旧、无样本和刷新失败后的最后成功值用文字标出，缺失不用 0。

顶栏在已登录时显示「刷新数据」和自动间隔（关闭 / 15 / 30 / 60 秒）。进行中按钮禁用。请求用 AbortController 取消上一次。失败写 `role="alert"` 横幅，列表保留上一次成功行和成功时间。

`/alerts` 等其余模块继续占位。资源分组页不交付。

## 11. 测试与验收矩阵

| 用例 | 证明 |
|---|---|
| 模板状态机单测 | 空、陈旧、`up=0` 不是正常；新鲜超阈才升级；人工恢复证据不计；自动关闭仍活动计严重 |
| 真实 PostgreSQL | 迁移升级/降级、CRUD、搜索 OR + 状态 AND、分页排序、跨 scope 404/403 |
| 脚本化探针 | 跨域序列被丢弃、PromQL 模板外输入 422、预算 422、白名单外地址不拨号、失败保留 `last_good`、并发 CAS 不回退 |
| 真实 Prometheus + node_exporter | 仓库根 `parents[2]` 读取 SHA256；`up` 与内存在样本时间点与直接查询一致；刷新后的列表状态来自这次投影 |
| Vitest | 列表筛选展示、陈旧/未知/`last_good`、全局刷新 loading、失败保留、自动间隔 |
| `make ci-backend`、`make ci-frontend` | 退出码 0。迁移循环的 head 改为 `0004_resources` |

不使用 `|| true`，不跳过失败用例，不放宽已有断言。`/resources` 从占位改为已交付后，原先「未交付模块」断言改到仍占位的 `/alerts`。

## 12. 风险与回退

- 查询预算和 SSRF 若被放宽，会变成任意 PromQL 或内网探测。回退是拒绝非模板、并在拨号前复用白名单。
- 投影 CAS 若漏掉 `applied_version`，同一令牌会写两次。回退是停用刷新路由；已有行仍可由列表读出。
- 真实 scrape 依赖 `ip`、出站下载和官方 SHA256。校验失败就让测试失败，不改成假查询。
- 关闭页面上的自动刷新只停定时器，不改数据库里的投影。

## 13. 执行记录

本地在 PostgreSQL 16.16 上执行，退出码均为 0：

- `python scripts/ci_migrate_cycle.py`：`migrate cycle ok`。空库 `upgrade head` → `downgrade base` → `upgrade head` → `upgrade head`，head 为 `0004_resources`。
- `make ci-backend`：ruff 通过，`pytest -v` 85 passed。其中包含迁移往返、搜索 OR 与状态 AND、分页、`up=0` / 空样本 / 陈旧样本不是正常、刷新失败保留 `last_good`、查询预算、模板外 PromQL、跨 scope 404/403、投影 CAS、并发名额，以及真实 Prometheus 2.55.1 + node_exporter 1.8.2 的样本时间点一致。
- `make ci-frontend`：`vue-tsc`、eslint、OpenAPI 类型检查、Vitest 67 passed、`vite build` 与 dist 门禁通过。

GitHub Actions 的 `Engineering CI` 地址写在 PR 正文，不另起一次只为贴链接的提交。没有合并 `main`，没有关闭 Issue #13。20 项 ADR 仍是 Proposed。
