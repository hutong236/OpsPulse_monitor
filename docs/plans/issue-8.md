# Issue #8 实施计划：后端工程骨架与本地开发环境

主交付 FR：FR-TECH-01。Issue：[#8](https://github.com/hutong236/OpsPulse_monitor/issues/8)。
基线：`main` @ `56cff482b42ca25afd009a4acca5364f3d301268`。
实施分支：`hutong236-sohu-com/issue-8-backend-scaffold-db8d`。
任务要求的分支名是 `issue/8-backend-scaffold`。当前云端代理的分支规则要求 `hutong236-sohu-com/<name>-db8d`，因此实际分支使用平台名称。PR 指向 `main`。

本文在提交 PR 前落盘。审查结论来自当时仓库文档、首次失败的 pytest 和随后的整改，不把未观察到的问题写成审查记录。

## 1. 目标

建立可在本机真实 PostgreSQL 上启动的后端骨架：锁定 Python 与依赖、FastAPI 模块化单体、配置、统一错误体与 `request_id`、结构化日志、`/health/live` 与 `/health/ready`、Alembic 可逆迁移、独立 Worker、Compose 与 Makefile、可重复的 OpenAPI 产物。

FR-TECH-01 的验收还包括 Vue 只调用业务 API，以及五角色场景 E2E-08。那些分别属于 #9 和 #10。本 Issue 不关闭 FR-TECH-01。

## 2. 范围

- `backend/pyproject.toml` 与 `backend/uv.lock`。
- `backend/app/`：API、core、platform 领域、Worker。
- `backend/migrations/`：空库 `upgrade head`、`downgrade base`、再次 `upgrade head`。
- `backend/tests/`：真实 PostgreSQL 集成测试。
- `deploy/compose/compose.yaml`、`.env.example`、`Makefile`。
- `backend/scripts/export_openapi.py` 与 `backend/openapi/openapi.json`。
- `README.md`、`DEVELOPMENT.md` 中已经失真的运行说明。

## 3. 非目标

不实现告警、Prometheus、Alertmanager、Vue、会话鉴权、真实通知或生产部署。不引入 Redis、Kafka、微服务或自建时序库。不修改 `.github/workflows/prototype-ux.yml`。不新增后端 CI，那是 #11。不把 20 项 Proposed ADR 写成 Accepted。

## 4. 现有代码与文档差异

工作区在动手时只有文档、原型和原型浏览器 CI，没有 `backend/`。

多份文档把 main 写成 `f6329d7142ce8724443978d207f96bc53a4453dd`，并写着详细设计 PR #6 仍为 Draft、生产代码尚未实现。实际 `HEAD` 是 `56cff48`（Merge PR #35），`docs/design/` 已经在这棵树上。本计划不改写所有历史页眉。`README.md` 和 `DEVELOPMENT.md` 里会让读者以为骨架仍不存在的句子已按当前事实改写，并继续标明 ADR 未批准。

设计 01 §4 把 S0 迁移写成 scopes、identity、session、audit、idempotency。身份和会话的主 Issue 是 #10。设计 08 的开发 Compose 还包含 Prom、AM、Nginx 和通知 mock。Issue 非目标排除它们。

## 5. 受约束工程默认值

这些是本分支为了让骨架可运行而采用的默认值，不是已批准决策。

| 项 | 默认值 | 状态与回退 |
|---|---|---|
| Python | `>=3.12,<3.13`；本机 CPython 3.12.3 | 系统设计候选。回退是改 `requires-python` 并重锁 |
| PostgreSQL | 16；本机验收 16.16（Ubuntu 16.16-0ubuntu0.24.04.1） | D01/DD-01 仍为 Proposed。回退是停用该实例并改连接串 |
| 驱动 | psycopg 3.3.10，URL 方案 `postgresql+psycopg://` | 元数据许可证 LGPL-3.0-only，尚未批准。回退是更换驱动和 URL 方案 |
| ORM / 迁移 | SQLAlchemy 2.1.10、Alembic 1.20.1 | DD-01 仍为 Proposed |
| API | FastAPI 0.168.1、Pydantic 2.14.4、Uvicorn 0.58.0 | 同步引擎，不在请求路径持有外部调用 |
| Worker | 同仓库独立进程，启动后短连接检查并释放 | 无 Redis/Kafka/Celery |
| 迁移范围 | 仅 `platform_schema_meta` | 业务表留给属主 Issue |
| request_id | 仅透传 UUID，否则服务端生成 uuid4 | 兼顾 Issue 验收和日志注入 |
| 文档页面 | 代码默认关闭 `/docs` | 满足 FR-TECH-01 的生产默认；本地 `.env.example` 打开 |
| 监听 | `127.0.0.1:8000` | 不默认绑定所有网卡 |
| 时区 | 会话 `timezone=UTC`；`OPSPULSE_BUSINESS_TZ=Asia/Shanghai` | 设计候选 |

直接依赖许可证（由安装后的包元数据读出，不是记忆）：FastAPI/Pydantic/SQLAlchemy/Alembic/Mako/pytest/ruff 为 MIT；Uvicorn、Starlette、httpx2 为 BSD-3-Clause；psycopg 与 psycopg-binary 为 LGPL-3.0-only。

FastAPI 0.168.1 传递依赖 `opentelemetry-api` 1.46.2。本骨架不设置 OTEL 导出，也不把它当作新的基础设施选型。

锁定文件是 `backend/uv.lock`。`make venv` 执行 `uv sync --extra dev --frozen`。

## 6. 架构

模块化单体。领域层只做 schema 判断，不导入 FastAPI 或 Starlette。HTTP 在 `app/api`。配置、日志、错误、引擎和就绪编排在 `app/core`。API 与 Worker 各自创建连接池，池大小分别为 2 和 1，`max_overflow=0`。

就绪检查的权威是 Alembic script directory 的唯一 head，加上数据库中的 `alembic_version.version_num` 和 `platform_schema_meta` 单行。不在标记表里再存一份 revision，避免两次写入漂移。

`/health/live` 与 `/health/ready` 在 `/api/v1` 之外，使用最小 JSON。业务错误使用：

~~~json
{"code":"NOT_FOUND","message":"资源不存在","request_id":"<uuid>","details":{}}
~~~

校验失败的 `details.errors` 为 `{field, reason}` 列表。非法 JSON 返回 400 `MALFORMED_JSON`。未知字段由 `ApiModel` 拒绝。本修订的 OpenAPI 只有两个探针路径，`/api/v1` 路由器已挂上但没有业务操作。

Worker：`python -m app.worker`。`SIGTERM`/`SIGINT` 只结束循环。`--check` 在数据库和 schema 正常时返回 0，否则返回 1。当前没有任务表，停止时不会领取任务。

## 7. 文件清单

新增：

- `docs/plans/issue-8.md`
- `backend/pyproject.toml`、`backend/uv.lock`、`backend/alembic.ini`
- `backend/app/`、`backend/migrations/`、`backend/tests/`、`backend/scripts/export_openapi.py`
- `backend/openapi/openapi.json`
- `deploy/compose/compose.yaml`、`.env.example`、`Makefile`、`.gitignore`

修改：`README.md`、`DEVELOPMENT.md`。

不改：`.github/workflows/prototype-ux.yml` 和原型测试。

## 8. 数据库

修订 `0001_platform_schema`：

- 表 `platform_schema_meta(id smallint primary key, applied_at timestamptz not null default now())`
- `CHECK (id = 1)`，并插入唯一行
- `downgrade` 只 `drop_table`

空库升级后的 public 表是 `alembic_version` 和 `platform_schema_meta`。降级后只剩 `alembic_version`。测试在升级后创建 `preserve_me`，降级后该表仍在。

离线 `alembic upgrade head --sql` 被拒绝。未设置 `OPSPULSE_DATABASE_URL` 时拒绝迁移。配置只接受 `postgresql+psycopg://`，拒绝 SQLite。

## 9. API 与权限

| 方法与路径 | 成功 | 失败 |
|---|---|---|
| `GET /health/live` | 200 `{"status":"ok"}` | 不访问数据库 |
| `GET /health/ready` | 200，database 与 schema_state 都为 ok | 503。连不上时 database=down、schema_state=unknown；连上但修订不符或标记缺失时 database=ok、schema_state=incompatible |
| 其他路径 | 无业务成功响应 | 404 `NOT_FOUND`，405 `METHOD_NOT_ALLOWED`，422 `VALIDATION_ERROR`，400 `MALFORMED_JSON`，500 `INTERNAL_ERROR` |

`X-Request-ID` 只接受 UUID，并规范为小写。缺失或含换行的值由服务端生成，响应头和错误体使用同一个值。

本 Issue 没有业务写接口，也没有会话。权限模型属于 #10。骨架不提供匿名业务写入，也不伪造 RBAC。`/docs`、`/redoc`、`/openapi.json` 默认不挂载；导出脚本在进程内调用 `app.openapi()`，不依赖这些路由。

## 10. 实施中出现并已整改的问题

1. 未知时区测试首次失败。`ZoneInfoNotFoundError` 继承 `KeyError`，Pydantic 没有把它收成 `ValidationError`。校验器改为捕获后抛出 `ValueError`。
2. 首次 pytest 的 Alembic 警告写明 `version_path_separator` 已弃用。`alembic.ini` 改为 `path_separator = os`。
3. Starlette 1.10 警告 `starlette.testclient` 使用 httpx 已弃用。开发依赖改为 `httpx2`。整改后的 pytest 没有这条警告。
4. 首次运行时 `backend/openapi/openapi.json` 还不存在，契约比对失败。导出脚本生成后，连续内容一致。
5. 就绪检查若吞掉 `ProgrammingError` 后让 SQLAlchemy 在干净退出时提交，会撞上已中止的事务。捕获后先 `rollback()`，再返回 schema 不兼容。

## 11. 十项审查

### 需求

发现：FR-TECH-01 的完整验收包含 Vue 与 E2E-08，不能由本 Issue 单独关闭。文档中的 main SHA 和「代码尚未实现」与 `56cff48` 的实际树不一致。

整改：计划、README、DEVELOPMENT 和 PR 都写明骨架边界。不使用 `Closes #8`。不改 63 项 FR 的主归属。

### 架构

发现：若按设计 01 建身份表，会越过 #10。若按设计 08 把 Prom/AM 放进 Compose，会越过本 Issue 非目标。

整改：迁移只建平台标记。Compose 只有 PostgreSQL。领域代码不导入 HTTP 框架，由测试扫描源码。

### 模块

发现：为未实现领域建立空包，会让目录看起来像已经开始做告警或身份。

整改：只保留 `app/domains/platform`。`app/api/v1` 是空路由器，OpenAPI 路径断言锁定为两个探针。

### 数据库

发现：DD-01 未批准。本机最初没有 PostgreSQL。重复保存 revision 会漂移。Alembic 1.20 对分隔符配置发出弃用警告。

整改：安装并验收 PostgreSQL 16.16。revision 只认 Alembic head。修正 `path_separator`。测试覆盖空库升级、降级、再升级，以及降级不删除无关表。

### API

发现：FastAPI 默认的 404/422 体不是设计中的错误契约。设计写服务端生成 request_id，Issue 又要求透传。405 不在设计错误表里，但默认响应体会破坏统一契约。字段名 `schema` 容易和 JSON Schema 关键字混在一起。

整改：统一错误体。只透传 UUID。405 使用 `METHOD_NOT_ALLOWED`，并在本文标明这是骨架补齐，不是新的业务错误码审批。探针使用 `schema_state`。

### 安全

发现：数据库异常文本经常带连接串。500 默认栈会把内部异常带回客户端。自动读取 `.env` 或默认监听 `0.0.0.0` 会扩大暴露面。本地单角色同时做 DDL 和 DML，不是生产权限模型。psycopg 为 LGPL-3.0-only。

整改：日志只记异常类名，测试和手动探测都确认响应与日志不含占位口令。500 响应不含异常文本和 `Traceback`。配置不自动读 `.env`，`.gitignore` 忽略 `.env`。默认绑定环回地址。许可证保持未批准。

### 并发

发现：骨架没有业务写和任务租约。就绪检查与迁移重叠时可能看不到表。

整改：探针只读，连接超时和 `statement_timeout=3000` 都有上限。缺表、多 head 或修订不符都返回 503，不把半成品当成就绪。Worker 停止只退出循环。

### 性能

发现：每次探针若建立大连接池，会在故障时放大连接开销。本 Issue 没有容量数据。

整改：API 池大小 2，Worker 检查池大小 1，溢出为 0。不做压测，容量仍属于 #34。

### 测试

发现：仓库原有测试只有原型浏览器 CI。SQLite 不能代表 PostgreSQL。首次后端 pytest 是 35 通过、2 失败，另外还有 Alembic 和 Starlette 警告。

整改：失败项已修。再次执行 `pytest` 为 37 通过、无警告。测试在数据库不可用时失败，而不是 skip。没有削弱原型工作流。后端 CI 仍未建立。

### 部署与回退

发现：实施环境没有 Docker，不能诚实解析 `postgres:16` 的镜像 digest，也不能用 Compose 实际拉起。`downgrade base` 在将来有业务迁移时范围过宽。

整改：Compose 文件交付，验收改用同主版本的本机 PostgreSQL 16.16。digest 不编造。Makefile 在降级前提示当前修订范围。本修订的降级证据见下一节。应用回退是停止进程。DD-10 仍为 Proposed。

## 12. 验收证据

环境：Linux，CPython 3.12.3，PostgreSQL 16.16，工作目录 `/workspace/backend`，虚拟环境 `.venv`。占位口令只存在于本地示例配置。

### 12.1 pytest

首次：

~~~text
35 passed, 2 failed, 4 warnings
FAILED tests/test_config.py::test_rejects_unknown_timezone
FAILED tests/test_openapi.py::test_checked_in_openapi_matches_generator
~~~

整改后：

~~~text
cd /workspace/backend && OPSPULSE_APP_ENV=test .venv/bin/pytest -v --tb=line
37 passed in 7.02s
~~~

无失败、无警告。37 项覆盖配置拒绝 SQLite、错误契约、request_id 透传与生成、live/ready、空库迁移往返、Worker `--check` 与 `SIGTERM`、OpenAPI 字节一致，以及领域层不导入 HTTP。

### 12.2 空库迁移

数据库 `opspulse_evidence`，先删除并重建 `public`。

~~~text
SELECT version()
PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)

alembic upgrade head
public tables: ['alembic_version', 'platform_schema_meta']
alembic_version: 0001_platform_schema

alembic downgrade base
public tables: ['alembic_version']

alembic upgrade head
alembic current
0001_platform_schema (head)
~~~

`alembic upgrade/downgrade` 成功时没有额外输出。表和 `alembic current` 是结果证据。

### 12.3 探针、错误契约与 request_id

正常库，Uvicorn `127.0.0.1:8018`：

~~~text
GET /health/live
HTTP/1.1 200 OK
x-request-id: c869a915-e8e6-40a2-91ea-329e753da934
{"status":"ok"}

GET /health/ready
HTTP/1.1 200 OK
{"status":"ok","checks":{"database":"ok","schema_state":"ok"}}

GET /health/live
X-Request-ID: 6D83A650-FAC2-4B73-A069-AD74FE3D0A99
x-request-id: 6d83a650-fac2-4b73-a069-ad74fe3d0a99

GET /api/v1/missing
HTTP/1.1 404 Not Found
x-request-id: 87a0713d-b06b-40ba-8309-b5f8fbbbbb04
{"code":"NOT_FOUND","message":"资源不存在","request_id":"87a0713d-b06b-40ba-8309-b5f8fbbbbb04","details":{}}
~~~

数据库指向 `127.0.0.1:59999`，Uvicorn `127.0.0.1:8019`：

~~~text
GET /health/live
HTTP/1.1 200 OK
{"status":"ok"}

GET /health/ready
HTTP/1.1 503 Service Unavailable
{"status":"unavailable","checks":{"database":"down","schema_state":"unknown"}}
~~~

两份 API 日志都不含占位口令。

### 12.4 Worker

~~~text
python -m app.worker --check
worker_check_exit:0

SIGTERM 后 worker_exit:0
{"message": "worker_database_check status=ok"}
{"message": "worker_started"}
{"message": "worker_signal signal=15"}
{"message": "worker_stopped"}
~~~

### 12.5 OpenAPI

连续导出两次，并与已提交产物比较：

~~~text
1a7da07fd1dac2330bc6777ce4ec7a0f6acfb85c3c4692d05e9f7874db61f0cd  /tmp/openapi-1.json
1a7da07fd1dac2330bc6777ce4ec7a0f6acfb85c3c4692d05e9f7874db61f0cd  /tmp/openapi-2.json
1a7da07fd1dac2330bc6777ce4ec7a0f6acfb85c3c4692d05e9f7874db61f0cd  openapi/openapi.json
python scripts/export_openapi.py --check
openapi_check_exit:0
~~~

`cmp` 没有差异。

### 12.6 未执行

- `docker compose up`：环境没有 Docker。
- 镜像 digest 解析：没有 registry 拉取，不能编造。
- 后端 GitHub CI：属于 #11，本分支不新增工作流。
- 原型浏览器测试：本变更不触及 `prototype/**` 或原型工作流，按该工作流的路径过滤器不会运行。
- 业务 E2E、权限和真实 Prom/AM：不在本 Issue。

## 13. 风险与回退

- 许可证：psycopg LGPL-3.0-only 可能被拒绝。回退时替换驱动、URL 方案和锁文件，不需要保留业务数据。
- 数据库主版本：16 只是本机工程默认。生产版本仍等 D01/DD-01。
- 迁移：当前降级只删除 `platform_schema_meta`。后续 Issue 增加迁移后，不能再用无范围的 `downgrade base` 当生产回退。
- 应用：停止 Uvicorn 和 Worker 即回退到没有后端进程的状态。原型不受影响。
- 契约：`/api/v1` 尚无业务路径。#9 生成客户端时只能得到探针契约，这是预期边界。

## 14. 未决 ADR

`docs/adr/README.md` 的 D01–D10 与 DD-01–DD-10 全部仍为 Proposed。与本 Issue 直接相关、仍待人工评审的是 D01、DD-01、DD-08、DD-10。本文记录的版本、错误码补齐和 Compose 范围都是受约束默认值，批准记录为空。
