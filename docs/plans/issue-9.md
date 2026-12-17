# Issue #9 实施计划：Vue SPA 工程骨架与类型契约

主交付 FR：FR-TECH-02。Issue：[#9](https://github.com/hutong236/OpsPulse_monitor/issues/9)。
基线：`main` @ `fabdfeda39a68a0cb9af3cafe3a0594326793753`（`feat: 建立后端工程骨架与本地 PostgreSQL 环境`）。
任务示例分支名是 `issue/9-frontend-scaffold`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-431c`，因此实际分支是 `hutong236-sohu-com/issue-9-frontend-scaffold-431c`。PR 指向 `main`，正文只使用 `Refs #9`。

本文在编码前落盘。第十节是编码前的设计自审，记录的是文档、契约和本计划之间已经能核对的问题，不预写测试通过结果。实测输出在实现并重新运行之后写入第十三节；写计划时该节保持为空表，避免把未执行的命令写成证据。

## 1. 目标

建立可重复构建的 Vue 3 SPA 骨架：锁定 Node、Vue、Vite、TypeScript 与锁文件；接入 Vue Router 与 Pinia；从 `backend/openapi/openapi.json` 生成确定性 TypeScript 类型；提供同域 API 客户端，解析统一错误体 `{code, message, request_id, details}` 与 `X-Request-ID`，并区分网络失败与 `401/403/409`；提供布局、空状态、错误状态和路由鉴权守卫骨架；提供生产构建与 Nginx 同域反代配置。

FR-TECH-02 的完整验收是「路由与 FRS §2.1 导航一一对应，且路由守卫鉴权」，并与 E2E-08 的五角色场景一起验收。会话、角色和真实权限对属于 [#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)。本 Issue 只注册导航路由和守卫机制，不关闭 FR-TECH-02，也不关闭 Issue #9。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| FR-TECH-02 | 主交付。本分支提供 SPA、§2.1 路由表、守卫骨架。页面业务与五角色 E2E 未完成，FR 保持未验收 |
| FR-TECH-01 | 只消费 [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8) 已提交的探针 OpenAPI，不改后端契约 |
| FR-ADMIN-01 | 不实现。登录、用户、角色属于 #10 |
| E2E-08 | 不执行。没有真实会话 |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属。

## 3. 范围

- `frontend/`：工程、源码、生成类型、Vitest。
- `deploy/nginx/`：同域静态资源、`/api/`、`/health/`、history fallback。
- `deploy/compose/compose.yaml`：可选 `frontend` profile 的 Nginx 服务，不改变默认只启动 PostgreSQL 的行为。
- `Makefile`、`.gitignore`、`README.md`、`DEVELOPMENT.md`。

## 4. 非目标

不实现工作台、资源、告警、规则、拓扑、通知、报表、用户管理的业务功能。不新增登录表单、虚构身份切换、本地 mock 登录、localStorage 角色或假权限开关。不安装组件库和 ECharts。不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`，不把原型打进生产构建。不改 `backend/` 契约、迁移和错误码。不新增前端 CI，那是 #11。不把 20 项 Proposed ADR 写成 Accepted。不执行生产部署，不合并 `main`，不关闭 Issue。

## 5. 依赖与版本锁定

这些是为了让骨架可安装、可类型检查而选择的版本，不是已批准决策。DD-09 保持 **Proposed**。

查询日期 2026-12-17，来源是 `npm view` 的 dist-tag `latest`，再按 peer 约束下调 TypeScript。验收机 Node 为 `/home/ubuntu/.nvm/versions/node/v22.23.4/bin/node`，npm 10.9.9。

| 包 | 锁定版本 | 选择原因 |
|---|---|---|
| Node | `>=22.23.0 <23` | 本机 22.23.4。engines 拒绝 Node 23 |
| npm | 10.9.9 | 与本机一致，锁文件由该 npm 生成 |
| vue | 3.5.47 | latest，MIT |
| vue-router | 5.7.2 | latest。vite、pinia、`@pinia/colada` 在 peerDependenciesMeta 中为 optional，不安装 `@pinia/colada` |
| pinia | 4.1.1 | latest，peer `vue ^3.5.11`、`typescript >=5.6.0` |
| vite | 8.4.4 | latest |
| @vitejs/plugin-vue | 6.1.1 | 声明兼容 Vite 8 |
| typescript | 5.9.3 | latest 5.x。7.0.2 被拒绝：`openapi-typescript@7.13.0` 要求 `typescript ^5`，`typescript-eslint@8.76.0` 要求 `<6.1.0` |
| vue-tsc | 3.4.3 | peer `typescript >=5` |
| vitest | 5.1.2 | peer 含 Vite 8 |
| happy-dom | 21.0.4 | 组件测试环境 |
| @vue/test-utils | 2.6.0 | Vue 3 组件挂载 |
| openapi-typescript | 7.13.0 | 从 OpenAPI 3.1 生成类型，MIT |
| eslint | 10.17.0 | 与 typescript-eslint 8.76.0、eslint-plugin-vue 10.13.0 对齐 |
| @types/node | 22.20.8 | 与 Node 22 主版本对齐。26.x 不匹配本机运行时 |

不安装 Element Plus、Naive UI、Ant Design Vue、ECharts。设计 06 写明组件库在 S0 评审，不预设已安装版本。DD-09 的许可证和性能评审还没有批准记录。

直接依赖的许可证以安装后的包元数据为准，写入第十三节。`npm view` 阶段看到的许可证：Vue、Vue Router、Pinia、Vite、Vitest、openapi-typescript、ESLint 为 MIT，TypeScript 为 Apache-2.0。这还不是 ADR 批准。

锁文件是 `frontend/package-lock.json`。`make frontend-install` 执行 `npm ci`。

## 6. 架构与接口

浏览器只访问同域路径。Vite 开发服务器把 `/api` 与 `/health` 代理到 `127.0.0.1:8000`。生产 Nginx 做同样的反代，并用 `try_files` 回退到 `index.html`。前端不配置 Prometheus 或 Alertmanager 地址。

契约文件的实际路径是 `backend/openapi/openapi.json`。Issue 正文里的 `openapi/openapi.json` 在当前树不存在；#8 把机器契约放在 `backend/openapi/`。生成器只读这个文件，不另写一份会漂移的副本。

当前 OpenAPI 只有 `GET /health/live` 与 `GET /health/ready`。错误体还没有机器 schema。客户端按结构解析 `code/message/request_id/details`，把 `code` 保持为字符串，不手写一份与后端平行的错误码枚举。设计 06 禁止手写不一致枚举；在契约补上错误 schema 之前，手写联合类型本身就会制造第二份枚举。

### 6.1 会话

```ts
type Grant = { permission: string; scope: string };
type SessionState =
  | { status: "anonymous" }
  | { status: "authenticated"; subject: string; grants: readonly Grant[] };

interface SessionSource {
  load(): Promise<SessionState>;
}
```

生产 `SessionSource` 固定返回 `anonymous`。仓库里没有 `/auth/me`，不能假装读到了主体。Pinia 只保存这份状态，不提供 `login`、`switchRole` 或写入 localStorage 的方法。#10 用真实接口替换 `SessionSource`。测试可以传入另一个 source，产品界面没有入口调用它。

授权判断使用调用方给出的 `(permission, scope)` 成对条件。不把多个角色展开成笛卡尔积。本 Issue 的导航路由只标记 `requiresAuth`，不预填权限码；权限码目录属于 #10。守卫函数仍然接受可选 permission，供测试锁定成对匹配。路由 meta 只决定界面去向，文案写明服务端仍是权威。

### 6.2 守卫

`decideAccess(request, session)` 返回 `allow | unauthenticated | forbidden`。

- 路由不要求认证且没有 permission：allow。
- 要求认证或 permission，但会话不是 authenticated：unauthenticated。
- 已认证且 permission 没有成对 grant：forbidden。
- 已认证且只要求认证：allow，进入未交付占位页。

`return_to` 只接受单个 `/` 开头、不含 `//`、`\\`、`://` 和换行的站内路径。不把它渲染成可跳往外部的链接。未认证页不提供用户名、密码或角色控件。

### 6.3 API 客户端

`createApiClient()` 默认 origin 为空，即当前页面源。允许的 pathname 只有 `/api`、`/api/...`、`/health`、`/health/...`。用 `URL` 归一化后再判断，因此 `/api/../secret` 会被拒绝。`redirect: "manual"`，3xx 不跟随。`credentials: "same-origin"`。

非 GET/HEAD 只有在调用方提供非空 CSRF 令牌时才附加 `X-CSRF-Token`。生产令牌函数返回 `null`，客户端不生成令牌。`Idempotency-Key` 只转发调用方给出的值。

`X-Request-ID` 只接受小写 UUID。响应优先采用错误体里的合法 `request_id`，否则采用响应头。两者都非法则记为 `null`。请求头里的非法值不向后端转发。

失败分类：

| 条件 | kind |
|---|---|
| fetch 抛出网络错误、超时、调用方取消 | network |
| HTTP 401 | unauthenticated |
| HTTP 403 | forbidden |
| HTTP 409 | conflict，保留 `details` |
| 其他 HTTP | http |
| 2xx 但 JSON 不可解析，或 live 探针的 `status` 不是 `ok` | invalid_response |

GET/HEAD 在网络错误或超时时最多再试一次。调用方 AbortSignal 已取消时不重试。写方法不自动重放。HTTP 401/403/409 不重试。

`getHealthLive()` 调用 `GET /health/live`，成功体必须是 `{status: "ok"}`。

### 6.4 界面

`AppLayout` 列出 FRS §2.1 的全部路径，并写明这些入口尚未交付业务功能。匿名会话点击后进入未认证页，不进入假数据页面。

| 路径 | 名称 |
|---|---|
| `/dashboard` | 工作台 |
| `/resources` | 资源监控 |
| `/alerts` | 告警中心 |
| `/topology` | 应用拓扑 |
| `/inbox` | 消息中心 |
| `/reports` | 报表复盘 |
| `/settings/integrations` | 接入 |
| `/settings/resources` | 资源分组 |
| `/settings/rules` | 规则 |
| `/settings/releases` | 发布记录 |
| `/settings/maintenance` | 维护窗口 |
| `/settings/users` | 用户 |
| `/settings/roles` | 角色 |
| `/settings/oncall` | 值班 |
| `/settings/channels` | 渠道 |
| `/settings/notifications` | 通知策略 |
| `/settings/system` | 系统配置 |
| `/settings/health` | 运行状态 |
| `/settings/audit` | 操作审计 |

另外三个公开骨架路由：`/` 壳层，`/unauthenticated`，`/forbidden`。不注册 `/login`。设计 06 的登录页依赖 CSRF 与会话，那是 #10；本 Issue 若放一个登录表单，就会变成禁止的本地认证入口。

占位页只说明该模块未在本 Issue 交付。壳层有一个真实按钮请求 `/health/live`。壳层同时挂载空、错误、401、403、409 组件的静态预览，文案标明示例数据，不是当前会话，也不是身份开关。409 预览展示 `current_version`，并写明不会自动覆盖。组件不用 `v-html`。

设计 06 列出的 `domains/*`、DataTable、Chart 等目录不创建。#8 已经证明空领域包会被看成功能已经开工。ECharts 与业务组件留给对应 Issue。

## 7. OpenAPI 类型生成

`frontend/scripts/generate-openapi-types.mjs` 调用 `openapi-typescript`，读取 `backend/openapi/openapi.json`，覆盖 `frontend/src/api/generated/openapi.ts`。脚本去掉生成器自带的可变说明，改成固定文件头，避免日期或绝对路径破坏重复性。

`frontend/scripts/check-openapi-types.mjs` 连续生成到两个临时文件，比较它们，再比较已提交文件。任一差异使进程退出码为 1。

npm 脚本：`generate:types`、`check:types`。Makefile：`frontend-types`、`frontend-types-check`。

生成文件提交进仓库，类型检查不依赖当场联网生成。禁止手改生成文件。

## 8. 401 / 403 / 409 与空、错误状态

| 状态 | 呈现 |
|---|---|
| 空 | `role="status"`，标题和说明由调用方传入。不把空渲染成数字 0 |
| 错误 | `role="alert"`，消息、request_id、重试按钮。没有 request_id 时说明本次没有服务端编号 |
| 401 | 标题「需要身份认证」。不渲染表单，不提供继续进入原页面的按钮 |
| 403 | 标题「没有权限执行该操作」。不显示被拒绝对象的业务字段 |
| 409 | 标题「资源版本冲突」，展示 code、message、request_id 和数字型 `details.current_version`。不提供覆盖按钮 |

其他 `details` 字段不整包打印，避免把后续接口里的未脱敏内容直接铺开。

## 9. 反代与构建

`npm run build` 只执行 `vite build`。`npm run typecheck` 执行 `vue-tsc --noEmit`。Makefile 的 `frontend-build` 先类型检查再构建。产物目录 `frontend/dist/` 被现有 `dist/` gitignore 覆盖，不提交。

Vite `server.host` 为 `127.0.0.1`，端口 5173。代理：

- `/api` → `http://127.0.0.1:8000`
- `/health` → `http://127.0.0.1:8000`

`deploy/nginx/opspulse.conf`：监听 8080，静态根由部署时指向构建产物，`/api/` 与 `/health/` 反代到 `127.0.0.1:8000`，`try_files $uri $uri/ /index.html`。响应头包含 `nosniff`、`DENY`、`Content-Security-Policy`（`default-src 'self'`、`frame-ancestors 'none'`、`object-src 'none'`、`base-uri 'self'`）和 `Referrer-Policy: no-referrer`。本地 HTTP 监听不加 HSTS。HSTS 只写在 `deploy/nginx/opspulse.https-headers.conf`，供以后的 HTTPS server include，默认配置不引用它。

`deploy/nginx/opspulse.compose.conf`：同样的 location，静态根 `/usr/share/nginx/html`，上游通过变量指向 `host.docker.internal:8000`，避免在配置测试阶段解析该主机名。Compose 服务使用 profile `frontend`，镜像 `nginx:stable`，只绑定 `127.0.0.1:8080`，挂载构建产物和 compose 配置。镜像 digest 不编造。默认 `make dev-db` 不启动该服务。

构建关闭 Vite 的 module preload polyfill，避免 `index.html` 出现内联脚本而撞上 CSP。

## 10. 数据迁移

无。不改 Alembic，不新增表。

## 11. 编码前十维自审

### 需求

发现：FR-TECH-02 与 E2E-08 要求真实路由权限和五角色场景。设计 06 还要求登录页、业务组件和 Playwright。Issue 非目标禁止提前做业务页，并禁止虚构身份切换。

处理：路由表与 §2.1 对齐，守卫只做机制。登录页明确留给 #10。PR 使用 `Refs #9`。计划不把 FR 标成通过。

### 架构

发现：设计 06 的目录如果按空包建齐，会把未开工领域显示成已存在。设计 08 的 Compose 还包含 Prom、AM 和 API 镜像，本 Issue 没有这些镜像。

处理：只建壳层、API、会话、状态组件和占位路由。Compose 只追加可选 Nginx，API 仍由宿主机进程提供。前端客户端拒绝 `/api` 与 `/health` 以外的路径。

### 模块

发现：若在壳层放身份下拉或「以管理员继续」，就违反 Issue 风险项。若把权限码写死在每个路由上，会在 #10 之前发明权限目录。

处理：生产 SessionSource 恒为匿名。导航路由只有 `requiresAuth`。成对 permission 检查留在纯函数里，由测试注入。源码检索禁止 `localStorage` 认证键和身份切换文案。

### 数据库

发现：本 Issue 不需要数据库。就绪探针依赖 PostgreSQL，活探针不依赖。

处理：不改迁移。联调以 `/health/live` 为主。不把 `/health/ready` 的 503 解释成本次前端失败。

### API

发现：机器 OpenAPI 没有错误 schema，也没有 401/403/409 路径。#8 的异常处理器仍会按状态码返回统一错误体。健康探针成功时不是错误信封。生成类型若手写枚举，会和契约分叉。

处理：类型只从 OpenAPI 生成。错误解析按结构字段和 HTTP 状态，不新增后端路由来「制造」401。401/403/409 的真实响应形状由 Vitest 用与 `backend/app/core/errors.py` 相同的 JSON 字段夹具覆盖。联调记录活探针和一条真实 404 错误体。

### 安全

发现：跟随重定向可能把同域 Cookie 带到外部。整包渲染 `details` 可能泄漏后续接口字段。`return_to` 可以变成开放重定向。HSTS 加在本地 HTTP 上会钉死浏览器。CSP 若允许 `unsafe-inline`，骨架就没有兑现设计 07。错误页若用 `v-html`，request_id 可被做成 XSS。

处理：`redirect: "manual"`。`return_to` 白名单。409 只显示数字版本。HTTP 配置不含 HSTS。CSP 不用 `unsafe-inline`。组件只用文本插值。CSRF 头不自造。非法 request id 丢弃。Nginx 只绑定环回地址。

### 并发

发现：设计要求取消旧请求并避免写请求重放。骨架没有业务写页面，但客户端会被后续页面复用。

处理：调用方 AbortSignal 取消后不重试。GET 网络失败最多一次重试。POST 失败一次即抛出。壳层活探针在组件卸载时中止。不做请求序号缓存；业务页的乱序覆盖留给持有服务端数据的 Issue。

### 性能

发现：若现在装入 ECharts 或组件库，会在 DD-09 批准前扩大包体和许可证面。

处理：依赖只保留运行时 Vue、Vue Router、Pinia。构建记录产物体积。不做性能承诺，容量仍属于 #34。

### 测试

发现：仓库没有前端测试运行器。原型 Chromium 17/17 不能当作本 Issue 的证据。本环境计划开始时没有 Docker 和 Nginx。

处理：先写 Vitest，看到失败后再写实现。覆盖守卫、客户端、错误解析、request id、401/403/409 与空/错误组件、路由表、Nginx 配置文本、禁止身份开关。`vue-tsc --noEmit`、ESLint、连续两次类型生成、`vite build` 另记。Nginx 与 Compose 能跑则记录真实输出，不能跑则在第十三节写明未执行，不编造 `nginx -t` 通过。

### 部署与回退

发现：没有前端镜像 digest，也没有 API 容器。`nginx:stable` 会浮动。

处理：digest 不编造。可选 profile 不进入默认数据库流程。回退是停止 Vite 或 Nginx，并删除本分支引入的 `frontend/` 与 `deploy/nginx/`；后端与原型保持不变。锁文件回退就是恢复 `package.json` 与 `package-lock.json`。

## 12. 测试与验收方案

编码顺序：先提交本计划，再安装锁定依赖并生成类型，然后写测试并运行一次以确认失败，最后写实现并复跑。配置文件和生成类型属于工具链，不代替行为测试。

| 命令 | 期望 |
|---|---|
| `cd frontend && npm ci` | 锁文件安装成功 |
| `npm test`（实现前） | 失败，且失败原因是行为尚未实现 |
| `npm test`（实现后） | 全部通过 |
| `npm run typecheck` | `vue-tsc --noEmit` 退出码 0 |
| `npm run lint` | 退出码 0 |
| `npm run check:types` | 连续两次生成一致，且与已提交文件一致 |
| `npm run build` | `vite build` 产出 `frontend/dist/index.html` 与资源 |
| 同域联调 | 启动真实 uvicorn，Vite 代理 `GET /health/live` 返回 200 `{"status":"ok"}`；`GET /api/v1/missing` 返回 404 和统一错误体，响应头含 `X-Request-ID` |
| `nginx -t`、`docker compose` | 仅当本机有对应二进制时执行 |

浏览器检查壳层、导航进入未认证页、状态预览、活探针按钮。不把截图本身当成测试通过。

## 13. 验收证据

环境：Linux，Node v22.23.4，npm 10.9.9，nginx 1.24.0（Ubuntu），工作目录 `/agent/repos/OpsPulse_monitor`。没有 Docker 二进制，`docker compose` 未执行。后端用 `uv 0.13.17` 按锁文件安装，活探针没有连接数据库。

直接依赖许可证来自安装后的 `package.json`：Vue、Vue Router、Pinia、Vite、Vitest、vue-tsc、openapi-typescript、ESLint 及相关插件为 MIT，TypeScript 为 Apache-2.0。`npm audit` 报告 5 个 moderate，都在开发依赖 `@vue/test-utils` → `js-beautify` / `glob` / `minimatch` 链上，不进入 `vite build` 产物。没有执行 `npm audit fix --force`。

### 13.1 先失败的 Vitest

实现前桩代码返回 `not-implemented` 或空模板：

~~~text
Test Files  8 failed | 2 passed (10)
Tests  43 failed | 11 passed (54)
~~~

通过的 11 项是路由表静态名单、源码禁用词扫描，以及桩函数固定返回 allow 时碰巧满足的公开路由断言。失败项是错误解析、客户端、守卫、401/403/409 与空/错误组件。

### 13.2 实现后的 Makefile 目标

~~~text
make frontend-test
Test Files  10 passed (10)
Tests  54 passed (54)

make frontend-typecheck
vue-tsc --noEmit
退出码 0

make frontend-lint
eslint .
退出码 0

make frontend-types-check
openapi types check ok

make frontend-build
dist/index.html                   0.46 kB │ gzip:  0.30 kB
dist/assets/index-BePaVcss.css    0.80 kB │ gzip:  0.44 kB
dist/assets/index-BuYvYKSh.js   106.46 kB │ gzip: 41.34 kB
~~~

连续两次生成与已提交文件的 SHA-256 相同：

~~~text
8c5d5cdccadf681d1748484b4370808d7aa47c1dcfea5cf72f157a8c5619cc96
~~~

`cmp` 没有差异。生产 `index.html` 只有外部 `<script type="module" src="/assets/...">`，没有内联脚本。`frontend/dist/` 不提交。

### 13.3 同域联调

Uvicorn `127.0.0.1:8000`，Vite `127.0.0.1:5173`。

~~~text
GET http://127.0.0.1:8000/health/live
HTTP/1.1 200 OK
x-request-id: b37bfc47-ecf4-480d-b5fa-89a1e1582a0a
{"status":"ok"}

GET http://127.0.0.1:5173/health/live
HTTP/1.1 200 OK
x-request-id: a3a318fc-2661-4d91-bbde-faed53341e69
{"status":"ok"}

GET http://127.0.0.1:5173/api/v1/missing
X-Request-ID: 6D83A650-FAC2-4B73-A069-AD74FE3D0A99
HTTP/1.1 404 Not Found
x-request-id: 6d83a650-fac2-4b73-a069-ad74fe3d0a99
{"code":"NOT_FOUND","message":"资源不存在","request_id":"6d83a650-fac2-4b73-a069-ad74fe3d0a99","details":{}}
~~~

运行中的 API 没有 401/403/409 路由。这三种状态由 Vitest 用与 `backend/app/core/errors.py` 相同的 JSON 字段覆盖，并在浏览器里看到静态预览和真实的未认证跳转。

### 13.4 Nginx 与 Compose

普通用户直接 `nginx -t` 会因为不能写 `/run/nginx.pid`、`/var/log/nginx` 和绑定 80 而失败。用 root 可读的 pid、日志和临时目录包装后：

~~~text
nginx -t -c /tmp/nginx-root-host.conf
syntax is ok
test is successful

nginx -t -c /tmp/nginx-root-compose.conf
syntax is ok
test is successful
~~~

包装文件只为测试提供 pid 和日志路径，并 include 仓库里的两个 server 配置。本机没有 Docker，没有执行 `docker compose up`，也没有解析 `nginx:stable` 的 digest。

### 13.5 浏览器

桌面 1440 和窄屏 390 都打开了 `http://127.0.0.1:5173/`。首页显示未认证、导航和状态预览；点击「检查进程存活」显示「进程状态：ok」；点击「工作台」进入 `/unauthenticated?return_to=/dashboard`，页面没有表单。首次检查有 `/favicon.ico` 404，已补 `frontend/public/favicon.svg`。复查时控制台没有错误，`/favicon.svg` 为 200，预览标题同为 20px 的 h2。

### 13.6 未执行

- `docker compose --profile frontend up`：没有 Docker。
- 五角色 E2E、Playwright 业务旅程、真实会话登录：属于 #10 及后续验收，不在本 Issue。
- 前端 CI：属于 #11。本分支不新增工作流。
- 原型浏览器测试：未修改 `prototype/**` 或 `.github/workflows/prototype-ux.yml`。

## 14. 风险与回退

- DD-09 仍为 Proposed。评审若拒绝 Vue Router 5、Pinia 4 或 Vite 8，回退方式是替换 `package.json` 与锁文件，骨架接口保持 `createApiClient`、`decideAccess` 和生成类型路径不变。
- TypeScript 停在 5.9.3，因为生成器和 ESLint 还不接受 7.x。若后续工具链放行，单独升级并重跑 `check:types`。
- 错误码没有机器 schema。后端增删 code 时，客户端不会在编译期失败。#8 或后续 Issue 把错误体写入 OpenAPI 后，必须重新生成类型。
- 生产会话恒为匿名，已认证分支只有测试 source 能走到。这是预期，不是可用的登录系统。
- Nginx 镜像未钉 digest。没有 Docker 时不能验证拉取。
- 应用回退：停止前端进程即可。原型、后端迁移和 OpenAPI 不受影响。

## 15. 未决 ADR

`docs/adr/README.md` 的 D01–D10 与 DD-01–DD-10 全部仍为 **Proposed**。与本 Issue 直接相关、仍待人工评审的是 DD-08、DD-09、DD-10。本文的版本、未安装组件库、Nginx 未钉 digest、以及不实现登录页，都是受约束默认值，批准记录为空。
