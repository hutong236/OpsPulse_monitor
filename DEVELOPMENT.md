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

回退：`make downgrade` 执行 `alembic downgrade base`。当前只有修订 `0001_platform_schema`，它只删除 `platform_schema_meta`，不删除无关表。Alembic 自己的 `alembic_version` 会留下。不要对已经含有后续业务迁移的库执行 `downgrade base`。应用回退就是停止 API 和 Worker 进程。

直接依赖里的 `psycopg` / `psycopg-binary` 元数据为 LGPL-3.0-only。这还没有许可证或 ADR 批准。若评审拒绝，回退方式是更换驱动并修改 `postgresql+psycopg://` 方案。FastAPI 0.168.1 传递依赖 `opentelemetry-api`，本骨架不配置导出端点。

仍未创建：Vue 前端（[#9](https://github.com/hutong236/OpsPulse_monitor/issues/9)）、会话与 RBAC（[#10](https://github.com/hutong236/OpsPulse_monitor/issues/10)）、后端 CI（[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11)）、Nginx、Prometheus、Alertmanager 和生产部署。

## 尚未创建的生产工程目录

~~~text
frontend/
  package.json
  src/{app,api,stores,domains,components,composables,styles}/
  tests/
deploy/{nginx,prometheus,alertmanager}/
docs/{acceptance,runbooks}/
~~~

## 工程规则

配置通过schema验证；.env.example仅占位，不提交.env；DB、API、Worker、发布适配器、渠道使用最小权限。开发/CI仅虚构数据，真实Prom/AM沙箱与mock通知隔离生产。数据库迁移一次性执行，expand/backfill/validate/contract；应用回退不直接删历史。OpenAPI机器文件随每Sprint生成并验证；前端TS客户端由契约生成/校验。生产版本与用户确认依赖ADR和治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7)。

## 实施顺序与测试

从main最新提交创建Issue分支，先Plan、后实现、验证、PR评审。S0锁定支持版本/许可证、真实DB和CI；S1～S6按PLAN垂直交付；S7～S8扩展。命令及测试矩阵以实际仓库脚本为准，记录失败/跳过原因。后端骨架测试见 `make test`，必须使用真实 PostgreSQL。原型浏览器 CI 不代替后端验收。会话、告警、通知和生产 E2E 仍未执行。ADR 全部保持 Proposed。