# Issue #14 实施计划：Alertmanager 纳管与持久化 Webhook Inbox

主交付 FR：FR-GLOBAL-06、FR-GLOBAL-07。Issue：[#14](https://github.com/hutong236/OpsPulse_monitor/issues/14)。任务编号 S2-01。
基线：`main` @ `18caa1f1121afca71cb049b793542c4d000759cd`（资源监控 #13 已合并，其下是 Prometheus 接入 #12）。
任务示例分支名是 `feat/issue-14-alertmanager-webhook-inbox`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-57d8`，因此实际分支是 `hutong236-sohu-com/issue-14-alertmanager-webhook-inbox-57d8`。PR 指向 `main`，正文只使用 `Refs #14`。

本文在编码前落盘。第十节是编码前的设计自审。第十三节在命令和 GitHub Actions 实际跑完之后填写，不预写通过结果。

## 1. 目标

在已合并的 Prometheus 接入与资源监控之上，交付 Alertmanager 纳管和持久化 Webhook v4 Inbox：可逆迁移 `0005_alertmanager_webhook_inbox`、独立 webhook token 的哈希存储与双活轮换、`send_resolved: true` 的受控模板、整批校验后在同一事务写入 batch/raw、**只有提交成功才返回 202**、raw 租约领取、超长字段截断标记、来源隔离和测试回执。202 只表示原始投递已落库。事件化、去重水位和通知留给 S2-02（#15）。DD-03 与其余 ADR 保持 **Proposed**。不关闭 Issue #14。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| FR-GLOBAL-06 | 主交付的接收切片。非法 payload 整批拒绝，机器 token 与会话分离。最终验收要和 #15 的事件化一起做 |
| FR-GLOBAL-07 | 主交付的纳管切片。地址、Prometheus 绑定、模板。不把七步向导标成已完成 |
| FR-ALERT-* / FR-EVT-* | 不建事件、不改生命周期。主 Issue 仍是 #15 及之后 |
| E2E-01 阶段 | 只证明 firing 已落 raw，且响应里没有事件或通知成功 |
| E2E-03 阶段 | 只证明同 raw 重放不新建 batch/raw。三次 firing 合成一个事件不在本分支 |
| E2E-09 阶段 | 绑定、模板 `send_resolved: true`、测试回执。不是 S1 到通知的全旅程 |
| T18 | 未知来源进入隔离域，不猜测资源 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。

## 3. 范围

- Alembic `0005_alertmanager_webhook_inbox`：`am_clusters`、`am_scopes`、`prom_am_bindings`、`webhook_batches`、`raw_alerts`、`webhook_test_receipts`。含 lease 字段、截断标记、隔离原因、接收归属不可变触发器。
- `backend/app/domains/integration/` 新增校验、仓储和服务。领域层不导入 HTTP 框架。
- Webhook、轮换、模板、测试回执、重放 API，以及 Prometheus 侧的绑定入口。
- `deploy/alertmanager/` 受控模板、Alertmanager `0.28.1` 版本与官方 SHA256。
- `/settings/integrations` 增加 Alertmanager 区块。同步 OpenAPI 与生成的 TypeScript。

## 4. 非目标

不把 202 写成事件已创建或通知已发送。不实现身份水位、聚合、认领、恢复、关闭。不调用外部通知渠道。不引入 Redis、Kafka 或自建 TSDB。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不把任何 Proposed ADR 写成 Accepted。不合并 `main`，不关闭 Issue。回退时停止接入，不删除已落库的 raw。

## 5. 依赖与未决项

S1-01（#12）与 S1-02（#13）已在基线中。本迁移从 `0004_resources` expand，不改 `0001` 至 `0004`。`integration_scopes.prom_id` 仍只指向 Prometheus。AM 使用单独的 `am_scopes`，避免放宽那枚外键。

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| D01 / DD-01 | 真实 PostgreSQL 16，租约使用 `FOR UPDATE SKIP LOCKED` 与数据库时钟 | Proposed |
| D05 | 未知来源隔离，等级无法识别时 P2 兜底并保留原值 | Proposed |
| DD-02 | 管理接口沿用会话、CSRF、`(permission, scope)`。Webhook 只用 AM token | Proposed |
| DD-03 | 候选上限 2MiB / 500 条；提交成功后才 202；纳秒精度不静默截成微秒 | Proposed |
| DD-07 | 复用 S1 的 HTTPS、白名单、CIDR 与证书校验。不新增适配器 | Proposed |
| DD-08 | 错误体、428/409、机器 OpenAPI | Proposed |

文档冲突及处理：

- 设计 03 的单条处理事务含建事件。那是 #15。本分支的领取只把 raw 标上租约，不写事件。
- 设计 02 的测试接口写 202 JobAccepted。本分支没有异步测试作业，202 的正文是回执 id 和 `PENDING`，不是伪造的发布作业。
- 设计 04 的 READY 仍要七步。AM 状态只用 `REGISTERED` / `ACTIVE` / `DISABLED` / `ISOLATED`，不把集群标成 READY。
- 设计 01 的 `rule_version_id`、`event_id`、`resource_id` 先留空列，不建还没存在的外键。
- S1 的 `integration_checks.cluster_id` 外键仍指向 `prom_clusters`。本分支不往那张表塞 AM 行。

## 6. 架构与接口

管理请求在事务外做地址校验和 TLS 探针，事务内写集群、审计和绑定。Webhook 先拒绝无 token，再整批校验，最后在一个事务里鉴权、写 batch/raw/回执/审计。`engine.begin()` 退出且没有异常之后，函数才返回 202。

### 6.1 迁移

| 表 | 作用 | 关键约束 |
|---|---|---|
| am_clusters | AM 实例 | 名称唯一；`api_endpoint` 为 https；token 只存 32 字节 SHA-256；上一把 token 与截止时间成对出现 |
| am_scopes | 业务范围 | `U(am_id, scope_id)`，引用 `scopes` |
| prom_am_bindings | Prom 与 AM | `U(prom_id)`，一个 Prometheus 同时只绑一个 AM；一个 AM 可被多个 Prom 共用 |
| webhook_batches | 一次投递 | 保存校验后的 payload、`truncated_count`、截断标记、`request_id` |
| raw_alerts | 批内条目 | `U(batch_id, item_index)`；lease 列；`receipt_scope_id` 更新触发器拒绝改写 |
| webhook_test_receipts | 测试回执 | 只存 marker 摘要；状态 `PENDING/RECEIVED/MISMATCH/EXPIRED` |

`downgrade` 先删触发器，再按 raw、回执、batch、绑定、scope、集群的顺序删除。身份表、Prometheus 表和资源表保留。

### 6.2 Token

创建和轮换使用 `secrets.token_urlsafe(32)`。响应里的 `token_once` 只出现这一次。库、审计、日志、模板都不写明文，也不写摘要。轮换把当前摘要挪到 `previous_token_hash`，`overlap_seconds > 0` 时两把在数据库时钟窗口内都有效；`0` 表示立即作废旧 token。比对使用 `hmac.compare_digest`，缺失集群也走同样次数的比较。无 `Bearer` 为 401，token 不匹配为 403，正文相同且不含 token。

轮换要求该 AM 范围上的 `integration.manage`，以及全局 `settings.manage`。`webhook.ingest` 不能授给用户角色。

### 6.3 模板

`deploy/alertmanager/alertmanager.yml` 与 `GET .../config-template` 都包含 `send_resolved: true`、`max_alerts: 0`、唯一 receiver、`group_by` 含 `alertname` 与 `platform_source_id`。凭证位置只写 `secret://alertmanager/webhook-token`。生成模板的 webhook URL 使用 `OPSPULSE_PUBLIC_BASE_URL`（默认 `https://opspulse.example.invalid`），不使用 Alertmanager 自己的 `api_endpoint`。

### 6.4 Webhook v4

`POST /api/v1/integrations/alertmanager/{am_id}/webhook` 不读会话、不校验 CSRF。

| 条件 | 结果 |
|---|---|
| 无 Bearer | 401，不入库 |
| token 错误或集群不存在 | 403，不入库 |
| 正文超过 2MiB，或 alerts 超过 500，或标签超过 128 项 / key 128 字节 / value 4096 字节 | 413，不入库 |
| 非 UTF-8 或非法 JSON | 400，不入库 |
| `version` 不是 `"4"`、单条 status 非法、startsAt 不是带时区的 RFC3339、小数超过 9 位、标签不是字符串 | 422，整批不入库 |
| 数据库提交失败 | 503，不返回 202 |
| 提交成功 | 202，正文只有 `batch_id`、`accepted_count`、`truncated_count` |

`truncatedAlerts > 0` 仍保存实际条目，批上标记 `TRUNCATED_ALERTS`，不补造告警。超过 6 位小数的时间接受（真实 AM 会发纳秒），`starts_at_exact` 保存原文，并打上 `STARTS_AT_SUB_MICRO`，避免 PostgreSQL 微秒列静默截断后无法分辨代次。`generatorURL` 与原始等级列超长时截断并写入 `field_truncations`，完整值仍在 batch payload。

### 6.5 队列、隔离、重放、回执

领取语句使用 `FOR UPDATE SKIP LOCKED`，只取 `bucket = PENDING` 且租约已空或已过期的行，用数据库时钟写 `lease_until`。过期租约可以被另一把 lease token 重新领取。

授权重放按 `raw_id` 更新同一行：不插入 batch、不改 `received_at`、`receipt_scope_id`、labels。`PENDING` 与 `DEAD_LETTER` 回到 `PENDING` 并清租约。`QUARANTINE` 与 `TEST` 保持原 bucket。

来源：`platform_source_id` 必须属于该 AM 的 Prometheus 绑定；只有一个绑定时可以推断。对不上、缺标签且不能唯一推断、或 AM 为 `DISABLED`/`ISOLATED` 时，`bucket=QUARANTINE`，`receipt_scope_id` 为系统隔离域。不猜测 `resource_id`。

`POST .../test` 签发一次性 marker，只存摘要。Webhook 标签 `platform_test_receipt` 命中后把回执标为 `RECEIVED` 或 `MISMATCH`，对应 raw 的 bucket 为 `TEST`，领取循环不会拿走它。

### 6.6 地址与权限

AM API 地址复用 `authorize_endpoint`：https、精确 host:port 白名单、CIDR、拒绝环回和 metadata。创建前用现有 TLS 探针访问 `/-/healthy`，探针失败不签发 token。

不可见对象返回 404。写操作要 CSRF 与 `If-Match`，缺失为 428，版本不符为 409。成功写与 `audit_logs` 同一事务。Webhook 审计只记计数和 id，不记 payload、token、marker。

### 6.7 前端

`/settings/integrations` 在原 Prometheus 表单之后增加 Alertmanager：登记、列表、状态、轮换、隔离/停用/启用、测试回执状态。`token_once` 只在当次响应后显示。不新增组件库，不用 `localStorage` 或 `v-html`。

## 7. 文件

新增：

- `docs/plans/issue-14.md`
- `backend/migrations/versions/0005_alertmanager_webhook_inbox.py`
- `backend/app/domains/integration/webhook_validate.py`
- `backend/app/domains/integration/alertmanager_repository.py`
- `backend/app/domains/integration/alertmanager_service.py`
- `backend/app/api/v1/alertmanager_schemas.py`
- `backend/app/api/v1/alertmanager.py`
- `backend/tests/test_alertmanager_webhook.py`
- `deploy/alertmanager/alertmanager.yml`
- `deploy/alertmanager/web-tls.yml`
- `deploy/alertmanager/SHA256SUMS`
- `deploy/alertmanager/VERSIONS`

修改：

- `backend/app/api/v1/router.py`、`backend/app/api/v1/integrations.py`、`backend/app/main.py`
- `backend/app/core/config.py`、`backend/app/core/errors.py`
- `backend/scripts/ci_migrate_cycle.py`、`backend/tests/test_migrations.py`、`backend/tests/test_openapi.py`
- `backend/tests/test_identity_security.py` 的清理顺序
- `backend/openapi/openapi.json`、`frontend/src/api/generated/openapi.ts`
- `frontend/src/domains/integrations/IntegrationsView.vue`、`frontend/tests/integrations-ui.test.ts`
- `README.md`、`DEVELOPMENT.md`、`.env.example`、`docs/adr/README.md`（只追加未批准说明）

不改 `prototype/`、`.github/workflows/prototype-ux.yml`、`docs/ISSUE_MAP.md` 和 ADR 状态列。

## 8. 数据迁移与回退

升级：`alembic upgrade head` 从 `0004_resources` 追加 `0005_alertmanager_webhook_inbox`。降到 `0004_resources` 只删除本修订的表和触发器。降到 `base` 再按既有修订删除资源、Prometheus、身份和平台标记。无关表保留。

应用回退：停止把 Alertmanager 指到本平台的 webhook，或把 AM 标为 `DISABLED`。已写入的 batch/raw 保留，供 #15 或排障使用。不执行 `DELETE FROM raw_alerts` 作为回退。需要整库撤销时先备份，再在非生产库 `downgrade 0004_resources`。

## 9. 测试方案

真实 PostgreSQL 16。先写失败测试再写实现。真实 Alertmanager 使用 `0.28.1` linux-amd64，校验 `deploy/alertmanager/SHA256SUMS`。测试文件用 `Path(__file__).resolve().parents[2]` 定位仓库根。

| 用例 | 期望 |
|---|---|
| 无 token / 错误 token / 轮换重叠与立即作废 | 401、403；重叠窗口内两把都 202；作废后旧 token 403；库和审计无明文 |
| 批内一条非法 | 422，batch 与 raw 都是 0 行 |
| 超 2MiB、超 500 条、超长标签 | 413，0 行 |
| 小数超过 9 位 | 422，0 行 |
| 9 位小数 | 202，`starts_at_exact` 原文保留并带截断标记 |
| 提交失败 | 503，0 行，没有 202 |
| 同 raw 重放 | batch 数与 raw 数不变，`received_at` 与 labels 不变 |
| 两路领取 | 各拿到不同行；过期租约可被新 token 领走 |
| 未知来源、停用、隔离 | `QUARANTINE`，接收归属为隔离域，`resource_id` 为空 |
| 测试回执 | marker 只回一次；命中后状态 `RECEIVED`，raw 不被领取 |
| 真实 AM | 同一批次含 firing 与 resolved；inhibit 掉的 alertname 不在库中 |
| 日志 | 进程日志不含 token、marker 和 payload 特征串 |

本地命令：`make ci-backend`、`make ci-frontend`。不用 `|| true`，不跳过测试。

## 10. 编码前自审

- 设计 01 的 raw 列在本迁移中能找到对应字段；事件外键明确推迟，避免指向不存在的表。
- 设计 03 的 202 时机与 413/422 分工写进了第 6.4 节，没有把超限改成部分入库。
- S1 白名单函数直接复用，不复制一套更松的地址检查。
- `integration_scopes` 的 Prometheus 外键保持原样。
- 模板和轮换响应分属两个模型，列表模型没有 `token_once`。
- 真实 AM 会发送最多 9 位小数。拒绝 9 位会让钉死的 0.28.1 集成测试失败，因此非法精度定为超过 9 位，6 到 9 位必须留下原文和标记。这仍是 DD-03 候选，不是批准。
- 现有测试会清空业务 scope。新表若引用 scope，必须先于 `DELETE FROM scopes` 清空，否则身份测试会被外键挡住。

## 11. 风险

| 风险 | 处理 |
|---|---|
| 把 202 理解成已恢复或已通知 | 响应字段只有批次数；测试断言没有事件 id |
| token 或 payload 进入日志、审计、模板 | 审计白名单字段；测试用特征串扫描日志 |
| 纳秒被 timestamptz 吃掉后 #15 代次碰撞 | `starts_at_exact` 与标记；本分支不算代次 |
| 回退时有人删 raw | 回退步骤只停接入 |
| 真实 AM 分组把 firing/resolved 拆开 | 测试用同一 `group_by` 和 `group_wait`，并断言抑制项始终不在 |

## 12. 验收矩阵

| 验收 | 本分支证据 | 未完成 |
|---|---|---|
| FR-GLOBAL-06 接收 | Webhook 测试与真实 AM | 与 #15 联合验收前 Issue 保持打开 |
| FR-GLOBAL-07 纳管 | 绑定、模板、轮换、回执 | 七步 READY 与生产审批 |
| E2E-01/03/09 | 阶段断言 | 规则、事件、通知、全旅程 |
| T18 | 未知来源隔离 | 管理员手工绑定属后续 Issue |
| DD-03 | 尺寸、精度、提交失败 | 状态仍为 Proposed |

## 13. 实测证据

本地 PostgreSQL 16.16。命令在实现后执行，退出码都是 0。

| 命令 | 结果 |
|---|---|
| `python scripts/ci_migrate_cycle.py` | `migrate cycle ok`，head 为 `0005_alertmanager_webhook_inbox` |
| `make ci-backend` | ruff 通过；评审修复后 pytest `108 passed in 50.41s`；OpenAPI `--check` 通过 |
| `make ci-frontend` | `vue-tsc`、eslint、类型检查、Vitest `70 passed`、`vite build`、dist gate 通过 |

真实 Alertmanager 0.28.1 混合批次与 inhibit 用例在上述 pytest 中通过。GitHub Actions 的 run URL 写在 PR 正文，不另交一次只为贴链接的文档提交。
