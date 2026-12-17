# Issue #10 实施计划：身份、会话、RBAC 与业务范围

主交付 FR：FR-ADMIN-01。Issue：[#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)。
基线：`main` @ `9e8514c8a86acc1ac8148e1b2b691e8067c0a562`（`feat: 建立 Vue SPA 工程骨架与类型契约`）。
任务示例分支名是 `issue/10-identity-rbac-scope`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-67f9`，因此实际分支是 `hutong236-sohu-com/issue-10-identity-rbac-scope-67f9`。PR 指向 `main`，正文只使用 `Refs #10`。

本文在编码前落盘。第十节是编码前的设计自审，记录文档、契约和本计划之间已经能核对的问题，不预写测试通过结果。实测输出在实现并重新运行之后写入第十三节；写计划时该节保持为空表，避免把未执行的命令写成证据。

## 1. 目标

在已合并的后端与 Vue 骨架上交付 S0 身份基础：可逆的 PostgreSQL 迁移、Argon2id 口令、服务端会话与 CSRF、默认拒绝的 `(permission, scope)` 成对授权、五角色、用户/角色/业务范围管理、审计追加与幂等键表，以及前端真实登录、401 跳转和按权限显隐的管理页。

FR-ADMIN-01 的完整验收包含登录、角色菜单和数据范围。本分支实现该基础，但不关闭 Issue #10，也不把 FR 标成已验收。DD-02、DD-06 以及其余 ADR 保持 **Proposed**。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| FR-ADMIN-01 | 主交付。本分支提供登录、会话、五角色、用户/角色/范围与审计基础。人工评审和未批准 ADR 未完成，FR 保持未关闭 |
| FR-TECH-01 / FR-TECH-02 | 不改其主 Issue。只在既有骨架上增加契约与守卫 |
| FR-ADMIN-02 | 不实现完整审计检索。只落审计表、追加约束和按范围读取 |
| E2E-08 | 做基础：五角色落地、跨 scope 拒绝、审计员只读、禁用失效。告警/资源/拓扑深链接没有业务对象，不冒充全量 E2E-08 |
| T15 / DD-T01 / DD-T06 | 本分支的安全测试直接覆盖 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。`BACKLOG.md` 标明自己是创建时快照，本计划不改那一列状态。

## 3. 范围

- Alembic `0002_identity_rbac`：`scopes`、`users`、`roles`、`permissions`、`user_roles`、`role_permissions`、`role_scopes`、`sessions`、`audit_logs`、`idempotency_keys`。
- `backend/app/domains/identity/`、`backend/app/api/v1/`、`backend/app/core/`、引导命令。
- `backend/openapi/openapi.json` 与 `frontend/src/api/generated/openapi.ts`。
- `frontend/src/domains/admin/`、登录页、会话 store、路由守卫与菜单显隐。
- `README.md`、`DEVELOPMENT.md`、`Makefile`。

## 4. 非目标

不接企业 SSO。不把权限推迟到后续 Sprint。不实现告警、资源、规则、通知的业务对象，因此不能做那些对象上的深链接 E2E。不引入 Redis、Kafka、自建 TSDB。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不执行生产部署，不合并 `main`，不关闭 Issue。不把任何 Proposed ADR 写成已批准。不启用 RLS，也不声称应用过滤等于 RLS。

## 5. 依赖与未决项

S0-01（#8）与 S0-02（#9）已在基线中。身份表按设计 01 的 S0 迁移切片新增，不改 `0001_platform_schema`。

下列决策仍是 **Proposed**，实现只是可回退的候选，不是批准：

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| D01 / DD-01 | 继续 PostgreSQL 16 + SQLAlchemy/Alembic | Proposed |
| D08 | 五角色与 scope 在 S0 落地 | Proposed |
| DD-02 | Cookie 会话、CSRF、成对授权、epoch、候选限流与会话时限。不做 RLS | Proposed |
| DD-06 | 审计角色与业务写角色互斥，作为安全控制实现；职责分离仍待产品和安全确认 | Proposed |
| DD-08 | 幂等保留 24 小时，409 表达冲突 | Proposed |
| DD-09 | 继续现有 Vue 栈，不新增组件库 | Proposed |

文档冲突及处理：

- FRS §3 给监控管理员「用户/角色/范围」写权限。设计 07 写「不默认所有监控管理员都有 user.manage」。业务语义以 FRS 为准：系统角色 `admin` 按 FRS 矩阵种子化。更窄的委派用自定义角色，不会自动获得这组全局权限。这不把 DD-06 或设计 07 的待确认句改成已批准。
- Issue 正文写表名 `idempotency_keys`，设计 01 写 `idempotency_requests`。物理表用 Issue 要求的 `idempotency_keys`，列与设计 01 的幂等请求一致，并在迁移注释中保留设计名称。
- 设计 07 的 Cookie 名是 `__Host-opspulse` 且带 `Secure`。该前缀在本地 HTTP 上不会被浏览器保存，而本 Issue 要求 Vite HTTP 代理联调。`stage`/`prod` 使用 `__Host-opspulse` + `Secure`；`local`/`test` 使用 `opspulse_session`、`HttpOnly`、`SameSite=Lax`、`Path=/`、无 `Domain`。这是未批准环境下的传输限制，不是把 DD-02 标成 Accepted。
- 设计将会话 `user_id` 写成必填，但 `GET /auth/csrf` 需要登录前短时会话。`sessions.user_id` 可空，并用 `CHECK` 把 `BOOTSTRAP` 与 `USER` 分开。
- 设计路由表没有单独的改密操作，Issue 又要求改密后会话失效。增加 `POST /api/v1/admin/users/{user_id}/password`，只接受新口令，审计不记口令。
- `GET /auth/me` 返回当前 `csrf_token`。设计把该字段标成登录/初始化专用；HttpOnly Cookie 无法在刷新后被脚本读出，写请求又必须带令牌。令牌离开 Cookie 不能完成写操作。

## 6. 架构与接口

领域层放在 `backend/app/domains/identity/`，不导入 FastAPI 或 Starlette。HTTP、Cookie、Origin 在 `backend/app/api/`。口令散列在领域层，事务提交前完成，不把外部调用放进事务。

### 6.1 迁移

`0002_identity_rbac` 只追加表、索引、检查和种子，是 expand。不回填旧业务行，因为骨架没有身份数据。`downgrade` 按外键相反顺序删除这些表和审计触发器函数，保留 `platform_schema_meta` 与库内无关表。再 `upgrade` 会重新种入权限、五个系统角色和唯一隔离域。

种子：权限目录、系统角色 `duty` / `owner` / `admin` / `manager` / `auditor`、唯一 `QUARANTINE` scope。不种入用户，不写入任何口令。

`audit_logs` 上有 `BEFORE UPDATE OR DELETE` 触发器，应用账号的更新和删除会失败。这不是 WORM，超级用户仍可禁用触发器。计划不声称审计不可篡改。

### 6.2 口令、会话、CSRF、epoch

- Argon2id，参数 `m=19456,t=2,p=1`。数据库只存 PHC 字符串。
- 会话令牌与 CSRF 令牌均为至少 256 bit 随机值。库内只存 SHA-256。
- 登录成功废弃引导会话，签发新的用户会话和 CSRF。
- 每个请求检查过期、空闲、撤销、`users.enabled` 与 `auth_epoch`。不一致则 401，并撤销该行。
- 禁用、改密、角色或范围变更：同一事务 `auth_epoch` 加一并撤销该用户全部会话。旧 Cookie 立即失效。
- 写操作要求 `Origin` 命中允许列表，且 `X-CSRF-Token` 与会话摘要匹配。缺失或不匹配返回 403 `CSRF_INVALID`。GET 业务路由不要求 CSRF。
- 登录失败统一 401 `INVALID_CREDENTIAL`，文案不区分用户不存在、口令错误或已禁用。候选限流为同一用户名加来源地址每 60 秒 5 次失败，超过返回 429，不永久锁死。
- 空闲 30 分钟、绝对 8 小时，可由环境变量调整。数值是候选，不是批准后的生产基线。

引导命令：`python -m app.cli.bootstrap_admin --username --display-name`。口令只来自 `OPSPULSE_BOOTSTRAP_PASSWORD` 或 `--password-stdin`。拒绝空口令、短口令、与用户名相同的口令，以及 `admin`、`password`、`opspulse`、`changeme`、`opspulse_dev_only`。已有任何用户时拒绝再次引导。

### 6.3 成对授权与五角色

多个角色只合并各自的 `(permission, scope)` 对。角色 A 的写权限不会扩到角色 B 的 scope。全局权限在 `permissions.binding = GLOBAL`，不生成 scope 对，也不能代替某个 scope 上的对象权限。

系统角色权限按 FRS §3：

| 代码 | 名称 | 权限 |
|---|---|---|
| duty | 值班员 | 工作台/资源/告警/拓扑/报表读，认领、恢复、关闭、备注、派单、交接、人工登记，本人消息 |
| owner | 应用负责人 | 与值班员相同，范围只来自该角色绑定的 scope |
| manager | 管理层 | 上述读权限、本人消息、授权范围内审计。没有认领、关闭和管理写权限 |
| auditor | 审计员 | 只有 `audit.read` |
| admin | 监控管理员 | 值班员权限，加上接入/资源/规则/发布/拓扑/维护/联系人/策略，以及全局的渠道、用户、角色、设置、健康、死信、raw 与未绑定处理。不含 `webhook.ingest` |

隔离域不进入普通 scope 对。`audit.read` 与业务写角色不能绑到同一用户。系统角色的代码和权限不可改；范围可以重授。授予角色时，调用者必须已经持有该角色的全部权限码。最后一个仍启用且持有 `role.manage` 的用户不能被禁用或摘掉该权限。

默认拒绝。显式越权 scope 返回 403，不可见对象返回 404。

### 6.4 审计与幂等

关键成功变更与 `audit_logs` 同一事务。登录失败、CSRF 失败和已认证拒绝用独立事务记录。`before` / `after` 不含口令、令牌、散列。

`idempotency_keys` 以 `actor_key + operation + key` 唯一。同摘要重放原状态码和最小响应；异摘要 409 `IDEMPOTENCY_CONFLICT`。过期候选 24 小时。`POST /admin/users` 在带 `Idempotency-Key` 时使用该表。

### 6.5 HTTP

统一错误体继续使用 `{code, message, request_id, details}`，响应带 `X-Request-ID`。

| 方法及路径 | 成功 | 权限与失败 |
|---|---|---|
| GET `/api/v1/auth/csrf` | 200 `{csrf_token}` | Origin；写引导 Cookie |
| POST `/api/v1/auth/login` | 200 Principal + Set-Cookie | 401 / 429 |
| POST `/api/v1/auth/logout` | 204 | CSRF；撤销当前会话 |
| GET `/api/v1/auth/me` | 200 Principal | 401 |
| GET/POST `/api/v1/admin/users` | 200 分页 / 201 User | `user.manage`；重复 409 |
| GET/PATCH `/api/v1/admin/users/{user_id}` | 200 User | If-Match；缺前置条件 428，版本冲突 409 |
| PUT `/api/v1/admin/users/{user_id}/roles` | 200 User | `role.manage`；epoch 变更 |
| POST `/api/v1/admin/users/{user_id}/disable` | 200 User | 撤销会话 |
| POST `/api/v1/admin/users/{user_id}/password` | 200 User | 不回传口令；撤销会话 |
| GET/POST `/api/v1/admin/roles` | 200 分页 / 201 Role | 系统角色保护 |
| GET/PATCH `/api/v1/admin/roles/{role_id}` | 200 Role | 不能改系统角色权限 |
| PUT `/api/v1/admin/roles/{role_id}/scopes` | 200 Role | 原子替换；影响用户的会话撤销 |
| GET/POST `/api/v1/admin/scopes` | 200 分页 / 201 Scope | 不向无 `raw.unbound.read` 的调用者返回隔离域 |
| PATCH `/api/v1/admin/scopes/{scope_id}` | 200 Scope | 隔离域不可改；仍被角色绑定时不能禁用 |
| GET `/api/v1/admin/audit-logs` | 200 分页 | `audit.read` 成对过滤 |
| GET `/api/v1/admin/audit-logs/{audit_id}` | 200 Audit | 不可见 404 |

分页保持 `{items,total,page,page_size,as_of,business_timezone}`。未知字段拒绝。

### 6.6 前端

生产会话来自 `GET /api/v1/auth/me`。401 视为匿名。CSRF 只放在内存中的 Pinia 状态，不写 `localStorage` 或 `sessionStorage`。没有身份切换器，也没有本地假登录。

`/login` 是真实表单。未认证的受保护路由改去 `/login` 并携带站内 `return_to`。`/unauthenticated` 保留说明，并链接到登录页，自己不收集口令。API 客户端在非登录/引导请求收到 401 时清空会话并进入登录页。

菜单按 `(permission, scope)` 或全局权限显隐。匿名会话仍显示导航，以便沿用骨架里「点击后进入认证流程」的行为。`/settings/users`、`/settings/roles`（含业务范围）和 `/settings/audit` 使用真实页面。其余 FRS 路由继续是无数据占位，但带上权限元数据，深链接由守卫拦到登录或 403。服务端仍是权威。

落地页：审计员 `/settings/audit`；有 `dashboard.read` 的角色 `/dashboard`；只有全局用户管理时 `/settings/users`。

## 7. 文件

新增：

- `docs/plans/issue-10.md`
- `backend/migrations/versions/0002_identity_rbac.py`
- `backend/app/core/failures.py`
- `backend/app/domains/identity/` 下的目录、口令、令牌、授权、仓储、服务、引导
- `backend/app/cli/bootstrap_admin.py`
- `backend/app/api/deps.py`、`session_cookie.py`、`preconditions.py`
- `backend/app/api/v1/auth.py`、`admin.py`
- `backend/tests/test_identity_security.py`
- `frontend/src/views/LoginView.vue`
- `frontend/src/domains/admin/UsersView.vue`、`RolesView.vue`、`AuditView.vue`
- `frontend/src/app/navigation.ts`
- `frontend/tests/identity-ui.test.ts`

修改：

- `backend/app/core/config.py`、`errors.py`、`app/main.py`、`app/api/v1/router.py`
- `backend/pyproject.toml`、`backend/uv.lock`
- `backend/openapi/openapi.json`
- `backend/tests/test_migrations.py`、`test_openapi.py`
- `frontend/src/stores/session.ts`、`app/router.ts`、`app/routes.ts`、`app/guards.ts`、`app/AppLayout.vue`、`api/client.ts`、`main.ts`
- `frontend/src/views/UnauthenticatedView.vue`、`ShellView.vue`、`components/UnauthenticatedState.vue`
- `frontend/src/api/generated/openapi.ts`
- 受影响的前端测试、`Makefile`、`README.md`、`DEVELOPMENT.md`

不改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。

## 8. 数据迁移与回退

升级：`alembic upgrade head` 从 `0001` 追加 `0002`。降级到 `0001` 只删除本修订的身份表。降级到 `base` 再删除平台标记表。无关表保留。

应用回退：停 API 与 Vite，将发布指针回到本分支之前。已经写入的用户和审计会随 `downgrade` 删除；若库已有需要保留的身份数据，先备份再降级。不在生产库上执行。本环境没有生产数据。

口令算法若被评审拒绝，回退方式是停用登录并替换散列模块，不能把现有散列降级成明文。

## 9. 测试方案

先写后端安全测试并看到失败，再写迁移和服务。前端同样先改断言再接真实页面。SQLite 与 mock 数据库不能代替 PostgreSQL。

| 命令 | 期望 |
|---|---|
| Alembic `upgrade` → `downgrade base` → `upgrade`，以及 `downgrade 0001` | 表往返，无关表还在，种子在再次升级后恢复 |
| `pytest` | 含 E2E-08 基础、T15、DD-T01、DD-T06：成对授权、IDOR、禁用/改密/改角色后的旧会话 401、无 Cookie 与缺 CSRF 拒绝、审计员写操作 403、引导命令无默认口令、审计行真实入库且不能 UPDATE |
| OpenAPI 连续导出两次 | 字节相同 |
| `vue-tsc --noEmit`、ESLint、`check:types`、`vite build`、Vitest | 通过。覆盖登录、401 跳转、五角色菜单、403/409 |
| Uvicorn + Vite 代理 | 真实登录、受保护接口、401/403 与 CSRF |

第十三节在这些命令实际运行后填写输出。未执行的命令保留原因，不补造成功日志。

## 10. 编码前十维自审

### 需求

发现：FR-ADMIN-01 与 E2E-08 要求五角色、跨域拒绝和审计只读。设计 06 的多数业务页属于后续 Sprint。Issue 禁止 SSO，也禁止把权限延期。

处理：本分支只做身份、会话、范围和三个管理/审计页。其余路由保持无数据占位，但守卫使用同一权限目录。PR 使用 `Refs #10`。计划不把 FR 标成通过。

### 架构

发现：领域层若直接读 `Request`，就会依赖 HTTP。设计 01 的幂等表名与 Issue 正文不一致。

处理：领域服务只接收引擎、策略和显式参数。Cookie 与 Origin 留在 API。物理表名遵循 Issue 正文，列对齐设计 01，冲突写在第五节。

### 模块

发现：#9 的前端测试禁止口令输入、登录方法和全部权限元数据，用来阻止假登录。#10 又要求真实登录和权限显隐。

处理：保留对 `localStorage`、`switchRole`、`身份切换`、`v-html` 和原型路径的禁止。口令输入只允许出现在登录页和用户管理页。路由权限元数据改为 #10 的界面门闩，测试同步改预期。不保留本地角色开关。

### 数据库

发现：`0001` 只有平台标记。身份表若写进 `0001`，已有环境无法作为 expand 升级。设计中的 `user_id` 非空无法表达登录前会话。

处理：新修订 `0002`。引导会话使用可空 `user_id` 与 `CHECK`。审计触发器拒绝 UPDATE/DELETE。种子不含用户和口令。

### API

发现：现有 OpenAPI 只有两个探针，错误处理器按状态码填默认 `code`，表达不了 `CSRF_INVALID` 与 `INVALID_CREDENTIAL`。

处理：新增 `AppError`，显式携带状态、代码和 `details`。契约重新导出，前端类型只从生成文件引用。401、403、409 由真实路由返回。

### 安全

发现：默认口令、明文口令、把令牌放进可脚本读取的存储、多角色笛卡尔积、禁用后旧会话仍有效，都是本 Issue 的直接风险。`__Host-` Cookie 在 HTTP 联调中不可用。审计员若能叠加业务角色就会扩权。

处理：无默认口令；Argon2id；只存摘要；内存 CSRF；成对授权；epoch 加撤销；审计/写角色互斥；生产形态 Cookie 与本地 HTTP Cookie 分开并写明。登录失败文案单一。审计 JSON 去掉口令字段。不记录令牌。

### 并发

发现：重复创建用户、重复使用幂等键、以及用旧 `version` 覆盖新授权，都会产生竞态。授权变更和会话撤销必须同一事务。

处理：用户名唯一索引、幂等键唯一约束加事务咨询锁、`If-Match` 版本更新。epoch 与 `revoked_at` 在同一事务提交。外部没有 HTTP 调用，不存在持事务等待外呼的路径。

### 性能

发现：Argon2id 19 MiB 会使测试和登录比骨架探针慢。审计失败查询目前按设计索引过滤，登录限流还会读 `jsonb`。

处理：参数采用 OWASP 下限而不是更高的交互式配置。不在请求事务里做散列。S0 数据量下限流查询可接受；不为此引入 Redis。不新增前端组件库。

### 测试

发现：#8/#9 明确禁止用 SQLite 或假数据库宣称集成通过。原型浏览器 CI 不是本 Issue 的证据。

处理：测试夹具继续连接真实 PostgreSQL 16。安全用例走 HTTP 和真实表。前端用 Vitest 覆盖交互，再用 Uvicorn 与 Vite 做同域联调。第十三节只记录实际输出。

### 部署与回退

发现：没有生产批准，不能把会话时限、限流和 Cookie 安全旗标写成已定生产策略。降级会删除身份数据。

处理：默认时限和限流保持可配置，ADR 维持 Proposed。回退步骤写明备份前提。不改生产网络，不启动真实通知。

## 11. 风险

- 系统角色 `admin` 按 FRS 持有全局委派。自定义角色不会自动获得。若安全评审否决这一种子，应改种子并撤销已颁发会话，而不是在运行时放宽检查。
- 本地 HTTP Cookie 不是 `__Host-`。若该形态被误用于 HTTPS 生产，配置层以 `OPSPULSE_APP_ENV=prod` 切换；测试会检查生产形态的 Cookie 属性。
- 审计触发器挡不住数据库超级用户。
- 管理自己所属角色的范围会使当前会话失效，页面需要重新登录。这是 epoch 规则的结果。
- 尚无业务对象，跨域 IDOR 用审计记录和授权对验证，不能代替后续告警对象测试。

## 12. 验收门槛

- 迁移往返和种子检查通过。
- 安全测试覆盖第五节列出的失败语义。
- OpenAPI 与生成的 TypeScript 一致。
- 前端检查、测试和生产构建通过。
- 同域联调看到真实登录与 CSRF/401/403。
- Issue 保持打开，ADR 保持 Proposed。

## 13. 验收证据

环境：Linux，Python 3.12.3，Node v22.24.0，npm 10.9.9，PostgreSQL 16.16，uv 0.13.17。工作目录 `/agent/repos/OpsPulse_monitor`。下面是本分支实际跑过的结果，不是预写的通过记录。

### 13.1 后端

`cd backend && OPSPULSE_APP_ENV=test .venv/bin/pytest -q`：50 passed。随后补了同源 `Sec-Fetch-Site` 用例，相关两项再跑通过。`ruff check` 与 `ruff format --check` 通过。

覆盖了空库 `upgrade head` → `downgrade base` → `upgrade head`，以及 `downgrade 0001_platform_schema` 后身份表消失、平台标记表还在。种子是五个系统角色、权限目录和唯一隔离域，用户数为 0。

安全用例在真实 PostgreSQL 上通过 HTTP 执行：成对授权不跨 scope、审计日志跨 scope 为 403/404、禁用和改密后旧 Cookie 401、无 Cookie 401、缺 CSRF 或错误 CSRF 403、审计角色与业务角色同时绑定 409、管理层写范围 403、最后一个角色管理员不能禁用、引导命令拒绝空口令和 `password`，成功时库内是 `$argon2id$` 且 `m=19456`。`UPDATE audit_logs` 被触发器拒绝。

OpenAPI 连续导出一致，`export_openapi.py --check` 通过。

### 13.2 前端

`cd frontend && npm test`：11 files，60 tests passed。`vue-tsc --noEmit`、`eslint .`、`npm run check:types` 通过。`vite build` 产出：

```text
dist/index.html                   0.46 kB │ gzip:  0.30 kB
dist/assets/index-Bqg6eLei.css    1.02 kB │ gzip:  0.51 kB
dist/assets/index-C6o-MoHr.js   120.80 kB │ gzip: 45.61 kB
```

`frontend/dist/` 不提交。

### 13.3 同域联调

Uvicorn `127.0.0.1:8000` 连接本机 PostgreSQL 16 的 `opspulse` 库。Vite `127.0.0.1:5173` 代理 `/api`。直接访问 API 和经由 Vite 的结果一致：无 Cookie 的 `GET /api/v1/auth/me` 为 401 `AUTH_REQUIRED`；`GET /api/v1/auth/csrf` 为 200，`Set-Cookie` 含 `HttpOnly`、`Path=/`、`SameSite=lax`，本地没有 `Secure` 和 `Domain`；登录为 200，角色 `admin`，落地 `/settings/users`；随后 `GET /auth/me` 轮换 CSRF；不带 CSRF 的 `POST /api/v1/admin/users` 为 403 `CSRF_INVALID`；`POST /auth/logout` 为 204，再读会话为 401。响应带 `X-Request-ID`。口令没有出现在响应体里。

Headless Chrome 打开 `http://127.0.0.1:5173/settings/users`，先到 `/login?return_to=/settings/users`，提交真实表单后进入用户页。`localStorage` 为空。退出后地址是 `/login`。匿名再打开 `/dashboard` 回到 `/login?return_to=/dashboard`。同域 GET `/auth/csrf` 不带 `Origin`，浏览器发送 `Sec-Fetch-Site: same-origin`，服务端接受；`cross-site` 仍是 403。

### 13.4 未执行与未关闭项

没有执行生产部署，没有合并 `main`，没有关闭 Issue #10。DD-02、DD-06 以及其他 ADR 仍是 Proposed。告警、资源、拓扑对象不存在，因此 E2E-08 的业务深链接没有在这里冒充通过。RLS 没有启用。
