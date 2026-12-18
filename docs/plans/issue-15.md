# Issue #15 实施计划：告警身份、代次、事件化与详情

主交付 FR：FR-ALERT-01、FR-EVT-01、FR-EVT-02、FR-EVT-04。Issue：[#15](https://github.com/hutong236/OpsPulse_monitor/issues/15)。任务编号 S2-02。
基线：`main` @ `e9bee61606bfb0ee81163b29ab1329e2b5367fa6`（Alertmanager inbox #14 已在该提交）。
云端代理分支必须是 `hutong236-sohu-com/issue-15-alert-eventization-7927`。PR 指向 `main`，正文只使用 `Refs #15`。

本文在编码前落盘。DD-04 的批准只改 `docs/adr/README.md` 里这一项。证据节在命令和 GitHub Actions 实际跑完之后填写。

## 1. 目标

在已提交的 raw inbox 之上做事件化：迁移 `0006_alert_eventization`，worker 按短租约领取 `PENDING` raw，用可信来源和资源映射得到身份 `K`，按设计 03 §3 的 `K + startsAt` 水位推进事件、成员和时间线。列表、详情、annotations、成员和时间线走真实 API 与 Vue 页面。历史 expr 没有规则版本可核验，接口返回明确的不可用状态。DD-04 已批准：创建级别不可变，当前级别取活动成员最高严重度，同 K 不同级别隔离。

## 2. FR 映射

| 项 | 本分支 |
|---|---|
| FR-ALERT-01 | 列表按级别、状态、来源、关键字过滤，默认 P1 在前 |
| FR-EVT-01 | 详情给出级别、状态、重复次数、alertname、fingerprint、labels、资源 |
| FR-EVT-02 | annotations 只读；expr 返回 `UNAVAILABLE` / `HISTORICAL_EXPR_UNVERIFIED`，不把注解里的文本当成已验证表达式 |
| FR-EVT-04 | 时间线按 seq 展示创建、再次触发、合并、恢复、关闭后仍活动 |
| FR-ALERT-02/03/04/06 的认领关闭聚合 | 不做。S4 |
| 通知 | 不写通知任务。S5 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。

## 3. 范围

- Alembic `0006_alert_eventization`：`alert_identities`、`alert_events`、`alert_event_members`、`alert_timelines`，以及幂等账本 `alert_raw_outcomes`。
- raw 增加指向事件和资源的可空外键；放宽“资源必须为空”的检查，但 `rule_version_id` 仍必须为空。`receipt_scope_id` 触发器保持不改。
- `backend/app/domains/alert/` 做规范化、水位和查询。领域层不导入 HTTP。
- Worker 每个 tick 领取并处理 raw。失败按 1/5/30/120/600 秒退避，耗尽后 `DEAD_LETTER`。
- 授权重放仍更新同一行，不新建 raw，不改 `received_at`。已提交的结果由账本原样恢复，不新增事件或成员。
- API、OpenAPI、生成的 TypeScript，以及 `/alerts` 与 `/alerts/:eventId`。

## 4. 非目标

不实现 5 分钟最小聚合、认领、派单、关闭、人工告警、健康重算和外发通知。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不把 D01–D10、DD-01–DD-03、DD-05–DD-10 标成 Accepted。不合并，不关闭 Issue #15。

## 5. 依赖与已批准决定

S2-01（#14）已在基线。迁移从 `0005_alertmanager_webhook_inbox` expand。

DD-04（Accepted，hutong236，2026-12-18）：

- `created_severity` 只在插入事件时写入，触发器拒绝更新。
- `current_severity` 是该事件当前 `ACTIVE` 成员里最高的一级。没有活动成员时保持原值。
- 同一 `(source_key, identity_key)` 上，已经绑定的级别与新 raw 的规范化级别不同：raw 进 `QUARANTINE`，原因 `severity_conflict`，不改水位、不改已有事件。
- 无法识别的级别继续使用 inbox 已落入的 P2，保留 `original_severity`，成员和事件打 `severity_anomaly`。这不是把已绑定级别改成另一级。

D02 仍是 Proposed，因此本分支默认不聚合：无水位的 firing 一律新建事件，不锁聚合键。

## 6. 架构与水位

领取使用已有 `FOR UPDATE SKIP LOCKED`，只取 `bucket = PENDING` 且到期的行，写短租约。处理事务里再次锁 raw，租约令牌不一致则直接返回。

锁顺序：raw → `INSERT identity ON CONFLICT DO NOTHING` → `SELECT identity FOR UPDATE` → 相关事件 `FOR UPDATE`。不先锁事件再锁身份。

`source_key` 按当前绑定重新解析为 Prometheus 逻辑来源 ID。对不上、缺失且不能唯一推断、或 AM 已停用/隔离，则隔离，不猜测。资源先认 `platform_resource_id`（必须属于该来源的未删除映射），再精确 `job/instance`，再非空 selector 的唯一命中。零命中是待绑定事件（`resource_id` 空，`mapping_state = PENDING_BIND`）。多命中或与可信 ID 矛盾则 `resource_conflict`，不建事件。

有 fingerprint 时 K 就是该指纹，不再重算。没有指纹时，K 是规范化 JSON 的 SHA-256：排序后的标签（去掉 `display_name`、`resource_name`、`summary`、`description`）、alertname，以及稳定资源 ID；未知映射用标签摘要，不使用资源显示名。代次只比较 `starts_at_exact`（含纳秒），不用 `endsAt` 或接收时间。

| 条件 | raw.bucket | 事件 |
|---|---|---|
| 无水位 + firing | NEW_EVENT | 新 FIRING，repeat 0，时间线 NEW_EVENT |
| 无水位 + resolved | RESOLVED | 不建事件，成员 RESOLVED |
| 代次小于水位 | STALE | 不改事件 |
| 同代次已 RESOLVED + firing | STALE | 不重新触发 |
| 同代次 ACTIVE + firing，事件 FIRING/PROCESSING | MERGED | repeat+1，last_firing 取较晚的接收时间 |
| 同代次 ACTIVE + firing，事件 CLOSED | CLOSED_ACTIVE | 不增 repeat，只更新成员 last_seen |
| 同代次 ACTIVE + resolved | RESOLVED | 成员 RESOLVED；活动事件已无 ACTIVE 成员则 RECOVERED；CLOSED 只改成员 |
| 同代次已 RESOLVED + resolved | RESOLVED | 无生命周期副作用 |
| 新代次 firing，旧事件 FIRING/PROCESSING | MERGED | 旧成员 SUPERSEDED，新成员挂原事件，保留 owner/claimed_at/created_at，repeat+1 |
| 新代次 firing，旧事件 RECOVERED/CLOSED 或水位无事件 | NEW_EVENT | 新的独立事件 |
| 新代次 resolved 先到 | RESOLVED | 旧 ACTIVE 成员 SUPERSEDED，新的无事件 RESOLVED 水位；旧活动事件没有剩余 ACTIVE 才恢复 |

三次同代次 firing 得到 repeat_count = 2。账本 `alert_raw_outcomes` 在同一事务写入。重放把已处理或死信行放回 PENDING，但不删账本；再次处理只恢复 bucket、event_id 和 resource_id。

退避：第 1 到第 5 次失败分别等待 1/5/30/120/600 秒；第 6 次失败写入 `DEAD_LETTER`。授权重放死信会把 attempts 归零。QUARANTINE 与 TEST 的重放行为保持 #14，不自动改回 PENDING。

## 7. 接口与页面

`alert.read` 与 scope 成对。没有授权返回 403；看不见的事件返回 404。列表默认 severity_rank、created_at DESC、id。

- `GET /api/v1/alerts`
- `GET /api/v1/alerts/{event_id}`
- `GET /api/v1/alerts/{event_id}/annotations`
- `GET /api/v1/alerts/{event_id}/members`
- `GET /api/v1/alerts/{event_id}/timeline`
- `GET /api/v1/alerts/quarantine`：仅全局 `raw.unbound.read`，返回隔离原因摘要，不返回完整标签

详情里的 `rule_snapshot.status` 固定为 `UNAVAILABLE`。前端 `/alerts` 与 `/alerts/:eventId` 调用这些接口，展示级别、状态、待绑定和隔离。

## 8. 文件

新增：`docs/plans/issue-15.md`，迁移 `0006_alert_eventization.py`，`backend/app/domains/alert/`，`backend/app/api/v1/alerts.py`，`alert_schemas.py`，`backend/tests/test_alert_eventization.py`，`frontend/src/domains/alerts/`，`frontend/tests/alerts-ui.test.ts`。

修改：worker、重放 SQL、路由、OpenAPI 与生成类型、迁移门禁里的 head、`test_e2e01`（表可以存在，但 202 仍然不插入事件）、README、DEVELOPMENT、ADR。

不改 `prototype/` 与原型 workflow。

## 9. 测试

真实 PostgreSQL 16：同 K 并发只建 1 个事件；较新 resolved 先到后同代次 firing 不复活；旧包不倒退；重放不增加事件或成员；同 K 级别冲突隔离且创建级别不变；未知级别保留原值并标记异常；历史 expr 不可用；死信退避后重放成功；未知来源不进事件；跨源同指纹分成两个事件。另用 Alertmanager 0.28.1 把 firing 送进 webhook，再由 worker 收成一个事件。

命令：`python scripts/ci_migrate_cycle.py`、`make ci-backend`、`make ci-frontend`。

## 10. 回退

先停 worker。`alembic downgrade 0005_alertmanager_webhook_inbox` 删除本修订的表和触发器，把 raw 上的 event_id/resource_id 清空，并把新的隔离原因改回可被 0005 约束接受的 PENDING。接收归属和 received_at 不动。事件历史会随表删除，回退前需要备份。

## 11. 证据

本地命令于 2026-12-18 在 PostgreSQL 16.16 上执行，退出码都是 0：

- `python scripts/ci_migrate_cycle.py`：输出 `migrate cycle ok`，head 为 `0006_alert_eventization`。
- `make ci-backend`：ruff 通过，pytest `123 passed`。
- `make ci-frontend`：类型、lint、`72 passed`、构建和 dist gate 通过。

GitHub Actions `Engineering CI` 的 run URL 写在 PR 正文，不在本文预填。
