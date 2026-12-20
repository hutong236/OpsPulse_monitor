# DEVELOPMENT.md — 开发与联调指南

当前分支、联调与验收状态见[项目状态](docs/PROJECT_STATUS.md)。

> 候选实施计划，详细设计 PR #6 @ 90fbfab03cdbea5d312f4b41a010ae845879935b；规划时 main 为 f6329d7142ce8724443978d207f96bc53a4453dd。实际 Issue 创建日期 2026-12-17。真实用户测试、业务确认及生产审批未完成。

## 当前可执行内容

原型：下载 prototype/index.html 后直接打开，或在 prototype 目录运行 python3 -m http.server 8080。独立任务模式 index.html?participant=1。浏览器回归：

~~~bash
python -m pip install -r prototype/uat/browser/requirements.txt
python -m playwright install chromium
python prototype/uat/browser/test_browser.py -v
~~~

现有CI .github/workflows/prototype-ux.yml，Ubuntu 24.04；历史17/17 Chromium通过，不代表正式应用通过。真实用户记录器仅本地匿名数据，不上传公开仓库。

## 后端骨架（S0-01，不是生产完成）

计划与审查见 [docs/plans/issue-8.md](docs/plans/issue-8.md)。需要 Python 3.12、[uv](https://docs.astral.sh/uv/) 和真实 PostgreSQL 16。本环境验收的是 Ubuntu 软件包 PostgreSQL 16.16。`make dev-db` 使用 `deploy/compose/compose.yaml` 启动数据库；实施环境没有 Docker，因此验收使用本机 PostgreSQL，而不是容器。Compose 镜像为 `postgres:16`，digest 未钉死。

~~~bash
cp .env.example .env
make venv
make migrate
make test
make api
make worker
make openapi-check
~~~

`GET /health/live` 只表示进程存活。`GET /health/ready` 在数据库连不上或 schema 不是唯一 Alembic head 时返回 503。生产默认 `OPSPULSE_EXPOSE_DOCS=false`；`.env.example` 在本地打开文档。配置只读取环境变量，不自动加载 `.env`。`make` 在文件存在时才会 include 它。

回退：`make downgrade` 执行 `alembic downgrade base`。`0004_resources` 会删除资源、目标关联和健康投影，并去掉 `prom_targets(scope_id, id)` 唯一约束；`0003_prometheus_integration` 会删除 Prometheus 集群、映射、检查和配置制品表；`0002_identity_rbac` 会删除身份、会话、审计和幂等表；`0001_platform_schema` 再删除 `platform_schema_meta`。无关表会保留，Alembic 自己的 `alembic_version` 会留下。已经有身份、接入或资源数据时先备份。应用回退就是停止 API 和 Worker 进程。受控目录里的修订文件不随数据库降级自动删除。

直接依赖里的 `psycopg` / `psycopg-binary` 元数据为 LGPL-3.0-only。这还没有许可证或 ADR 批准。若评审拒绝，回退方式是更换驱动并修改 `postgresql+psycopg://` 方案。FastAPI 0.168.1 传递依赖 `opentelemetry-api`，本骨架不配置导出端点。

身份与 RBAC 的计划见 [docs/plans/issue-10.md](docs/plans/issue-10.md)。第一个管理员用 `python -m app.cli.bootstrap_admin` 创建，口令只来自 `OPSPULSE_BOOTSTRAP_PASSWORD` 或 `--password-stdin`，仓库里没有默认口令。本地 HTTP 的 Cookie 名是 `opspulse_session`；`stage`/`prod` 使用 `__Host-opspulse` 且 `Secure`。DD-02 与 DD-06 仍是 Proposed。

Alertmanager 纳管与 Webhook inbox 的计划见 [docs/plans/issue-14.md](docs/plans/issue-14.md)。`deploy/alertmanager/` 提供 `send_resolved: true` 的模板，以及 Alertmanager 0.28.1 的发行包校验值。Webhook 202 只表示 raw 已提交。DD-03 仍是 Proposed。Issue #14 不因 inbox 存在而关闭。

告警事件化的计划见 [docs/plans/issue-15.md](docs/plans/issue-15.md)。`0006_alert_eventization` 在 raw 之上增加身份、事件、成员、时间线和重放账本。Worker 按 `K + startsAt` 推进水位。DD-04 已批准：`created_severity` 不可改，`current_severity` 取活动成员最高级别，同 K 不同级别隔离。历史 expr 在规则版本落地前返回不可用。认领、关闭、聚合和真实通知不在本修订。Issue #15 不因事件列表存在而关闭。

回退事件化：先停止 worker。`alembic downgrade 0005_alertmanager_webhook_inbox` 会删除事件表，并清空 raw 上的 `event_id` / `resource_id`。`receipt_scope_id` 与 `received_at` 保持不变。已经形成的事件历史会丢失，先备份。

规则草稿的计划见 [docs/plans/issue-16.md](docs/plans/issue-16.md)。`0007_rule_drafts` 增加 `rules`、不可变 `rule_versions` 和 `rule_targets`。保存只追加版本，`desired_version_id` 与 `applied_version_id` 保持为空。阈值模式生成 CPU/内存 PromQL；高级 PromQL 需要范围内的 `rule.promql`。预览只读，空样本标 `NO_DATA`。不发布、不 reload。DD-02 与 DD-07 仍是 Proposed。Issue #16 不因草稿页存在而关闭。

回退规则草稿：`alembic downgrade 0006_alert_eventization` 删除这三张表，并去掉 `rule.promql` 权限。已写入的草稿版本会丢失，先备份。事件表和 raw 保留。

规则发布的计划见 [docs/plans/issue-17.md](docs/plans/issue-17.md)。`0008_rule_releases` 增加不可变 `rule_releases`、逐集群 `rule_release_targets` 和 `alert_rule_snapshots`。发布使用开发文件适配器：全量托管规则文件、`promtool check rules`（本机有 promtool 时）、外部 fence 与当前哈希 CAS、`/-/reload` 之后再读 `/api/v1/rules`。`UNKNOWN` 阻断后续发布和回滚，直到对账确认外部状态。回滚新建一条 release，不改历史行。草稿保存仍然不改 `applied_version_id`。DD-07 与 D09 仍是 Proposed，生产适配器留到 Issue #34。Issue #17 不因这套发布存在而关闭。

回退规则发布：`alembic downgrade 0007_rule_drafts` 删除发布表和事件上的规则快照，并把 raw 的规则引用重新约束为空。已经发布的版本指针会丢掉，先备份。受控目录里的规则文件不随降级删除。

Prometheus 接入的计划见 [docs/plans/issue-12.md](docs/plans/issue-12.md)。`deploy/prometheus/` 提供最小 scrape 模板、web TLS 模板，以及 Prometheus 2.55.1 与 node_exporter 1.8.2 的发行包校验值。控制面默认不放行任何地址，必须配置 `OPSPULSE_PROM_ALLOWLIST`、`OPSPULSE_PROM_ALLOW_CIDRS` 和绝对的 `OPSPULSE_PROM_CONFIG_ROOT`。Exporter scrape 在 Prometheus 配置里使用 http；平台访问 Prometheus 只使用 https 并校验证书。DD-07 仍是 Proposed。Issue #12 不因这套最小发布存在而关闭。

资源监控的计划见 [docs/plans/issue-13.md](docs/plans/issue-13.md)。`0004_resources` 在接入表之上增加资源、目标关联和健康投影。指标查询只接受 `cpu`、`memory`、`up` 模板，并沿用同一套地址白名单。`up=0`、空样本和陈旧样本不会被记成正常；刷新失败保留 `last_good_metrics`。查询超时由 `OPSPULSE_PROM_QUERY_TIMEOUT_SECONDS` 控制，默认 5 秒，并发默认 4。D04 仍是 Proposed。Issue #13 不因这套投影存在而关闭。

回退资源部分：`alembic downgrade 0003_prometheus_integration` 会删除 `resources`、`resource_targets`、`resource_health`，并去掉 `prom_targets` 上为复合外键增加的 `(scope_id, id)` 唯一约束。集群、目标和身份数据保留。已经写入的资源行会丢失，先备份。

生产工程 CI 见下文。Alertmanager 本地模板已在 `deploy/alertmanager/`，生产部署尚未交付。Issue #10 不因身份基础存在而关闭。

## S4 告警处置和人工登记

[#18 计划](docs/plans/issue-18.md) 对应迁移 `0009_alert_disposal`。自动告警的直接关闭保留活动源证据。人工登记使用 [#19 计划](docs/plans/issue-19.md) 的 `0010_manual_alerts`。先升级数据库，再部署 API 和前端。节点来自同域的 `topology_nodes`，#24 交付编辑入口前可用合成节点联调。

- 同域 `alert.manual` 和 `alert.read` 用户从顶栏新增告警。关联资源需 `resource.read`，节点需 `topology.read`。通过 `GET /api/v1/alerts/manual/targets` 查询候选项。
- `POST /api/v1/alerts/manual` 必须带 `Idempotency-Key`。同一请求重试复用键，标题、级别或目标改变后另用新键。人工事件不写 raw。恢复用 `POST /api/v1/alerts/{id}/recover` 和当前版本 `If-Match`。仅持久化通知意图。
- 在隔离的 PG16 测试环境中从 backend 执行 `.venv/bin/pytest tests/test_manual_alerts.py tests/test_migrations.py`。测试会重建测试库 schema，严禁连接共享业务库。浏览器用授权测试账号从顶栏登记仅节点事件，检查进入详情、恢复、刷新、关闭及再次刷新后的状态。
- 回退时先禁用登记写入并保留关联历史。有节点或人工事件时迁移会拒绝降级。不要清理历史来强制降级。仅空数据环境可退至 `0009_alert_disposal`。

## S5 通知任务与消息中心联调（#20）

[计划和审查](docs/plans/issue-20.md) 跟踪 FR-NOTIFY-01/02。先在隔离 PG16 运行 `0011_notifications` 迁移，再部署匹配版本的 API、Worker 和前端。真实外发保持关闭。本阶段显式指定测试收件人，禁止扫描或批量重放历史通知意图。DD-05 未批准前不会推断首批收件人。

- 在专用测试库运行 `backend/.venv/bin/pytest backend/tests/test_notifications.py backend/tests/test_migrations.py`。测试创建合成用户、联系人和事件，重建测试 schema，禁止连接业务数据库。
- P3/P4 的站内任务按事件、阶段、收件人、渠道和区间去重。Worker 处理时重新核验资格，消息与任务状态在同一事务提交。使用同域具备 `alert.read` 和 `inbox.read` 的测试身份访问 `/inbox`。核对顶栏未读、本人消息、登录后跳转和事件详情。标记已读还要求同域 `inbox.mark_read`。以同域另一身份复核列表、未读数及已读接口均不泄漏。
- P1/P2 仅验证模拟状态。模拟接受记录为 `SIMULATED`，不代表供应商送达。超时且无法确定是否受理、发送中租约失效均保留 `UNKNOWN`，必须持有同域对账权限并提供证据和原因，不能直接重试。发送尝试和结果追加保存。
- 回退先停消费并禁止新任务写入。已有联系人、渠道、策略或投递历史时保留数据库和兼容读取能力。仅空环境验证降级到 `0010_manual_alerts`，不要为通过降级清除历史。

## S5-02 升级计时和通知静默验证（#21）

[计划](docs/plans/issue-21.md) 对应 FR-NOTIFY-03/04。迁移 `0012_escalation` 依赖 `0011_notifications`。在专用 PG16 测试库中运行 `backend/.venv/bin/pytest backend/tests/test_notification_escalation.py backend/tests/test_migrations.py`。测试会重置测试 schema。

- 在通知策略页配置同域测试窗口。服务端验证 `policy.manage` 和资源范围。创建使用幂等键，修改及停用使用当前版本。该窗口不调用 Alertmanager Silence。
- 仅本地和测试环境可调用 `POST /api/v1/alerts/{event_id}/notification-preview`。操作会保存验证记录，需要 CSRF、事件读取权限与同域策略权限。指定 P1/P2 合成事件，检查认领前后到期阶段、静默降级和关闭终止。验证记录不代表任何消息已发送。
- 不接入真实渠道、不自动重放停机期间的通知。默认收件人、跨窗口追赶与恢复关闭竞态仍待批准。停用预览时保留记录，禁止通过删除历史强制降级。

## S7-03 增强规则与完整规则变更审计（#28）

[计划](docs/plans/issue-28.md) 对应 FR-RULE-05/06。迁移 `0018_compound_rules` 依赖 `0017_notification_routing`，expand-only：`rule_versions` 加 `conditions` JSONB 列并放行 `COMPOUND` 模式（mode/template CHECK 重建）。降级在 `COMPOUND` 行存在时拒绝（历史不可变）。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_rule_compound.py backend/tests/test_rules.py backend/tests/test_migrations.py`。

- COMPOUND 组合条件：`conditions` 2–4 个子句（cpu/memory + 比较符 + 阈值），AND 组合、同资源 join key=instance（`and on(instance)`），多资源子句 or。expr 由模板白名单生成，不可直编；promtool 校验仅在装有 promtool 的下发/CI 环境强制（本地 macOS 无 linux-amd64 二进制，走结构校验降级）。
- FR-RULE-06：审计查询支持 `object_id` 精确与 `action_prefix` 动作族筛选（`GET /api/v1/admin/audit-logs?object_id=&action_prefix=rule.`，ESCAPE 转义）；`rule.create/update` 审计 after/before 含 conditions。动态基线属 V1.1，界面无相关开关。
- 回退：仅无 COMPOUND 历史环境可降级到 `0017_notification_routing`；前端 mode 移除 COMPOUND 选项即回归。

## S7-05 业务级通知路由与策略增强（#30）

[计划](docs/plans/issue-30.md) 对应 FR-NOTIFY-05。迁移 `0017_notification_routing` 依赖 `0016_resource_groups`，expand-only：`notification_policies`（默认策略 scope_id NULL）+ `policy_scope_versions`（不可变版本：数据库 trigger 拒绝 UPDATE/DELETE）+ `notification_jobs.policy_version_id`。部分唯一索引保证每 scope 至多一个启用、默认至多一个启用。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_notification_routing.py backend/tests/test_notifications.py backend/tests/test_migrations.py`。

- 路由解析（`resolve_initial`/`resolve_stage`）：业务 scope 启用策略优先、默认兜底、均无回退内置常量（无策略时行为与未部署一致）。stage_routes 结构与常量同构（initial 按 severity→channels；escalation 按 stage→role→channels），键缺失回退常量。
- 策略生命周期：scoped 草稿（`POST /notification-policies/scoped`，乐观版本号，409 VERSION_CONFLICT）→ validate（渠道 verified/引用角色组完整，实时拦截漂移）→ enable/disable（行锁 + 部分唯一索引兜底，冲突 409 POLICY_CONFLICT）。全部 `policy.manage` 成对；默认策略属全局配置，任一 policy.manage 持有者可管理（审计 scope_id=NULL）；读取 404 掩码与写侧同口径。
- 偏离声明：`POST /notification-policies` 同路径已被 #21 epoch 草稿占用（API 兼容），scoped 创建走 `/scoped` 子路径；oncall-groups 实体与渠道实例模型沿用 #20 交付不重建。
- retry 审计 `policy_version_stale` 标注：任务所用策略版本非当前启用版本时为 true（显式重解语义）；门禁仍限 simulated+test/local，不越 DD-05（外发禁）。
- 回退：仅空数据环境可降级到 `0016_resource_groups`（先斩 active_version 循环 FK，按序删 psv→policies）；路由解析无策略即回退常量，前端移除策略区块即回归。

## S7-02 资源分组与响应、多维报表增强（#27）

[计划](docs/plans/issue-27.md) 对应 FR-DASH-04/FR-RES-05/FR-RPT-04/FR-RPT-05。迁移 `0016_resource_groups` 依赖 `0015_maintenance_windows`，expand-only：`resource_groups` + `resource_group_members`（成员表 scope_id 双写落实复合 FK 同域兜底，设计 01:23）。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_resource_groups_report.py backend/tests/test_migrations.py backend/tests/test_openapi.py`。

- 分组五路由复用 `resource.read/manage` 成对权限：写路径先可见性（404 掩码）后动作（403 + DENIED 审计）。成员必须同域未删除；组内仍有成员时删除返回 409，需先清空。软删组占用组名（契约 U(scope_id,name) 为全表约束），重名重建 409。
- 工作台 `avg_response_seconds`：近 N 自然日首次认领落窗（业务时区日界、[start,end) 半开）、未认领排除、无样本 null；`days` 默认 7、范围 1–31。
- 报表 `group_by` 多维聚合（day/severity/resource/group 组合 ≤3 维）：group 维逐组 `count(DISTINCT 事件)`，重叠分组各行不可跨组相加；
  `group_id/resource_id` 过滤同时作用于事件卡片计数、breakdown 与下钻（同口径同谓词）；raw 家族指标（投递分桶、压缩率）恒为 scope 级口径，不随 group/resource 过滤变化。
- 回退：仅空数据环境可降级到 `0015_maintenance_windows`（有分组历史时迁移拒绝 DROP）；前端移除 `settings-resources` 视图注册即回归占位。

## S8-01 系统配置、低健康引导与恢复/原因复盘（#32）

[计划](docs/plans/issue-32.md) 对应 FR-ADMIN-03/FR-DASH-08/FR-RPT-06。迁移 `0019_system_settings` 依赖 `0018_compound_rules`，expand-only：`system_settings(key,value,updated_by,version)` 单表，降级 DROP（只丢已记录的配置建议值，无业务数据）。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_system_settings.py backend/tests/test_report_recovery.py backend/tests/test_dashboard_summary.py`。

- `GET/PATCH /admin/settings`、`GET /admin/settings/impact` 均为全局 `settings.manage`：未授权 403 并写 DENIED 审计；PATCH 走 If-Match（缺失 428、不匹配 409 附 current_version），写入与审计同事务（before/after 仅两个配置字段）。值 schema 拒绝未知字段：任何密钥形态字段（api_token/credential_ref/password 等）422 且不落库。
- 保留策略（FR-ADMIN-03）：`retention_days` 只记录建议值（`retention.effective=false`、状态 PENDING_APPROVAL），保存不删除任何数据、不派发清理任务；影响预览只读统计未来生效将触及的已关闭事件/raw 数与不受影响的活动事件数。指标过期周期为平台常量（2 个 scrape 周期），设置页只读说明，不提供配置入口（设计 06 §2：不展示假开关）。D10/DD-10 仍 Proposed，保留生效需单独审批。
- 渠道密钥引用脱敏（FR-ADMIN-03）：`channel_secrets[].credential_ref_masked` 仅保留末 4 位，明文不出领域层、不入响应/审计。
- 低健康引导（FR-DASH-08）：阈值 `low_health_threshold` 可配（候选默认 0.8，待 #7 产品确认）；`/dashboard/summary` 返回 `low_health{threshold,triggered}`（健康率严格低于阈值触发，无资源为 null），工作台引导两条快捷链路参数与卡片下钻一致（资源列表 status=CRITICAL、告警列表 FIRING,PROCESSING）。
- 恢复与原因复盘（FR-RPT-06，PRD §5.4.8）：`/reports/alerts` 返回 `recovery{avg_seconds,sample_count}`（窗口内首次恢复事件 `resolved_at−created_at` 均值，未恢复排除，零样本 null）与 `close_reasons[]`（按 `closed_at` 落窗统计，`close_reason IS NULL` 单列 UNKNOWN）。下钻新增 `metric=close_reason&reason=…`（必带合法 reason），与分布同口径同谓词；severity 过滤按 `created_severity` 与卡片一致。
- 回退：空数据环境可降级到 `0018_compound_rules`；前端移除 `settings-system` 视图注册即回归占位；工作台/报表新增响应字段均可空，旧前端忽略。

## S7-01 AM 维护窗口、逐目标 Silence 与对账（#26）

[计划](docs/plans/issue-26.md) 对应 FR-GLOBAL-08。迁移 `0015_maintenance_windows` 依赖 `0014_audit_query_indexes`，expand-only：`maintenance_windows` + `maintenance_silences`。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_maintenance_windows.py backend/tests/test_migrations.py backend/tests/test_rules.py`（含真实 Alertmanager v0.28.1 Silence API；CI 提供沙箱，本机可用 docker `opspulse-am-sandbox`）。

- 五路由均要求 (maintenance.manage, scope) 成对权限：`GET/POST /api/v1/maintenance-windows`、`POST /api/v1/maintenance-windows/preview`、`GET .../{id}`、`POST .../{id}/retry`、`POST .../{id}/end`。创建/重试/结束携带 Idempotency-Key，重试/结束还需 If-Match 当前版本（缺失 428，不匹配 409）。
- preview 哈希绑定资源 matcher 与提交的 AM 目标集合；创建后收窄目标或过期哈希会 422。超时/歧义按唯一管理 comment（`opspulse-maintenance:{window}:{target}`）对账采纳，不盲目重建。结束需各目标 DELETE 并由 AM 确认 expired；自然到期由 Worker 按 AM 实际状态核验，不以平台时钟宣布结束。
- AM 手工 silence 不自动同步。已有/在途事件保留，不保证补齐未投递，未知恢复不伪造。
- end 提交后在 confirm 完成前中断的窗口停在 ENDING：同键重放直接返回当前状态，实际收敛由 Worker 对账的 ENDING 分支补确认，不以平台时钟宣布结束。
- 回退：仅空数据环境可降级到 `0014_audit_query_indexes`（有维护历史时迁移拒绝 DROP）；前端移除 `settings-maintenance` 视图注册即回归占位。
- 幂等重放语义：同窗口同 Idempotency-Key 的 retry/end 已执行过时，重放直接返回当前状态（不因 If-Match 版本差异返回 409）；权限校验先于重放，越权仍为 404。
- 测试前置：维护套件依赖真实 AM v0.28.1 与 loopback 别名（CI Linux 提供 `ip` 工具；本机 macOS 需 docker 沙箱 `opspulse-am-sandbox` 加 `OPSPULSE_MAINTENANCE_AM_EXTERNAL=1` 与非 loopback `OPSPULSE_MAINTENANCE_AM_HOST`），完整套件以 CI 为准。

## S8-02 飞书通知渠道插件（#33）

[计划](docs/plans/issue-33.md) 对应 FR-NOTIFY-06。迁移 `0020_feishu_channel` 依赖 `0019_system_settings`，expand-only：放宽 `channels.kind` 与 `notification_jobs.channel_kind` 枚举（+FEISHU），`notification_jobs.event_id` 可空并加 CHECK（stage='TEST' ⇔ event_id IS NULL）；降级要求无 FEISHU 渠道行与 TEST 任务行。在专用 PG16 测试库运行 `backend/.venv/bin/pytest backend/tests/test_feishu_channel.py backend/tests/test_notifications.py backend/tests/test_migrations.py`。

- `adapters/` 包落地设计 05 §4 的 ChannelAdapter 协议：`validate/send/lookup`；飞书 `classify_feishu` 把供应商响应映射为四类结果（0=ACCEPTED、限流=RETRYABLE 附 retry_after、凭据/参数=PERMANENT、其余含超时=AMBIGUOUS）；`lookup` 无可靠幂等查询一律 AMBIGUOUS（UNKNOWN，禁止盲目重发）。合成环境不触网；真实外发待供应商审批。
- `POST /channels/{kind}/test`（设计 02:133）：channel.manage 全局权限 + Idempotency-Key（同键回放原 202）+ 显式联系人（contacts 按 user_id 解析，须恰一条启用记录）；独立 TEST 任务（stage='TEST'、event_id NULL），不产生真实告警事件；TEST 任务发送成功即回写 `channels.verified_epoch=config_epoch`（E2E-13 预检闭环）；禁用渠道 INVALID_STATE 拒绝（禁用无发送）。
- 渠道引用脱敏（设计 02:51 credential_ref_masked）：`GET/PUT /channels` 响应只回 `****`+末 4 位，审计 changes 仅 kind/enabled/epoch；PUT 收到掩码形态引用时服务层沿用已存原文（防止重新保存覆盖真实 webhook），无已存原文时 422。FEISHU webhook 形态在 schema 与适配器双层校验。
- 默认 ROUTES 不变（P1=企微+短信、P2=企微+邮件、P3/P4=站内）；scoped 策略 `_CHANNELS` 加 FEISHU，启用预检沿用渠道 verified 口径。
- 边界：测试发送仅在合成环境完成（生产 worker 不认领 simulated 任务；verified_epoch 的合成回写与既有 WECOM/SMS/EMAIL 合成语义一致，真实通道 ADR 需重定义 verified 口径）；`classify_feishu` 错误码集为候选，供应商审批阶段须对照飞书官方错误码表复核。
- 回退：空数据环境可降级到 `0019_system_settings`（有 FEISHU/TEST 行时迁移拒绝 DROP）；adapters 包与 test 路由独立可回退；前端移除渠道选项即回归。

## S8-03 Phase 1 并行基线（#34，不是生产验收）

[计划](docs/plans/issue-34.md) 只启动 #34 中不依赖生产审批的并行部分；全量范围（真实测试、安全评审、自监控、PITR 实际演练、生产审批）仍挂 #7 与生产审批。三项交付均为候选草案：

- 合成容量基准：`backend/scripts/capacity_benchmark.py` 按设计 08 §4 候选曲线合成注入（1000 资源/10 万历史事件/稳态 10 firing/s/突发 100/s 60s/20 并发读），实测 API P95、接收 P95、积压排空、DB 增长并输出 JSON 报告。种子走生产服务函数，负载走真实 webhook 通道（Bearer token），排空内联调用 worker 同款 `process_available/deliver`。两阶段执行（`--stop-after history` → 重启 API → `--resume`），避免 DROP schema 后的失效连接池。单元测试 9 例真实 PG16；CI 不跑全量基准，本机合成基线证据在 `docs/acceptance/`，**不得外推为生产容量结论（D10 未批准）**。
- 运维手册骨架：`docs/runbooks/production.md` 覆盖设计 08 §5 章节（安装/配置/启动巡检/升级/故障/回退/恢复对账/责任人）与 §3 恢复演练序列；RPO/RTO 数值留空待批准，含实测记录模板。候选草案，责任人任命待 #7。
- 部署 ADR 草案：[docs/adr/ADR-021-production-deployment.md](docs/adr/ADR-021-production-deployment.md)（Proposed，批准字段留空），结构化 D09/D10/DD-07/DD-10 的生产待决项与所需审批输入；ADR 登记 §8 增独立文件索引。

回退：三项均为新增文件（工具 + 文档），revert 对应提交即回；无迁移、无 API 契约变更。

## S8-04 DD-05 默认收件人与恢复通知（#75，不是生产完成）

[计划](docs/plans/issue-75.md) 实现 ADR 登记 §12 批准语义：默认收件人梯子（FIRST_ONCALL→SECOND_OWNER→MANAGER→APP_OWNER 终点，取首个有合格当值成员的层级）、EVENT_RECOVERED 消费生成恢复通知（站内原收件人集合）与待归档通知（resource owner 缺省 APP_OWNER，仅站内）。生产入口 `plan_default/plan_recovery/consume_pending_intents`（worker tick 接入）；升级阈值、默认 ROUTES、真实外发边界不变。迁移 0021 扩意图状态枚举（expand-only，降级要求无新状态行）。测试 7 例真实 PG16（梯子回退/静音跳过/幂等/eligible 过滤/跨渠道去重）。回退：revert 提交 + 迁移降级（须无 CONSUMED/SKIPPED 行）。

## S8-05 DD-07 K8s Operator 配置写入适配器（#76，不是生产完成）

[计划](docs/plans/issue-76.md) 实现 ADR §12 批准语义：平台提交 CR `PromConfigWrite`（spec 含候选 sha256），Operator 持写权落 ConfigMap 并回读实际对象重算摘要（APPLIED/MISMATCH）；适配器 `K8sOperatorAdapter` 与 FileAdapter 同协议面，轮询 status，MISMATCH/超时/漂移→UNKNOWN(503) 阻断。零新依赖（httpx2 + SA token/kubeconfig）。settings `prom_config_backend: file|k8s` 默认 file——4 处实例化点经 `make_adapter` 回归零变化；k8s 后端下主配置发布链受控 503（不在 DD-07 协议面）。部署件 deploy/k8s/（CRD/RBAC/Deployment/operator.py，`python -P` 启动避免遮蔽标准库 operator）。本机 Kiri k3s 实测证据（含 MISMATCH 负例与恢复收敛）见 docs/acceptance/k8s-operator-验证-2026-12-20.md。回退：settings 回 file 即回到现状。

## 前端骨架（S0-02，不是生产完成）

计划与审查见 [docs/plans/issue-9.md](docs/plans/issue-9.md)。需要 Node.js 22.23 或同一主版本的更新修订，以及 npm 10。本环境验收使用 Node v22.23.4 与 npm 10.9.9。TypeScript 锁定 5.9.3，因为 `openapi-typescript` 与 `typescript-eslint` 还不接受 7.x。DD-09 仍为 Proposed。未安装组件库或 ECharts。

~~~bash
cd frontend
npm ci
npm run typecheck
npm test
npm run lint
npm run check:types
npm run build
npm run dev
~~~

`npm run dev` 监听 `127.0.0.1:5173`，把 `/api` 和 `/health` 代理到 `127.0.0.1:8000`。`make frontend-build` 先执行 `vue-tsc --noEmit`，再执行 `vite build`。产物在 `frontend/dist/`，不提交。类型来自 `backend/openapi/openapi.json`，生成文件是 `frontend/src/api/generated/openapi.ts`。

生产同域反代见 `deploy/nginx/opspulse.conf`。Compose 的 Nginx 使用 profile `frontend`，不改变 `make dev-db` 只启动 PostgreSQL 的行为。镜像是 `nginx:stable`，digest 未钉死。本环境没有 Docker，不能实跑 Compose。若本机没有 `nginx` 二进制，就不能把 `nginx -t` 写成通过。

`/login` 是真实登录页，CSRF 与会话只留在内存，不写入 `localStorage`。匿名访问受保护路由会进入登录页。`/settings/users`、`/settings/roles`、`/settings/audit`、`/settings/integrations`、`/resources` 和 `/alerts` 读取真实接口；其余导航仍是无数据占位，但按权限显隐。顶栏「刷新数据」在已登录时重拉当前资源或告警列表。没有身份切换。FR-TECH-02、FR-ADMIN-01、FR-GLOBAL-02、FR-GLOBAL-04、FR-RES-01～04 与 FR-ALERT-01 都未关闭。

回退：停止 Vite 或 Nginx 进程。删除本分支的 `frontend/` 与 `deploy/nginx/` 即回到只有后端骨架的树。依赖回退是恢复 `frontend/package.json` 与 `frontend/package-lock.json`。

## 生产工程 CI（S0-04，不是生产验收）

计划见 [docs/plans/issue-11.md](docs/plans/issue-11.md)。工作流是 `.github/workflows/engineering.yml`，与 `.github/workflows/prototype-ux.yml` 分开。顶层权限只有 `contents: read`，不注入生产秘密，也不使用需要 `actions: write` 的缓存。运行器锁定 `ubuntu-24.04`。后端使用 Python 3.12、uv 0.13.17 和 `backend/uv.lock`。前端使用 Node 22.24.0 和 `frontend/package-lock.json`。

```bash
make ci-backend
make ci-frontend
make ci-supply-chain
```

`make ci-backend` 在真实 PostgreSQL 16 上执行空库 `upgrade head`、`downgrade base`、再次 `upgrade head`，然后重复 `upgrade head`，接着跑 ruff、pytest 和 OpenAPI diff。GitHub 作业使用 `postgres:16` 服务容器和 `pg_isready`。本机没有 Docker 时，同一命令连接本机 PostgreSQL 16；那不能代替服务容器日志。

`make ci-frontend` 执行 `npm ci`、`vue-tsc --noEmit`、`eslint .`、`npm run check:types`、Vitest、`vite build`，并确认 `frontend/dist` 不含 `prototype/`。

`make ci-supply-chain` 扫描高置信秘密格式。`pip-audit==2.10.1` 要求 Python 生产锁定依赖零已知漏洞。开发依赖目前只披露 pytest 8.4.2 的 moderate `PYSEC-2026-1845`（修复版本 9.0.3，超出 `pytest>=8.3,<9`，本分支不跨这个上界）。npm 生产依赖必须零漏洞。`@vue/test-utils` 开发链上的 5 个 moderate（`@vue/test-utils`、`js-beautify`、`editorconfig`、`glob`、`minimatch`）按 `frontend/audit-policy.json` 披露；集合变化或严重性升高会失败，不用 `|| true` 放过。

镜像标签仍是 `postgres:16` 和 `nginx:stable`，digest 未钉死。`psycopg` 与 `psycopg-binary` 3.3.10 的许可证元数据是 LGPL-3.0-only，评审状态是待评审，不是已批准。许可证快照在 `docs/compliance/`。D01、DD-01、DD-09、DD-10 仍是 Proposed。Issue #11 保持打开。CI 通过不是生产验收。

## 尚未创建的生产工程目录

~~~text
docs/{acceptance,runbooks}/
~~~

`deploy/prometheus/` 已有最小模板和校验值，不是生产安装。

## 工程规则

配置通过schema验证；.env.example仅占位，不提交.env；DB、API、Worker、发布适配器、渠道使用最小权限。开发/CI仅虚构数据，真实Prom/AM沙箱与mock通知隔离生产。数据库迁移一次性执行，expand/backfill/validate/contract；应用回退不直接删历史。OpenAPI机器文件随每Sprint生成并验证；前端TS客户端由契约生成/校验。生产版本与用户确认依赖ADR和治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7)。

## 实施顺序与测试

从main最新提交创建Issue分支，先Plan、后实现、验证、PR评审。S0锁定支持版本/许可证、真实DB和CI；S1～S6按PLAN垂直交付；S7～S8扩展。命令及测试矩阵以实际仓库脚本为准，记录失败/跳过原因。后端骨架测试见 `make test`，必须使用真实 PostgreSQL。原型浏览器 CI 不代替后端验收。会话、告警、通知和生产 E2E 仍未执行。DD-04 已批准，其余见 ADR 登记。