# Issue #18 实施计划：告警处置、聚合、认领与源残留

主交付 FR：`FR-ALERT-02`、`FR-ALERT-03`、`FR-ALERT-04`、`FR-ALERT-05`、`FR-ALERT-06`、`FR-EVT-03`、`FR-EVT-05`。
Issue：[#18](https://github.com/hutong236/OpsPulse_monitor/issues/18)。任务编号：`S4-01`。
基线：`main` @ `f10165d2b09525b73be9d79e75d86c23223ffda3`。
实施分支：`issue-18-s4-01-alert-disposal`。PR 指向 `main`，正文仅使用 `Refs #18`。

---

## 1. 目标

在已完成事件化（#15）与规则发布快照（#17）的基线上，交付完整的告警处置闭环：
1. 数据库迁移 `0009_alert_disposal`：扩展 `alert_events`（`aggregation_key`、`source_still_firing`、`close_reason` 约束与筛选索引），新增 `aggregation_locks`、只增表 `alert_notes`、持久化通知意图出箱表 `alert_notification_intents`，并为 `alert_timelines` / `alert_notes` 增加数据库级只增保护触发器。
2. 领域引擎与硬不变量：
   - **D02 显式固定 5 分钟同域聚合**：默认不聚合；显式配置聚合标签且已绑定资源的同域事件按 `[event.created_at, event.created_at + 5min)` 固定窗口在数据库行锁保护下合并，严格同 `scope_id`，绝不跨 scope；部分成员恢复按 `DD-04` 重算 `current_severity`，有剩余活跃成员时不得提前关闭/恢复。
   - **FR-ALERT-03 并发认领**：数据库行锁 + 条件原子更新，多线程/多连接同时认领同一事件严格仅 1 人成功（200），其余返回 `409 Conflict`。
   - **FR-ALERT-04/05 指派、交接、处置备注与时间线**：严格服务端 RBAC 与 scope 隔离、校验目标人同域授权、保留首次 `claimed_at`、写审计日志与只增时间线。
   - **FR-EVT-03 确定性排查建议**：基于规则/标签/状态模板生成排查建议，API 与前端文案严禁出现“根因”或“root cause”。
   - **FR-ALERT-06 / D06 关闭原因与源残留**：关闭必须填写合法原因；源仍活跃时必须填写说明；直接关闭绝不修改源成员状态、不清除 `source_still_firing`、不伪造恢复；同代次关闭后收到重复 firing 记 `CLOSED_ACTIVE` 不重开；新代次到来建立新独立事件；严禁用维护期/超时/NO_DATA 假造恢复。
   - **FR-EVT-05 / D04 资源健康活动证据**：在告警事件化与处置事务内同步真实活动告警成员到 `resource_health.active_source_evidence` 并重算健康状态；告警真实恢复后健康状态同步变化。
   - **通知意图出箱接口**：在关键事件生命周期变更同事务写入结构化 `alert_notification_intents`（供 S5 消费），本次**不发送**任何真实外部通知，**不做**自动修复。
3. 契约与前端：完整 REST 接口、同步更新 `backend/openapi/openapi.json` 与 `frontend/src/api/generated/openapi.ts`，`frontend/src/domains/alerts/` 接入真实筛选、认领、指派/交接、备注、带原因关闭、源残留标识与排查建议，且每次写操作后刷新 `If-Match` version。

---

## 2. 需求与 FR 映射

| FR | 内容 | 本分支交付 |
|---|---|---|
| FR-ALERT-02 | 告警生命周期与多维筛选 | `GET /api/v1/alerts` 支持状态、当前/创建级别、认领人、指派人、资源、作用域、源残留/源仍活跃、时间窗筛选 |
| FR-ALERT-03 | 并发认领互斥 | `POST /api/v1/alerts/{id}/claim` 数据库级原子锁与条件更新，并发仅 1 成功其余 409 |
| FR-ALERT-04 | 指派与交接 | `POST /api/v1/alerts/{id}/assign`（仅设 `assignee_id`）与 `POST /api/v1/alerts/{id}/handover`（改 `owner_id` 保留 `claimed_at`） |
| FR-ALERT-05 | 处置备注与时间线 | `POST /api/v1/alerts/{id}/notes`、`GET /api/v1/alerts/{id}/notes`，同事务写入只增 `alert_notes` 与 `alert_timelines` |
| FR-ALERT-06 | 带原因关闭与源残留可见 | `POST /api/v1/alerts/{id}/close`，必填 `reason`，源仍活跃时保留 `source_still_firing=true` 与 `source_residual=true` |
| FR-EVT-03 | 显式 5 分钟同域聚合与排查建议 | 默认不聚合；显式标签触发固定 `[created_at, created_at+5min)` 同域聚合；`GET /api/v1/alerts/{id}/suggestions` 与详情内嵌确定性排查建议（禁用“根因/root cause”） |
| FR-EVT-05 | 资源健康活动证据联动 | `resource/evidence.py` 同步真实 `ACTIVE` 成员至 `resource_health.active_source_evidence` 并重算状态 |

已确认基线：`DD-04` 为 `Accepted`；`D02`、`D04`、`D06` 保持 `Proposed`，**禁止修改 `docs/adr/README.md`**。

---

## 3. 范围与非目标

### 范围
- Alembic 迁移 `0009_alert_disposal`（接 `0008_rule_releases`）及 `ci_migrate_cycle.py` / `test_migrations.py` 更新。
- `backend/app/domains/alert/`（`engine.py`、`repository.py`、`read.py`、新增 `disposal.py`、`suggestions.py`、`intents.py`）。
- `backend/app/domains/resource/`（`health.py`、新增 `evidence.py`）。
- `backend/app/api/v1/alerts.py`、`backend/app/api/v1/alert_schemas.py`、`backend/openapi/openapi.json`。
- `frontend/src/api/generated/openapi.ts`、`frontend/src/domains/alerts/AlertsView.vue`、`frontend/src/domains/alerts/AlertDetailView.vue`。
- 真实 PostgreSQL 16 + 真实 Alertmanager 后端测试与前端 Vitest 组件测试（覆盖 E2E-02/03/11、T12、DD-T08）。

### 非目标
- 不发送任何真实外部通知（仅落库 `alert_notification_intents` 供 S5 消费）。
- 不实现自动修复动作。
- 不修改 `prototype/`、`.github/workflows/prototype-ux.yml`、`docs/adr/README.md`。
- 不修改 `docs/ISSUE_MAP.md` 的 63 项主归属。

---

## 4. 现有代码分析

- `0006_alert_eventization.py` 已建立 `alert_identities`、`alert_events`（含 `created_severity` 不可变触发器、`owner_id`、`assignee_id`、`claimed_at`、`resolved_at`、`closed_at`、`close_reason`、`close_description`、`version`）、`alert_event_members`（含 `uq_alert_members_one_active`）、`alert_timelines`、`alert_raw_outcomes`。
- `backend/app/domains/alert/engine.py` 已实现 `K + startsAt` 水位转移与 `CLOSED_ACTIVE` / `SUPERSEDED` / `STALE` 基础逻辑，但尚无显式 5 分钟聚合、部分成员恢复重算 `current_severity`、`source_still_firing` 持久化、通知意图入箱及资源健康证据同步。
- `backend/app/domains/resource/health.py` 与 `resource/repository.py` 已具备 `active_source_evidence` JSONB 读取与优先级判定，但告警域尚未在事务内写入真实活动成员并触发重算。
- `backend/app/domains/identity/catalog.py` 已内置 `alert.read`、`alert.claim`、`alert.assign`、`alert.handover`、`alert.note`、`alert.close` 权限。
- `frontend/src/domains/alerts/` 目前为只读列表与只读详情页，尚未接入处置动作与扩展筛选。

---

## 5. 架构与模块设计

- **严格领域边界**：`backend/app/domains/` 不导入 `fastapi`/`starlette`；告警域通过 `app.domains.resource.evidence.sync_resource_health_evidence(conn, resource_id)` 在同一事务中同步资源健康，不引入 HTTP 或循环依赖。
- **锁顺序（防死锁）**：
  - 告警事件化路径：`raw_alerts FOR UPDATE` → `alert_identities FOR UPDATE` → （需要聚合时）`aggregation_locks FOR UPDATE` → `alert_events FOR UPDATE` → `resource_health FOR UPDATE`。
  - 用户处置路径：`alert_events FOR UPDATE` → （关闭时）`resource_health FOR UPDATE`。
  - 两条路径在共享锁 `alert_events` → `resource_health` 上顺序严格一致，消除死锁风险。
- **聚合键规范**：`v1|<source_key>|<scope_id>|<resource_id>|<label_name>=<label_value>|<severity>`（超长时做 SHA-256 规范哈希并保留 `scope_id` 前缀），默认空不聚合；未绑定资源不聚合；新代次从 `RECOVERED`/`CLOSED` 建立的独立事件不参与聚合；窗口严格判定 `event.created_at <= db_now < event.created_at + interval '5 minutes'`（恰满 5 分钟不合并）。
- **通知意图幂等**：`dedupe_key` 由 `(event_id, intent_type, version_or_member_id)` 确定性构造，`ON CONFLICT (dedupe_key) DO NOTHING`。

---

## 6. 预计修改文件清单

| 路径 | 变更类型 | 说明 |
|---|---|---|
| `docs/plans/issue-18.md` | 新增 | 实施计划与 10 维度审查记录 |
| `backend/migrations/versions/0009_alert_disposal.py` | 新增 | 处置、聚合锁、备注、通知意图与只增触发器迁移 |
| `backend/scripts/ci_migrate_cycle.py` | 修改 | `HEAD = "0009_alert_disposal"` 与新表校验 |
| `backend/app/domains/resource/evidence.py` | 新增 | 真实活动成员同步至 `resource_health` 并重算状态 |
| `backend/app/domains/resource/health.py` | 修改 | `age_health` 结合最新 `active_source_evidence` 判定 |
| `backend/app/domains/alert/intents.py` | 新增 | 持久化通知意图入箱与读取（不外发） |
| `backend/app/domains/alert/suggestions.py` | 新增 | 确定性规则模板排查建议（禁用“根因/root cause”） |
| `backend/app/domains/alert/disposal.py` | 新增 | 并发认领、指派、交接、备注、带原因关闭与审计 |
| `backend/app/domains/alert/engine.py` | 修改 | 显式 5 分钟同域聚合、部分恢复重算级别、`source_still_firing`、健康同步、意图入箱 |
| `backend/app/domains/alert/repository.py` | 修改 | 聚合锁查询、多维筛选、处置原子 SQL、备注/意图读写 |
| `backend/app/domains/alert/read.py` | 修改 | 扩展筛选参数、详情集成排查建议/备注、通知意图查询 |
| `backend/app/api/v1/alert_schemas.py` | 修改 | 新增处置请求/响应模型（全部继承 `ApiModel`，`extra="forbid"`） |
| `backend/app/api/v1/alerts.py` | 修改 | 新增 claim/assign/handover/notes/close/suggestions/notification-intents 路由 |
| `backend/openapi/openapi.json` | 修改 | 同步导出 OpenAPI |
| `frontend/src/api/generated/openapi.ts` | 修改 | 同步生成 TS 类型 |
| `frontend/src/domains/alerts/AlertsView.vue` | 修改 | 多维生命周期筛选与源残留标识 |
| `frontend/src/domains/alerts/AlertDetailView.vue` | 修改 | 完整处置流、`If-Match` 刷新、冲突处理、源残留告警与排查建议 |
| `backend/tests/test_migrations.py` | 修改 | 适配 `0009_alert_disposal` 迁移与保留事件/水位验证 |
| `backend/tests/test_alert_disposal.py` | 新增 | 真实 PG16 + 真实 AM 专项集成与并发测试（E2E-02/03/11、T12、DD-T08） |
| `frontend/tests/alerts-ui.test.ts` | 修改 | 补充筛选、认领、指派/交接、备注、关闭、源残留、排查建议及 `If-Match` 测试 |

---

## 7. API 契约与 RBAC / Scope 权限控制

所有写接口均强制 `If-Match`（缺失返回 `428 PRECONDITION_REQUIRED`，版本不匹配返回 `409 VERSION_CONFLICT`）及 CSRF 校验，调用者身份仅取自服务端会话：

| 接口 | 方法 | 请求体（`extra="forbid"`） | 权限（按事件 `scope_id` 成对校验） |
|---|---|---|---|
| `/api/v1/alerts` | GET | 查询参数：`scope_id`, `search`, `severity`, `created_severity`, `lifecycle`, `source`, `owner_id`, `assignee_id`, `resource_id`, `residual`, `source_still_firing`, `created_from`, `created_to`, `closed_from`, `closed_to`, `page`, `page_size` | `alert.read` |
| `/api/v1/alerts/{event_id}` | GET | — | `alert.read`（无权返回 404） |
| `/api/v1/alerts/{event_id}/claim` | POST | `{}`（可选空对象） | `alert.claim` |
| `/api/v1/alerts/{event_id}/assign` | POST | `{ assignee_id, reason? }` | `alert.assign` + 校验被指派人在同 scope 有效 |
| `/api/v1/alerts/{event_id}/handover` | POST | `{ owner_id, reason }` | `alert.handover` + 校验接手人在同 scope 具 `alert.claim` |
| `/api/v1/alerts/{event_id}/notes` | POST | `{ body }` | `alert.note` |
| `/api/v1/alerts/{event_id}/notes` | GET | `page`, `page_size` | `alert.read` |
| `/api/v1/alerts/{event_id}/close` | POST | `{ reason, description? }` | `alert.close`（源仍活跃时 `description` 必填） |
| `/api/v1/alerts/{event_id}/suggestions` | GET | — | `alert.read` |
| `/api/v1/alerts/{event_id}/notification-intents` | GET | `page`, `page_size` | `alert.read` |

---

## 8. 实施步骤

1. 落盘 `docs/plans/issue-18.md`。
2. 编写 `0009_alert_disposal.py`，更新 `ci_migrate_cycle.py` 与 `test_migrations.py`，验证 `ci_migrate_cycle.py` 通过。
3. 实现 `resource/evidence.py` 与 `resource/health.py` 联动。
4. 实现 `alert/intents.py`、`alert/suggestions.py`、`alert/disposal.py`，并扩展 `alert/engine.py`、`alert/repository.py`、`alert/read.py`。
5. 扩展 `api/v1/alert_schemas.py` 与 `api/v1/alerts.py`，导出 `backend/openapi/openapi.json`。
6. 编写 `backend/tests/test_alert_disposal.py`（真实 PG16 + 真实 AM），跑通 `make ci-backend`。
7. 同步前端类型 `make frontend-types`，实现 `AlertsView.vue`、`AlertDetailView.vue` 与 `frontend/tests/alerts-ui.test.ts`，跑通 `make ci-frontend`。

---

## 9. 测试方案与验收标准

- **迁移验证**：`ci_migrate_cycle.py` 全周期通过；专项测试验证 `0009 -> 0008 -> 0009` 不丢失已有 `alert_events` 与 `alert_identities` 水位。
- **E2E-02 / D04 / FR-EVT-05**：真实告警触发 → 资源健康变 `CRITICAL`/`WARNING`；直接关闭事件 → 源仍活跃、健康仍保持风险；收到真实 resolved → 全部成员恢复、事件 `RECOVERED`、`source_still_firing=false`、健康在新鲜正常指标下恢复 `NORMAL`。
- **E2E-03 / D02 / T12**：默认不聚合；显式聚合标签在 5 分钟内同域合并、恰满 5 分钟不合并、不同 `scope_id` 绝不合并；部分成员恢复时按 `DD-04` 重算 `current_severity` 且不提前关闭事件。
- **E2E-11 / FR-ALERT-03 / D06 / DD-T08**：多线程/多连接并发认领同一事件严格仅 1 成功其余 409；带原因关闭不清除源残留；同代次关闭后再收 firing 记 `CLOSED_ACTIVE` 不重开；新代次到来建新独立事件；无恢复证据/超时/NO_DATA 不伪造恢复。
- **FR-EVT-03**：排查建议接口与前端渲染文案严格不含“根因”或“root cause”（不区分大小写）。
- **权限与契约**：跨 scope 读写 404/403、越权指派/交接拒绝、未知字段 422、缺失 `If-Match` 428、过期版本 409。

---

## 10. 风险与回退方案

- **风险**：`alert_events` 上已有测试直接 SQL 置 `CLOSED` 未填 `close_reason`；`alert_timelines` 上新增只增触发器需确保 `TRUNCATE` 测试清理不受影响。
- **缓解**：`close_reason` 在 DB 约束合法枚举值，在应用层与 Pydantic 强制关闭接口必填；只增触发器使用 `BEFORE UPDATE OR DELETE FOR EACH ROW`（不阻塞 `TRUNCATE`），并在 `downgrade()` 先卸载触发器。
- **回退**：执行 `alembic downgrade 0008_rule_releases` 仅删除 `0009` 新增表/列/索引/触发器，**完全保留** `alert_events`、`alert_identities`、`alert_event_members` 与 `alert_timelines` 数据。

---

## 11. 10 维度专项审查与整改记录

| 维度 | 审查发现 | 整改措施 |
|---|---|---|
| 1. 需求 | 需同时覆盖默认不聚合与显式 5 分钟同域聚合，且不得修改 `docs/adr/README.md` | 仅在规则 `aggregation_label` 或显式 `aggregation_group` 标签非空且资源已绑定时聚合，ADR 状态保持 `Proposed` |
| 2. 架构 | 告警域同步资源健康易产生循环依赖 | 抽出独立 `app.domains.resource.evidence` 仅依赖 SQLAlchemy 与 `resource.health`，由 `alert` 单向调用 |
| 3. 模块 | 处置动作（认领/指派/交接/备注/关闭）若堆入 `engine.py` 会导致职责混杂 | 拆分为 `disposal.py`、`suggestions.py`、`intents.py`，`engine.py` 专注水位与聚合 |
| 4. 数据库 | 现有 `test_alert_eventization.py` 直接 SQL 更新 `CLOSED` 不带 `close_reason` | 数据库层检查 `close_reason` 合法枚举，API 与领域层强制关闭必填原因及活跃源必填说明 |
| 5. API | 写接口须统一 `If-Match` 与 `extra="forbid"`，避免前后端请求体漂移 | 全部写路由使用 `parse_if_match`，响应/请求均继承 `ApiModel` 并以 OpenAPI 生成前端类型 |
| 6. 安全 | 指派/交接可能被用于越权指向跨 scope 或已禁用用户 | 在事务内校验目标用户 `enabled=true` 且在事件 `scope_id` 拥有对应权限，否则拒绝并记审计 |
| 7. 并发 | 多人同时认领同一事件若仅用应用层判断会产生双赢 | 事务内 `SELECT ... FOR UPDATE` + `UPDATE ... WHERE version=:v AND lifecycle_status='FIRING' AND owner_id IS NULL`，并用真实多线程/多连接测试验证 |
| 8. 性能 | 多维筛选与 5 分钟聚合查询在大数据量下可能全表扫描 | 为 `(scope_id, aggregation_key, created_at, id)`（部分索引）、`(scope_id, source_still_firing, lifecycle_status)`、`(scope_id, owner_id)` 建专用索引 |
| 9. 测试 | 需同时验证真实 PG16 锁语义与真实 Alertmanager 投递，禁用 skip/xfail | 在 box 启动真实 PG16 与 Alertmanager 0.28.1，新增 `test_alert_disposal.py` 与前端 Vitest 测试覆盖全部用例 |
| 10. 部署回退 | `0009` 回退绝不能丢失事件与水位 | `downgrade()` 仅移除新增表/列/触发器，并在 `test_migrations.py` 增加数据保留断言 |
