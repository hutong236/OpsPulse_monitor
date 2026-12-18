# Issue #16 实施计划：规则草稿、阈值模板与预览校验

主交付 FR：FR-RULE-01、FR-RULE-02、FR-RULE-03、FR-RULE-04。Issue：[#16](https://github.com/hutong236/OpsPulse_monitor/issues/16)。任务编号 S3-01。
基线：`main` @ `a5aee4a17d0922d154185a4971173457fd49f8ef`（S2-02 告警事件化已合并，迁移头是 `0006_alert_eventization`）。
云端代理分支必须是 `hutong236-sohu-com/issue-16-rule-drafts-preview-8418`。PR 指向 `main`，正文只使用 `Refs #16`。

本文在编码前落盘。证据节在命令和 GitHub Actions 实际跑完之后填写，不预写通过结果。

## 1. 目标

在已合并的身份、Prometheus 接入、资源监控和告警事件化之上，交付规则草稿：可逆迁移 `0007_rule_drafts`，不可变 `rule_versions`，`rule_targets.applied_version_id` 与 `desired_version_id` 在本分支保持空。类型化 CPU/内存阈值生成确定性 PromQL，标签按现有转义规则处理。高级 PromQL 需要范围内的 `rule.promql`，没有该权限返回 403 并单独写拒绝审计。预览只读查询已授权 Prometheus，空样本明确标 `NO_DATA`。`preview_hash` 只哈希规范化草稿，供 S3-02 发布核验。Vue `/settings/rules` 使用这些真实接口。

## 2. FR 映射

| 项 | 本分支 |
|---|---|
| FR-RULE-01 | 草稿创建、编辑、版本历史与 diff。保存只追加不可变版本 |
| FR-RULE-02 | 版本写入 `severity` P1–P4，用户标签不能覆盖该字段 |
| FR-RULE-03 | 草稿启停写在新版本的 `enabled` 和 `rules.enabled_desired`。不改 `applied_version_id`。停用后不产生新 firing 要等 S3-02 真正不下发 |
| FR-RULE-04 | CPU/内存百分比阈值，比较符 `>` `>=` `<` `<=` `==`，`for_seconds` 0–86400 |
| FR-RULE-07 | 不实现发布、reload、回滚 |
| E2E-01 前半 | 预览给出 canonical expr、级别、`for`、样本或 `NO_DATA`、`preview_hash`。不走 AM 和事件 |
| E2E-10 前半 | 语法错误不写版本；已写入的 expr 不可改。逐集群回滚和 UNKNOWN 留给 #17 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。

## 3. 范围

- Alembic `0007_rule_drafts`：`rules`、`rule_versions`、`rule_targets`。版本表拒绝 UPDATE/DELETE。`downgrade` 回到 `0006_alert_eventization`。
- 权限目录增加范围权限 `rule.promql`，只默认授给系统管理员角色。`0007` 用 `ON CONFLICT DO NOTHING` 补种，避免已执行过的 `0002` 漏掉它。
- `backend/app/domains/rule/` 做模板、PromQL 安全校验、哈希、仓储、预览和服务。领域层不导入 HTTP。
- API：列表、创建、详情、编辑、版本、diff、预览。不提供 publish/validate 写配置。
- 同步 `backend/openapi/openapi.json` 与 `frontend/src/api/generated/openapi.ts`。
- `/settings/rules` 规则列表、编辑器、预览面板、版本对比。

## 4. 非目标

不实现动态基线、Prometheus 规则文件发布、reload、回滚、fence/CAS。不改 `raw_alerts.rule_version_id IS NULL` 这一约束，因此本分支不把 raw 外键接到版本表。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不改 `docs/adr/README.md` 的任何状态。不合并，不关闭 Issue #16。

## 5. 依赖与未决项

S2-02（#15）已在基线。本迁移从 `0006_alert_eventization` expand。

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| DD-04 | 不改告警级别语义，也不改 ADR 文件 | Accepted，保持不动 |
| DD-02 | 沿用会话、CSRF、`(permission, scope)`。高级 PromQL 单独成对授权 | Proposed |
| DD-07 | 不写外部配置。`applied_version_id` 留给发布 | Proposed |
| DD-08 | 428/409、机器 OpenAPI | Proposed |
| DD-09 | Vue 3 页面走生成类型 | Proposed |
| D09 | 不选生产适配器，不调用 promtool 写规则文件。promtool 只在本机校验表达式 | Proposed |

设计 01 的表名是 `alert_rules`。本 Issue 和实现范围写的是 `rules`。采用 `rules`，字段与设计 01/02/04 对齐。设计 04 的发布状态机不在本分支落地。

## 6. 架构与接口

草稿事务只插入 `rule_versions` 并更新 `rules` 的当前草稿指针、名称、`enabled_desired`、乐观锁 `version`。`rule_targets` 只增删当前目标行，两列版本指针保持 NULL。删除目标前如果任一指针已非空，返回 409，避免发布前的行被草稿删掉。

稳定 `alertname` 为 `op_` 加规则 UUID 的 32 位十六进制。`platform_rule_id` 只由服务端放入渲染标签。`platform_rule_version` 只进入 annotation。用户提交的 labels/annotations 不能使用这些保留键。

CPU/内存表达式复用资源模板的标签转义，再接比较符和 0–100 的阈值。多个资源按 job/instance 排序后用 `or` 连接。高级表达式先做括号、字符串、时长预算和保留字符检查；配置了 `promtool` 或 PATH 上存在时再跑 `promtool check rules`。校验失败不插入版本。

`preview_hash` 是规范化草稿 JSON 的 SHA-256，不含样本、时间戳和集群 epoch。同一次请求的 `content_hash` 与它相同。

预览在事务外对已授权集群做 instant query。成功且 `result` 为空时 `sample_state=NO_DATA`，不把空样本写成 0。上游失败是 `UNAVAILABLE`。查询只打向本次草稿选中的、且属于该 scope 的 Prometheus。

| 方法及路径 | 权限 | 失败 |
|---|---|---|
| GET /api/v1/rules | 范围内 `rule.manage` | 显式越权 scope 403；无权限 403 |
| POST /api/v1/rules | `rule.manage`；PROMQL 另要 `rule.promql` | 422 校验；403 拒绝高级表达式并审计 |
| GET /api/v1/rules/{id} | 对象 scope 上的 `rule.manage` | 不可见 404 |
| PATCH /api/v1/rules/{id} | 同上，If-Match | 缺 If-Match 428；版本不符 409；新版本，applied 不变 |
| GET .../versions 与 .../versions/{version_id} | 同上 | 历史快照 |
| GET .../diff | 两个版本都属于该规则 | 结构化字段 diff |
| POST /api/v1/rules/preview | 与创建相同 | 不写库 |

## 7. 文件

新增：

- `docs/plans/issue-16.md`
- `backend/migrations/versions/0007_rule_drafts.py`
- `backend/app/domains/rule/`
- `backend/app/api/v1/rule_schemas.py`
- `backend/app/api/v1/rules.py`
- `backend/tests/test_rules.py`
- `frontend/src/domains/rules/RulesView.vue`
- `frontend/tests/rules-ui.test.ts`

修改：

- `backend/app/domains/identity/catalog.py`（增加 `rule.promql`）
- `backend/app/api/v1/router.py`、`backend/app/main.py`、`backend/app/core/config.py`、`backend/app/core/errors.py`
- `backend/scripts/ci_migrate_cycle.py`、`backend/tests/test_migrations.py`、`backend/tests/test_openapi.py`
- `backend/tests/test_identity_security.py`、`backend/tests/test_prometheus_integration.py`、`backend/tests/test_resource_monitoring.py` 的清理顺序
- `backend/openapi/openapi.json`、`frontend/src/api/generated/openapi.ts`
- `frontend/src/app/router.ts`、`frontend/tests/router.test.ts`
- `README.md`、`DEVELOPMENT.md`

不改 `prototype/`、`.github/workflows/prototype-ux.yml`、`docs/ISSUE_MAP.md`、`docs/adr/README.md`。

## 8. 测试

真实 PostgreSQL 16：标签转义、单位和 `for`、越权高级 PromQL 的 403 与审计、空样本预览、草稿编辑后 applied 仍为空、版本不可更新、diff、`preview_hash` 稳定、`0007` 升级/降级。E2E-01 与 E2E-10 只覆盖前半。

命令：`python scripts/ci_migrate_cycle.py`、`make ci-backend`、`make ci-frontend`。结果写在第 9 节。

## 9. 证据

本地于 2026-12-18 在 PostgreSQL 16.16 上执行：

- `python scripts/ci_migrate_cycle.py`：输出 `migrate cycle ok`，head 为 `0007_rule_drafts`。
- `make ci-backend`：退出码 0。ruff 通过，pytest `131 passed`。
- `make ci-frontend`：退出码 0。类型检查、eslint、OpenAPI 类型核对、vitest `75 passed`、生产构建与 dist 门禁通过。

GitHub Actions 的运行地址写在 PR 正文，不在本文预填。
