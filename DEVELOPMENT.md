# DEVELOPMENT.md — 开发与联调指南

> 候选实施计划，详细设计 PR #6 @ 90fbfab03cdbea5d312f4b41a010ae845879935b；main 当前 f6329d7142ce8724443978d207f96bc53a4453dd。实际 Issue 创建日期 2026-12-17。真实用户测试、业务确认及生产审批未完成。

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

回退：`make downgrade` 执行 `alembic downgrade base`。`0002_identity_rbac` 会删除身份、会话、审计和幂等表；`0001_platform_schema` 再删除 `platform_schema_meta`。无关表会保留，Alembic 自己的 `alembic_version` 会留下。已经有身份数据时先备份。应用回退就是停止 API 和 Worker 进程。

直接依赖里的 `psycopg` / `psycopg-binary` 元数据为 LGPL-3.0-only。这还没有许可证或 ADR 批准。若评审拒绝，回退方式是更换驱动并修改 `postgresql+psycopg://` 方案。FastAPI 0.168.1 传递依赖 `opentelemetry-api`，本骨架不配置导出端点。

身份与 RBAC 的计划见 [docs/plans/issue-10.md](docs/plans/issue-10.md)。第一个管理员用 `python -m app.cli.bootstrap_admin` 创建，口令只来自 `OPSPULSE_BOOTSTRAP_PASSWORD` 或 `--password-stdin`，仓库里没有默认口令。本地 HTTP 的 Cookie 名是 `opspulse_session`；`stage`/`prod` 使用 `__Host-opspulse` 且 `Secure`。DD-02 与 DD-06 仍是 Proposed。

仍未创建：后端与前端 CI（[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11)）、Prometheus、Alertmanager 和生产部署。Issue #10 不因本分支存在而关闭。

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

`/login` 是真实登录页，CSRF 与会话只留在内存，不写入 `localStorage`。匿名访问受保护路由会进入登录页。`/settings/users`、`/settings/roles` 和 `/settings/audit` 读取真实接口；其余导航仍是无数据占位，但按权限显隐。没有身份切换。FR-TECH-02 与 FR-ADMIN-01 都未关闭。

回退：停止 Vite 或 Nginx 进程。删除本分支的 `frontend/` 与 `deploy/nginx/` 即回到只有后端骨架的树。依赖回退是恢复 `frontend/package.json` 与 `frontend/package-lock.json`。

## 尚未创建的生产工程目录

~~~text
deploy/{prometheus,alertmanager}/
docs/{acceptance,runbooks}/
~~~

## 工程规则

配置通过schema验证；.env.example仅占位，不提交.env；DB、API、Worker、发布适配器、渠道使用最小权限。开发/CI仅虚构数据，真实Prom/AM沙箱与mock通知隔离生产。数据库迁移一次性执行，expand/backfill/validate/contract；应用回退不直接删历史。OpenAPI机器文件随每Sprint生成并验证；前端TS客户端由契约生成/校验。生产版本与用户确认依赖ADR和治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7)。

## 实施顺序与测试

从main最新提交创建Issue分支，先Plan、后实现、验证、PR评审。S0锁定支持版本/许可证、真实DB和CI；S1～S6按PLAN垂直交付；S7～S8扩展。命令及测试矩阵以实际仓库脚本为准，记录失败/跳过原因。后端骨架测试见 `make test`，必须使用真实 PostgreSQL。原型浏览器 CI 不代替后端验收。会话、告警、通知和生产 E2E 仍未执行。ADR 全部保持 Proposed。