# Issue #12 实施计划：Prometheus 接入、目标映射与最小配置发布

主交付 FR：FR-GLOBAL-04。Issue：[#12](https://github.com/hutong236/OpsPulse_monitor/issues/12)。
基线：`main` @ `2abbc665526cc660f5e68cf2cca40716ce738cb9`（`ci: 工程 CI、依赖与真实数据库测试基建`）。
任务示例分支名是 `issue/12-prometheus-integration`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-a746`，因此实际分支是 `hutong236-sohu-com/issue-12-prometheus-integration-a746`。PR 指向 `main`，正文只使用 `Refs #12`。

本文在编码前落盘。第十节是编码前的设计自审。第十三节在命令和 GitHub Actions 实际跑完之后填写，不预写通过结果。

## 1. 目标

在已合并的身份、RBAC 与工程 CI 上交付 S1 Prometheus 接入的最小闭环：可逆 PostgreSQL 迁移、集群登记、TLS 白名单、配置代次失效、同源唯一映射、受控文件适配器（fence、原子落盘、UNKNOWN 阻断、保留上一版制品、reload 后核验），以及一条真实 `node_exporter` HTTP scrape 被 Prometheus 采到 `up=1` 的验证。前端提供接入页。DD-07 与其余 ADR 保持 **Proposed**。不关闭 Issue #12，不把 FR-GLOBAL-04 标成已验收。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| FR-GLOBAL-04 | 主交付。本分支提供集群、目标、映射、检查、最小 scrape 配置发布与真实 `up=1`。规则编排不在本分支，FR 保持未关闭 |
| FR-GLOBAL-05 / FR-RES-* | 不实现指标查询与资源对象。主 Issue 仍是 #13 |
| FR-GLOBAL-07 | 不登记 Alertmanager，不生成 AM 路由模板 |
| FR-RULE-* / FR-GLOBAL-04 与规则联动的后半 | 留在 S3。本分支只下发 scrape 配置 |
| E2E-09 前半 | 覆盖 TLS/白名单、映射冲突、发布、`up=1`、改 endpoint 后 epoch 失效 |
| DD-T02 | stale integration epoch：旧代次检查不能把新配置写回 READY |
| DD-T03 | 外部文件 fence。不是生产 K8s/代理 CAS |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。`BACKLOG.md` 写明自己是创建时快照，本计划不改那一列状态。

## 3. 范围

- Alembic `0003_prometheus_integration`：`prom_clusters`、`integration_scopes`、`prom_targets`、`prom_target_mappings`、`prom_target_health`、`integration_checks`、`config_artifacts`、`cluster_config_state`、`config_fence_events`。
- `backend/app/domains/integration/`：地址策略、TLS 探针、文件适配器、配置渲染、仓储与服务。领域层不导入 HTTP 框架。
- `backend/app/api/v1/integrations.py` 与 OpenAPI。
- `deploy/prometheus/` 最小模板、版本与官方发行包 SHA256。
- `frontend/src/domains/integrations/`、生成的 TS 类型、Vitest。
- `README.md`、`DEVELOPMENT.md`。

## 4. 非目标

不实现生产远端适配器（K8s、ConfigMap、SSH、代理）。不编辑告警规则，不调用 promtool 做规则检查，不纳管 Alertmanager，不实现设计 04 的七步向导里属于 S2 的绑定与测试 Webhook。不把本地文件适配器写成 DD-07 已批准。不引入 Redis、Kafka、自建 TSDB、新的 Python 依赖。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不部署生产，不合并 `main`，不关闭 Issue。

## 5. 依赖与未决项

S0-03（#10）与 S0-04（#11）已在基线中。本迁移从 `0002_identity_rbac` expand，不改 `0001` 与 `0002`。

下列决策仍是 **Proposed**，实现只是可回退的候选：

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| D01 / DD-01 | 继续 PostgreSQL 16 + SQLAlchemy/Alembic | Proposed |
| D09 | 只做开发用受控文件适配器 | Proposed |
| DD-02 | 沿用已有会话、CSRF、成对 `(permission, scope)` | Proposed |
| DD-07 | 全量托管 scrape 制品、文件 fence、UNKNOWN 阻断。生产 CAS 不在本分支 | Proposed |
| DD-08 | 错误体、428/409、机器 OpenAPI | Proposed |
| DD-09 | 继续现有 Vue 页面，不新增组件库 | Proposed |
| DD-10 | 不改生产拓扑。测试在本机或 CI 的 PostgreSQL 16 上跑 | Proposed |

文档冲突及处理：

- 设计 04 的 READY 要七步（含 AM 绑定与测试 Webhook）。那些步骤属于 S2。本分支的 READY 只表示当前 `config_epoch` 上四步都通过：`connectivity`、`mapping`、`publish`、`scrape_up`。计划不把这四步叫成七步已完成。
- 设计 02 的发布接口返回 202。远端适配器才需要异步作业，而远端适配器是非目标。本地文件适配器在释放数据库事务之后于同一请求内完成 reload 与核验，成功返回 200 的集群对象。不伪造 202。
- 设计 01 的 `resource_targets.resource_id` 依赖资源表，资源表属于 #13。本分支用 `prom_targets` + `prom_target_mappings`，唯一键是同一 Prometheus 集群上的 `(job, instance)`。不建资源表，也不假装资源映射已经完成。
- 设计 01 写 `integration_checks.cluster_id` 由服务按 kind 校验、不设外键。本迁移只有 Prometheus，因此外键指向 `prom_clusters`。S2 接入 AM 时必须先调整这枚外键，不能直接复用。
- 设计 07 拒绝环回、链路本地和云 metadata，并要求登记地址为 https。控制面（查询、健康、reload、status）只接受 https，证书必须校验。Exporter 的 scrape 仍是 Prometheus 对 `node_exporter` 的 HTTP，这是 FR 要求的真实 HTTP scrape，不是控制面明文放行。
- `config_locator_ref` 由服务端生成在受控根目录之内，客户端不能提交文件系统路径。

### 5.1 DD-07 技术评审说明

DD-07 仍是 Proposed。本分支用来给评审看的技术事实是：

- 外部写边界是受控目录里的 fence 文件加排他文件锁，不是只靠数据库租约。
- fence 不匹配则拒绝写入。
- 新修订先落到 `revisions/`，上一版 `live/prometheus.yml` 与 `active.json` 保留到核验成功之后才切换。
- reload 超时或结果无法确认时，把集群和 `cluster_config_state` 标为 UNKNOWN 并 `blocked=true`，恢复上一版 live 文件，后续发布直接 409 `UNKNOWN_BLOCKED`。
- 不能从这次文件适配器推出生产 ConfigMap、Operator 或代理 CAS 已选定。那仍要到 #34，且 #17 还要补规则制品。

## 6. 架构与接口

领域服务接收 `Engine`、`Settings`、显式参数和 `Probe`。Cookie、Origin、CSRF 留在 `backend/app/api/`。TLS 与文件 IO 发生在数据库事务之外。事务内只做锁、校验、插入和状态 CAS。

### 6.1 迁移

`0003_prometheus_integration` 只新增表、检查、部分唯一索引和不可变触发器。

| 表 | 作用 | 关键约束 |
|---|---|---|
| prom_clusters | 集群 | `U(logical_source_id)`；`query_endpoint` 必须以 `https://` 开头；`adapter_type='file'`；`ready_epoch IS NULL OR ready_epoch = config_epoch`；`status='READY'` 时 `ready_epoch` 必须等于 `config_epoch` |
| integration_scopes | 集群与业务范围 | `U(scope_id, prom_id)`；恰有 `prom_id` |
| prom_targets | scrape 目标 | 部分唯一 `(prom_id, job, instance) WHERE deleted_at IS NULL` |
| prom_target_mappings | 同源映射 | `U(prom_id, source_key)`，`source_key` 为 `job/instance`；`U(target_id)` |
| prom_target_health | 目标健康 | `U(target_id, config_epoch)`；状态 `UP/DOWN/UNKNOWN` |
| integration_checks | 代次检查 | `U(kind, cluster_id, config_epoch, step)` |
| config_artifacts | 不可变制品 | `U(prom_id, revision)`；禁止 UPDATE/DELETE |
| cluster_config_state | 当前 fence 与阻断 | `blocked` 时状态必须是 `UNKNOWN` |
| config_fence_events | fence 证据 | 只追加 |

`downgrade` 按外键相反顺序删除这些表和触发器函数，保留身份表与无关表。

### 6.2 地址策略与 TLS

部署配置提供三样东西，都不是用户请求字段：

- `OPSPULSE_PROM_ALLOWLIST`：`host:port` 列表，控制面 URL 必须精确命中。
- `OPSPULSE_PROM_ALLOW_CIDRS`：解析出的每个地址都必须落在其中。
- `OPSPULSE_PROM_CA_FILE`：可选的信任锚。空则使用系统信任库，仍然校验证书。

拒绝：非 https、用户信息、路径、查询串、片段、重定向、环回、未指定地址、链路本地、组播、保留地址、`169.254.169.254`、`fd00:ec2::254`、IPv4 映射后的上述地址、未进 CIDR 的地址、白名单未列出的 host:port。DNS 的每一条 A/AAAA 都要通过；连接钉在已核验地址上，SNI 与证书主机名仍用原来的 host。`CERT_NONE`、`verify=False`、关闭主机名检查、跟随重定向、继承代理环境变量，都不允许。

Scrape 目标的 `instance` 是 `host:port`，给 Prometheus 用 HTTP 去抓。它同样拒绝环回、链路本地、metadata 和 CIDR 之外的地址，但不把 Exporter 提升成 https。

### 6.3 epoch

关键变更（`query_endpoint`、`credential_ref`、`scrape_interval_seconds`、目标、映射）在同一条 `UPDATE` 里 `config_epoch + 1`、`ready_epoch = NULL`、状态离开 READY。数据库检查约束不允许 READY 指向旧代次。

`POST .../check` 携带 `expected_epoch`。与当前 `config_epoch` 不一致时返回 409 `STALE_EPOCH`，不写检查、不改状态。一致时才在事务外探测，再在 `WHERE config_epoch = expected` 的更新里记录结果。发布核验同理。

### 6.4 唯一映射

服务层计算 `source_key = "{job}/{instance}"`。冲突捕获 PostgreSQL 唯一约束名 `uq_prom_mappings_source` 或 `uq_prom_targets_job_instance`，返回 409 `MAPPING_CONFLICT`，细节含 `prom_id`、`job`、`instance`。并发插入靠约束，不靠先查后插。

### 6.5 文件适配器

根目录必须是绝对路径。相对路径禁止绝对路径、`..`、空段、反斜杠、NUL 和任何符号链接。写文件使用同目录临时文件、fsync、`os.replace`。

每个集群：

- `clusters/{id}/fence`：单调整数。
- `clusters/{id}/writer.lock`：`flock` 排他锁。
- `clusters/{id}/revisions/{n}/prometheus.yml`：历史制品，成功后不删。
- `clusters/{id}/live/prometheus.yml`：Prometheus `--config.file` 指向的稳定入口。
- `clusters/{id}/active.json`：最后一次核验成功的 revision、sha256、fence。

发布顺序：短事务写入制品并将状态置为 APPLYING；提交后加文件锁；fence 不匹配则 `FENCE_REJECTED` 且不改 live；写入新修订并递增 fence；替换 live；HTTPS POST `/-/reload`；读取 `/api/v1/status/config` 与 `/api/v1/query?query=up`。核验成功才写 `active.json` 并把状态置为 SUCCEEDED。明确失败或结果含糊时把 live 恢复为上一版字节。含糊结果 additionally `blocked=true`。已阻断后再发布返回 409，且不再写 live。

渲染出的配置包含 `platform_config_sha`。控制面不靠「reload HTTP 200」单独宣布成功。

### 6.6 HTTP

权限：`integration.manage` 成对到业务 scope。发布还要同一 scope 上的 `release.manage`。显式越权 scope 为 403，不可见集群为 404。写操作走现有 Origin 与 CSRF。`PATCH` 与发布要求 `If-Match`，缺失为 428，版本不符为 409 `VERSION_CONFLICT`。

| 方法及路径 | 成功 | 失败 |
|---|---|---|
| GET/POST `/api/v1/integrations/prometheus` | 200 页 / 201 Integration | 422 地址或 TLS；409 逻辑来源重复 |
| GET/PATCH `/api/v1/integrations/prometheus/{id}` | 200 Integration | 404；关键字段使 epoch 增加 |
| POST `/api/v1/integrations/prometheus/{id}/check` | 200 CheckResult | 409 `STALE_EPOCH` / `UNKNOWN_BLOCKED` |
| GET/POST `/api/v1/integrations/prometheus/{id}/targets` | 200 页 / 201 Target | 409 `MAPPING_CONFLICT` |
| POST `/api/v1/integrations/prometheus/{id}/targets/{target_id}/mappings` | 201 Mapping | 409 `MAPPING_CONFLICT` |
| POST `/api/v1/integrations/prometheus/{id}/publish` | 200 Integration | 409 fence、阻断、代次、版本；502 核验失败 |

成功变更与 `audit_logs` 同一事务。凭证只接受 `secret://` 引用，审计里不写引用正文。

### 6.7 真实 scrape

`deploy/prometheus/` 固定 Prometheus `2.55.1` 与 `node_exporter` `1.8.2` 的 linux-amd64 SHA256。测试不把二进制提交进仓库。需要时下载到临时目录并校验。

测试给 `lo` 增加 `10.12.0.12/32`。这不是 127.0.0.0/8。`node_exporter` 监听该地址的 HTTP 端口。Prometheus 使用测试 CA 签发的证书监听 https，scrape 配置由适配器写入后再 reload。平台用该 CA 校验 Prometheus，不用系统「跳过校验」。

### 6.8 前端

`/settings/integrations` 改为真实页面：登记、列表、代次与 READY、目标、映射、检查、发布。409 显示服务端错误码。CSRF 仍只来自内存中的会话。不新增组件库，不使用 `localStorage` 或 `v-html`。

## 7. 文件

新增：

- `docs/plans/issue-12.md`
- `backend/migrations/versions/0003_prometheus_integration.py`
- `backend/app/domains/integration/` 下的策略、探针、适配器、渲染、仓储、服务
- `backend/app/api/v1/integration_schemas.py`
- `backend/app/api/v1/integrations.py`
- `backend/tests/test_prometheus_integration.py`
- `deploy/prometheus/prometheus.minimal.yml`
- `deploy/prometheus/web-tls.yml`
- `deploy/prometheus/SHA256SUMS`
- `deploy/prometheus/VERSIONS`
- `frontend/src/domains/integrations/IntegrationsView.vue`
- `frontend/tests/integrations-ui.test.ts`

修改：

- `backend/app/api/v1/router.py`、`backend/app/main.py`、`backend/app/core/config.py`、`backend/app/core/errors.py`
- `backend/scripts/ci_migrate_cycle.py`、`backend/tests/test_migrations.py`
- `backend/openapi/openapi.json`
- `frontend/src/app/router.ts`、`frontend/src/api/generated/openapi.ts`、`frontend/tests/router.test.ts`
- `README.md`、`DEVELOPMENT.md`、`.env.example`

不改 `prototype/`、`.github/workflows/prototype-ux.yml`、`docs/ISSUE_MAP.md`、ADR 状态和 BACKLOG 的创建时状态列。

## 8. 数据迁移与回退

升级：`alembic upgrade head` 从 `0002` 追加 `0003`。降到 `0002` 只删除本修订的表。降到 `base` 再删除身份表和平台标记表。无关表保留。制品触发器随表删除。

应用回退：停 API 与 Worker，把发布指针回到本分支之前。已写入的集群和制品随 `downgrade 0002` 删除；需要保留时先备份。不在生产库执行。文件适配器目录里的修订可以由运维整目录删除，Prometheus 进程不由本应用安装为生产服务。

若评审拒绝文件 fence，回退方式是停用发布接口并删除 `0003`，而不是改成无 fence 的直接覆盖。

## 9. 测试方案

先写失败测试，再写迁移和服务。数据库只用真实 PostgreSQL 16。

| 命令 | 期望 |
|---|---|
| `scripts/ci_migrate_cycle.py` | 空库 `upgrade head` → `downgrade base` → `upgrade head` → `upgrade head`，版本为 `0003_prometheus_integration` |
| `pytest` | 白名单与 TLS 拒绝、epoch 失效、映射 409、路径穿越、fence、UNKNOWN 保留上版、真实 `up=1` 与 reload 核验 |
| `export_openapi.py --check` | 零漂移 |
| `make ci-frontend` | 类型、lint、Vitest、构建 |
| `make ci-supply-chain` | 既有门禁，不放宽 |
| GitHub Actions `Engineering CI` | `backend`、`frontend`、`supply-chain` 实际变绿后把运行链接写入第十三节 |

第十三节只记录实际输出。未执行的项保留原因。

## 10. 编码前十维自审

### 需求

发现：FR-GLOBAL-04 要求至少一集群、node_exporter scrape `up==1`，以及 scrape/规则下发 reload。Issue 明确完整规则编排属于 S3，且不承诺生产远端适配器。

处理：本分支做 scrape 配置的文件发布和真实 `up=1`。规则文件、AM 模板不生成。PR 使用 `Refs #12`。计划不把 FR 标成通过。

### 架构

发现：若领域层直接读请求或在持有数据库事务时拨号，就会违反现有边界和「外部调用不得持事务」。

处理：探针与文件 IO 由服务在事务外调用。API 只解析主体、CSRF 和 `If-Match`。

### 模块

发现：#9/#10 的前端测试把接入页留在占位，并禁止把 Prometheus 写进 Vite 代理。

处理：只替换 `/settings/integrations` 的页面组件。Vite 代理仍只有 `/api` 与 `/health`。接入页通过平台 API 工作，不直连 Prometheus。

### 数据库

发现：`0002` 已是身份 head。把集成表塞进 `0002` 会让已升级环境无法 expand。资源表还不存在，不能照搬 `resource_targets.resource_id`。

处理：新修订 `0003`。映射唯一性落在 Prometheus 源的 job/instance。`ready_epoch` 用检查约束钉死，不能指向旧代次。

### API

发现：设计里的 202、七步检查和资源映射无法在本 Issue 的非目标之内同时做完。

处理：契约按本计划第六节导出。偏离写在第五节，不把设计改写成已批准。OpenAPI 与 TS 类型一起生成。

### 安全

发现：用户提供的 URL 可以打到环回、metadata 或明文端口；跳过证书校验会把登记变成 SSRF。路径参数可以把制品写到受控目录外。

处理：白名单、CIDR、危险地址拒绝、https、证书与主机名校验、拒绝重定向、钉扎已解析地址。路径规范化并拒绝符号链接。凭证只收引用。审计不记录引用正文。

### 并发

发现：两次映射插入、旧 fence 的写入、以及发布过程中另一请求改 endpoint，都会竞态。

处理：数据库唯一约束、文件锁、fence 比较、发布结果更新带 `config_epoch` 条件。旧代次更新不到 READY。

### 性能

发现：真实 Prometheus 首次 scrape 不是瞬时的。Argon2 登录已经较慢，本分支又要拉起两个进程。

处理：核验在事务外轮询有限次数。脚本化探针的单元路径不启动 Prometheus。只有一条测试拉起真实二进制。不引入缓存中间件。

### 测试

发现：用假数据库或只断言渲染出的 YAML 不能证明 `up=1`。CI 门禁若用 `|| true` 会破坏 #11。

处理：迁移、HTTP 和并发映射都走真实 PostgreSQL 16。另有一条测试启动官方 `node_exporter` 与 Prometheus。不修改既有 CI 的失败条件。

### 部署与回退

发现：没有生产批准。文件适配器若被写成「已选生产方案」，会越过 DD-07。

处理：ADR 状态不动。回退写明备份和 `downgrade 0002`。测试地址 `10.12.0.12` 只在测试里配置，不写进默认允许列表。默认允许列表为空，空列表拒绝一切控制面地址。

## 11. 风险

- READY 不是设计 04 的七步就绪。把本页状态读成「可以接告警」是错的。S2 之前没有 Webhook 回执。
- 文件锁只保护同一台机器上的写者。多主机共享目录不在本分支，也不能靠把 `blocked` 清掉来假装已对账。
- Prometheus 的 `/api/v1/status/config` 可能重新序列化 YAML。核验查找嵌入的 `platform_config_sha` 与 `up=1`，不要求响应字节与文件相同。
- 测试依赖本机可执行 `ip addr add` 与出站下载官方二进制。下载校验失败就让测试失败，不改成假 scrape。
- 自签测试 CA 只存在测试临时目录，不进仓库，也不能当作生产信任锚。
- 进程在意图提交之后、收尾之前被硬杀掉，会留下 `APPLYING`。本 Issue 不实现租约超时回收，也不提供人工解除接口。那种残留留给后续发布运维任务处理。请求内能捕获的失败（包括意图提交后解析地址失败）会把状态收成 `FAILED` 且不阻断。

## 12. 验收门槛

- 迁移四步循环通过，head 为 `0003_prometheus_integration`。
- 真实 `up=1`、endpoint 变更后的 stale epoch、TLS/白名单拒绝、映射 409、路径穿越、UNKNOWN 保留上版、reload 核验，都有实际测试输出。
- OpenAPI 与生成的 TypeScript 一致。
- `make ci-backend`、`make ci-frontend`、`make ci-supply-chain` 退出码为 0。
- PR 上的 Engineering CI 三个 job 实际变绿，链接记在第十三节。
- Issue #12 保持打开。ADR 保持 Proposed。

## 13. 验收证据

环境：Linux，Python 3.12.3，Node v22.24.0，npm 10.9.9，PostgreSQL 16.16，uv 0.13.17。工作目录 `/agent/repos/OpsPulse_monitor`。下面是本分支实际跑过的结果。

### 13.1 后端

`make ci-backend` 退出码 0。

- `scripts/ci_migrate_cycle.py`：PostgreSQL 16.16，输出 `migrate cycle ok`。空库 `upgrade head` → `downgrade base` → `upgrade head` → `upgrade head`，head 为 `0003_prometheus_integration`。
- ruff check 与 ruff format --check 通过。
- 路径修正后再次 `make ci-backend`：`pytest -v` 69 passed。其中 Prometheus 专项包含明文/环回/metadata 拒绝、路径穿越与符号链接拒绝、fence 不匹配不覆盖上版、同源映射 409、改 endpoint 后 `ready_epoch` 为空且旧 epoch 检查返回 `STALE_EPOCH`、并发映射一成一败、错误 CA 的 `TLS_VERIFY_FAILED`、302 不跟随、真实 `node_exporter` 1.8.2 被 Prometheus 2.55.1 scrape 后 `up=1` 且状态 `READY`、UNKNOWN reload 后 live 文件与 `active.json` 仍是上一版，以及校验文件必须位于仓库根的 `deploy/prometheus/SHA256SUMS`。
- `export_openapi.py --check` 通过。

### 13.2 前端

`make ci-frontend` 退出码 0。`vue-tsc --noEmit`、`eslint .`、`npm run check:types` 通过。Vitest：13 files，64 tests passed。生产构建：

```text
dist/index.html                   0.46 kB │ gzip:  0.30 kB
dist/assets/index-Bqg6eLei.css    1.02 kB │ gzip:  0.51 kB
dist/assets/index-DHSS7IVa.js   126.82 kB │ gzip: 46.93 kB
```

`frontend/dist/` 不提交。浏览器打开 `http://127.0.0.1:5173/settings/integrations`：匿名进入 `/login?return_to=/settings/integrations`；登录后页面标题是「Prometheus 接入」，空态是「没有集群」。向未监听的 `https://10.12.0.12:19090` 登记返回可见的 `UPSTREAM_ERROR 上游服务失败`，列表仍为空。`localStorage` 没有会话。

### 13.3 供应链

`make ci-supply-chain` 退出码 0。秘密扫描、`pip-audit` 生产依赖、许可证快照、npm audit policy 与许可证检查通过。没有新增 Python 或 npm 生产依赖。`psycopg` / `psycopg-binary` 仍是待评审的 LGPL-3.0-only。

### 13.4 GitHub Actions

[Engineering CI run 50083593979](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50083593979) 在 `d259fcf` 上失败：`frontend` 与 `supply-chain` 通过，`backend` 为 1 failed / 67 passed。`test_real_node_exporter_scrape_up` 读取了 `/home/runner/work/OpsPulse_monitor/deploy/prometheus/SHA256SUMS`。`BACKEND.parents[1]` 退到了 checkout 的上一级。同一次运行里 `_ensure_alias()` 和证书生成已经执行过去，失败点在读校验文件。ubuntu-24.04 runner 以 root 运行，`iproute2` 的 `ip` 可以给 `lo` 增加 `10.12.0.12/32`；二进制下载到 `/tmp/opspulse-bin`，不依赖预置缓存。

修正为 `BACKEND.parent` 之后，[Engineering CI run 50084359180](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50084359180) 在 `ead702af1537b120f339ac7850ce1bd0dcc6a5c3` 上结论为 success：

| 作业 | 结果 | 链接 |
|---|---|---|
| backend | pass，1m1s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50084359180/job/154413264217 |
| frontend | pass，23s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50084359180/job/154413265188 |
| supply-chain | pass，27s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50084359180/job/154413264783 |

并发发布修复在 `f39d2ad7675b08417749930965fc45d360d6dbcd`。[Engineering CI run 50086671174](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50086671174) 结论为 success：

| 作业 | 结果 | 链接 |
|---|---|---|
| backend | pass，1m6s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50086671174/job/154421515660 |
| frontend | pass，21s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50086671174/job/154421515506 |
| supply-chain | pass，27s | https://github.com/hutong236/OpsPulse_monitor/actions/runs/50086671174/job/154421514869 |

本地同一修复的 `make ci-backend` 为 71 passed。进行中的发布返回 409，过期收尾不再回写 fence；随后的新发布可以成功。

### 13.5 未关闭项

没有合并 `main`，没有关闭 Issue #12，没有部署生产。DD-07 以及其他 ADR 仍是 Proposed。READY 只覆盖 connectivity、mapping、publish、scrape_up，不是设计 04 的七步向导。没有生产远端适配器，没有规则编辑。
