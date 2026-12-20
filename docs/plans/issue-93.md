# Issue #93 实施计划：业务范围统一按授权名称选择

Issue：[#93](https://github.com/hutong236/OpsPulse_monitor/issues/93)。分支：`issue/93-business-scope-labels`（基线 `main` @ `0dfdf46`）。PR 正文只使用 `Refs #93`。

本文在编码前落盘。评审与实测记录在实现并重新运行之后回填，不预写通过结果。

## 1. 目标

普通用户在全部业务范围下拉中看到"名称（唯一代码）"而不是裸 UUID；创建/编辑表单的业务范围从手填 UUID 改为按本人授权选择。授权与读写始终以原 scope_id 进行：目录仅提供显示信息，服务端逐对象校验不变。

## 2. FR 映射与追溯

| 项 | 归属 |
|---|---|
| 主 FR | 无。跨模块可用性修复，63 项 ISSUE_MAP 主归属不变，不新增主 Issue |
| FR-ADMIN-01 (#10)、FR-TECH-01 (#8)、FR-TECH-02 (#9)、FR-GLOBAL-01 (#22) | 语义不变：scope 仍是独立授权边界；管理目录仍要求 role.manage；不引入全局范围切换器、不改变授权规则 |
| #82 界面基线、#91 路由状态同步 | 不接管全站路由改造；保留各页已有 query 行为与确认/分页契约 |

## 3. 接口设计（已按源码走查确认）

- `Principal`（`backend/app/domains/identity/authz.py:13`）为 frozen dataclass，唯一生产构造点 `load_principal`（`repository.py:366`）。其 `scope_rows` 查询（repository.py:402）已 JOIN `scopes`，增量 SELECT `s.code, s.name` 即可在同一次身份加载中取得名称，无逐项查询、无管理分页。
- 新增 `business_scopes: tuple[BusinessScopeRef, ...] = ()` 字段（默认空元组，三处既有测试构造免改），元素为 `{id, code, name}`。
- 生成规则：仅收集 `grant_pairs` 中出现且来源为 `enabled and kind == "BUSINESS"` 的 scope，按 scope_id 去重；隔离域、禁用域、其他 kind、仅全局权限推断的域天然排除（pairs 生成条件 repository.py:438）。
- `PrincipalModel`（`backend/app/api/v1/schemas.py:26`）新增 `BusinessScopeModel {id, code, name}` 与必填 `business_scopes` 列表；`principal_payload`（`service.py:1069`）同步输出，按 code 排序。login 与 /auth/me 共用同一 payload 函数，天然一致。
- 无数据库迁移、无数据回填。`ApiModel` 为 `extra="forbid"`，仅影响请求方向；响应新增字段对旧客户端安全（旧前端忽略未知字段）。

## 4. 前端设计

- `frontend/src/stores/session.ts`：`principalToSession` 同时覆盖登录与刷新（同一函数两条路径），`SessionState` 增量 `businessScopes`。
- 新增共享模块（`frontend/src/lib/` 或 `stores/session.ts` 内导出）：`scopeLabel(name, code)`（同名显示"名称（code）"，名称为空回退 code）、按权限成对筛 grants 后关联名称的选项构造 helper；先按动作+scope_id 筛 grants，再关联目录，目录缺失不产生选项也不产生授权。
- 各页面下拉/表单按 ID 绑定 key/value（option value 仍为 scope_id），只改显示文本与选择交互；请求体、URL 参数、审计继续使用 scope_id。

## 5. 实际文件清单（实现以实际 diff 为准）

后端：

- `backend/app/domains/identity/authz.py`：`BusinessScopeRef` + `Principal.business_scopes`。
- `backend/app/domains/identity/repository.py`：`load_principal` 增量 SELECT 与收集。
- `backend/app/domains/identity/service.py`：`principal_payload` 输出 business_scopes。
- `backend/app/api/v1/schemas.py`：`BusinessScopeModel` + `PrincipalModel.business_scopes`。
- `backend/openapi/openapi.json`：`make openapi` 再生成（禁止手改）。
- 测试：`backend/tests/test_identity_security.py` 追加 business_scopes 行为用例。

前端：

- `frontend/src/api/generated/openapi.ts`：`npm run generate:types` 再生成（禁止手改）。
- `frontend/src/stores/session.ts`：会话映射与共享 helper。
- 下拉展示名称：`domains/dashboard/DashboardView.vue`、`domains/reports/ReportsView.vue`、`domains/topology/TopologyView.vue`、`domains/notifications/ConfigView.vue`、`domains/notifications/WindowsPanel.vue`。
- 手填改选择：`domains/resources/ResourcesView.vue`、`domains/rules/RulesView.vue`、`domains/integrations/IntegrationsView.vue`、`domains/resources/ResourceGroupView.vue`、`domains/maintenance/MaintenanceView.vue`。
- 名称化 scope_id 展示：`domains/alerts/ManualAlert.vue`。
- 同名区分：`domains/admin/RolesView.vue`（授权复选框）。
- 测试：`frontend/tests/` 受影响 spec 同步更新 + 共享逻辑新增用例。

## 6. 非目标

不改管理目录接口与权限（`/api/v1/admin/scopes` 仍要求 role.manage）；不改 grants/CSRF/auth_epoch 语义；不改迁移与错误码；不引入全局范围切换器或跨页偏好；不改 HTML 原型；不改审计原始 ID、机器接口与技术诊断输出；不改仅透传筛选的 AlertsView 等页面的选择器结构。

## 7. 专项审查

- 并发：名称读取发生在身份加载的单连接查询内，与授权同源同快照；改名/撤权后旧会话经 epoch/revoke 失效（既有机制，测试覆盖重新登录后反映）。
- 安全：目录按 grant_pairs 生成，伪造 scope_id 的请求仍由服务端逐对象拒绝；普通账号访问管理目录仍 403（测试断言）。无逐项查询泄漏面。
- 异常：目录整条缺失时前端提示"范围信息不可用，请刷新"，不回退裸 UUID、不静默改选；过期响应丢弃，写入中锁定上下文。
- 兼容：后端先上（新增字段），前端随后；回退先前端后后端。旧前端对新字段忽略；新前端面对旧响应按可选处理安全降级为代码显示。
- 回退：单 PR 纯增量字段与显示逻辑，`git revert` 即可；无迁移无数据回填。

## 8. 步骤

1. 提交本计划。
2. 后端失败测试先行（登录/me 一致、空/单/多/重/仅全局、禁用与隔离与改名与撤权、不泄漏）。
3. 后端实现四处 + `make openapi`；真实 PG 跑 `make test`、`make lint`、`make openapi-check`。
4. `npm run generate:types`。
5. session store + 共享 helper + 各页面改造；先补/改失败 Vitest 再实现。
6. 全量前端门禁：lint、typecheck、test、build、check:dist。
7. 浏览器走查（UAT preview + API，合成数据，普通非管理员账号），逐页验证记录回填第十节。
8. Draft PR（Refs #93），CI 与人工验收未齐保持开放。

## 9. 验收

- Issue 第 3 节入口表逐页行为达成；全库 scope_id/scopeId/grant.scope 搜索复核，遗漏入口在 PR 列出处理说明。
- 后端真实 PG 用例、前端 Vitest、门禁全绿；实际 Vue + 后端 E2E 至少覆盖一条真实写入与一条越权拒绝。
- 文档按需同步（本文件实测记录、README/DEVELOPMENT 如涉及）；Issue #93 保持 open 待验收。

## 10. 实测记录

### 实现提交（2026-12-20，分支 issue/93-business-scope-labels，基线 origin/main @ debb332）

实现提交：`b5434cf`（后端）、`4c3f45d`（前端）。Plan 原提交因并行会话重置工作区丢失，已从 reflog 恢复为 `f024fb0` 并 rebase 到最新 origin/main（#95 合入后的 debb332，纯前端批次，与本项无文件冲突）。

后端（真实 PostgreSQL，backend/.venv/bin/pytest）：

- 先补失败测试（`test_business_scopes_*` 三例 KeyError 红灯），再实现 `BusinessScopeRef`/`Principal.business_scopes`、`load_principal` 增量 SELECT、`principal_payload` 输出、`BusinessScopeModel`。
- test_identity_security.py 16 例全过：登录与 /auth/me 一致、空/单/多/跨角色去重/同名、仅全局与无授权为空、隔离域不进目录、禁用域退出目录、改名后反映新名称、角色收回授权后 grants 与目录同步收紧、未授权账号管理目录 403 与伪造写入 403、可写账号真实创建资源 201、只读账号写入 403。
- test_openapi.py 5 例全过（openapi.json 已重新导出）；全量 267 passed / 26 failed，失败集与 main 本地基线完全一致（本机无 promtool/真实服务的 26 例已知失败）。
- `make lint`（ruff check + format）通过。

前端：

- `npm run generate:types` 再生成；`npm run check:types` ok；`vue-tsc --noEmit` 通过；`eslint .` 0 error；`vite build` + `check:dist` ok；`npm test` 31 文件 153 用例全过（含新增 scopes.test.ts 7 例、session 映射 2 例、dashboard 下拉 option/目录缺失提示 2 例、rules 编辑回显锁定断言）。
- 受影响的 11 个测试夹具补 `businessScopes` 注入；integrations 两例补 session 注入与 select 定位；断言未削弱。

浏览器走查（UAT：API :8000 本分支代码重启 + preview :4173 最新 dist，hash index-CLCfSae7.js；合成账号 issue93.walk 绑定 UAT 业务域的 dashboard/report/topology/resource×2/rule/maintenance 授权）：

- 登录后工作台"业务范围"下拉显示「UAT 业务域」，摘要/趋势/最新告警正常加载；刷新后保持名称。
- 报表页下拉名称、统计卡片与多维下钻正常；事件下钻区显示"没有权限"（该账号无 alert.read，符合权限矩阵）。
- 资源监控登记表单为下拉（option 文本「UAT 业务域」、value 为授权 UUID）；真实写入 `issue93-walk-node` 成功，API 复核 scope_id 归属正确。
- 资源分组页、维护窗口页范围选择均显示名称；规则页新建草稿下拉名称、非编辑态可选。
- 通知策略页"没有权限"（无 policy.manage，符合权限矩阵；通知下拉逻辑由 Vitest 覆盖）。
- 越权深链 `/dashboard?scope_id=<未授权域>`：选项不注入该域，回落授权范围，无名称泄漏。
- 未执行：通知下拉在浏览器验证（UAT 无 policy.manage 授权账号）；规则编辑回显锁定在浏览器实测（UAT 当前范围无既有规则），由 Vitest disabled 断言覆盖。

遗留与说明：

- 走查后合成账号 `issue93.walk`、角色 `issue93.walk` 与资源 `issue93-walk-node` 保留在 UAT 库供人工验收复用；不需要时可经管理界面禁用/删除。
- 走查期间发现并行会话重置本仓库工作区导致一次未提交改动丢失，已全部重做并小步提交；合并前请确认无其他会话同时操作本仓库。
