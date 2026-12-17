# Issue #11 实施计划：工程 CI、依赖与真实数据库测试基建

主交付 FR：无。Issue：[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11)。任务编号 S0-04。
基线：`main` @ `8aa7ca7151a5f1a3c761cf3f0342285355c04397`（`feat: 身份、会话、RBAC 与业务范围`）。
任务示例分支名是 `issue/11-engineering-ci-infra`。当前云端代理要求分支使用 `hutong236-sohu-com/<name>-23e1`，因此实际分支是 `hutong236-sohu-com/issue-11-engineering-ci-infra-23e1`。PR 指向 `main`，正文只使用 `Refs #11`。

本文在编码前落盘。第十节是编码前的设计自审，记录文档、契约和本计划之间已经能核对的问题，不预写测试通过结果。实测输出在实现并重新运行之后写入第十三节；写计划时该节保持为空，避免把未执行的命令写成证据。

## 1. 目标

建立与原型 CI 分开的生产工程 CI，让本地和 GitHub Actions 执行同一套确定性命令：真实 PostgreSQL 16 上的空库迁移、回退、再迁移和重复 `upgrade head`；后端 ruff 与完整 pytest；OpenAPI 重新导出后的差异阻断；前端可复现安装、类型、lint、契约类型、Vitest 与 `vite build`；仓库秘密格式扫描；Python 与 npm 依赖漏洞和许可证门禁。记录镜像标签和核心第三方许可证，包括 `psycopg` 的 LGPL-3.0-only 待评审项。

CI 变绿只说明这些门禁在该次运行里通过。它不是生产验收，也不关闭 Issue #11。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| 主 FR | 无。S0-04 不占 63 项追溯，不提高 FR 完成数 |
| FR-TECH-01 / FR-TECH-02 / FR-ADMIN-01 | 不改其主 Issue。本分支只给已有骨架和身份实现加门禁 |
| 设计 08 / 09 | 测试环境使用 CI 临时 PostgreSQL 和虚构数据；原型 CI 不代替生产用例 |
| DD-01 / DD-08 / DD-09 / DD-10 / D01 | 继续作为实现约束引用，状态保持 Proposed |

不调整 `docs/ISSUE_MAP.md`。`BACKLOG.md` 标明自己是创建时快照，本计划不改那一列状态。

## 3. 范围

- `.github/workflows/engineering.yml`：新的生产工程工作流。
- `scripts/install-uv.sh`：按版本和 SHA256 安装 uv 0.13.17，供 CI 与本地使用。
- `Makefile`：`ci-backend`、`ci-frontend`、`ci-supply-chain`、`ci`。
- `backend/scripts/ci_migrate_cycle.py`：空库迁移循环。
- `backend/scripts/scan_secrets.py`：确定性秘密格式扫描，带阳性对照。
- `backend/scripts/check_python_audit.py`、`backend/scripts/check_python_licenses.py`。
- `backend/scripts/export_openapi.py`：不一致时输出 unified diff。
- `backend/tests/`：重复迁移、OpenAPI 漂移失败、工作流约束、扫描与许可证自测。
- `frontend/scripts/check-dist.mjs`、`check-audit.mjs`、`check-licenses.mjs`，以及 `frontend/audit-policy.json`、`frontend/tests/ci-gates.test.ts`。
- `docs/compliance/python-licenses.json`、`docs/compliance/npm-direct-licenses.json`。
- `DEVELOPMENT.md`、`README.md`、`docs/adr/README.md` 的补充说明。

## 4. 非目标

不修改 `prototype/` 与 `.github/workflows/prototype-ux.yml`。不把 CI 构建当生产验收。不关闭 Issue #11，不合并 `main`，不执行生产部署。不引入 Redis、Kafka 或自建 TSDB。不把任何 Proposed ADR 写成已批准。不钉造未解析的镜像 digest。不执行 `npm audit fix --force`。不用 `|| true` 吞掉扫描或测试失败。不把 `@vue/test-utils` 链上已披露的 moderate 漏洞静默关掉，也不把它们升格成“已接受的生产风险”。

## 5. 依赖与未决项

S0-01（#8）与 S0-02（#9）已在基线中。S0-03（#10）已合并进该 head，身份迁移 `0002_identity_rbac` 成为迁移门禁的 head。治理 #7 仍并行。本 Issue 不依赖未批准的业务语义才能做技术门禁。

下列决策仍是 **Proposed**：

| 编号 | 本分支怎么用 | 状态 |
|---|---|---|
| D01 / DD-01 | CI 与本地都使用真实 PostgreSQL 16，驱动仍是 `postgresql+psycopg://` | Proposed |
| DD-08 | 继续校验已提交的 OpenAPI 与生成的 TypeScript | Proposed |
| DD-09 | 继续现有 Vue 栈，不新增组件库 | Proposed |
| DD-10 | Compose 仍是开发候选。CI 只用数据库服务容器，不部署生产 | Proposed |
| D10 | 容量、RPO/RTO 不在本 Issue 测量 | Proposed |

镜像与许可证在第六节和第九节记录。记录不是批准。

## 6. CI 作业拓扑与最小权限

工作流名 `Engineering CI`，文件 `.github/workflows/engineering.yml`。触发 `pull_request`、`push` 到 `main`，以及 `workflow_dispatch`。三个作业并行，互不依赖原型工作流：

| 作业 | 运行器 | 做什么 |
|---|---|---|
| `backend` | `ubuntu-24.04` | `postgres:16` 服务容器、迁移循环、ruff、pytest、OpenAPI diff |
| `frontend` | `ubuntu-24.04` | `npm ci`、`vue-tsc --noEmit`、`eslint .`、`check:types`、Vitest、`vite build`、产物不含 `prototype/` |
| `supply-chain` | `ubuntu-24.04` | 秘密扫描、Python/npm 漏洞、许可证漂移 |

顶层只有：

```yaml
permissions:
  contents: read
```

作业不再声明权限，因此不能写 contents、packages、pull-requests、id-token 或 actions。不引用 `${{ secrets.* }}`。checkout 使用 `persist-credentials: false`，避免把令牌写入工作区。

不启用 Action 缓存。`actions/cache` 需要 `actions: write`，那会扩大 GITHUB_TOKEN。依赖安装每次从锁文件解析，接受更慢的作业，换最小权限。

锁定：

| 项 | 锁定值 |
|---|---|
| 运行器 | `ubuntu-24.04` |
| actions/checkout | `v4.4.0`，提交 `11d5960a326750d5838078e36cf38b85af677262` |
| actions/setup-python | `v5.6.0`，提交 `a26af69be951a213d495a4c3e4e4022e16d87065` |
| actions/setup-node | `v4.4.0`，提交 `49933ea5288caeca8642d1e84afbd3f7d6820020` |
| Python | `3.12` |
| uv | `0.13.17`，资产 `uv-x86_64-unknown-linux-gnu.tar.gz`，SHA256 `aed32e5d7f83da8d91dc5cd266791282eb2c4d0393ae825d26786d1cf72ac55c` |
| Node | `22.24.0`（满足 `package.json` 的 `>=22.23.0 <23`） |
| npm | 随该 Node 发行版，本地观察到 10.9.9；安装使用 `npm ci` 和 `package-lock.json` |
| 后端依赖 | `uv sync --extra dev --frozen`，只认 `backend/uv.lock` |

不使用 `astral-sh/setup-uv`。该 Action 默认会开缓存，和只读权限冲突。安装脚本自己校验压缩包摘要。

本地与 CI 的入口：

| 命令 | 作业 |
|---|---|
| `make ci-backend` | backend |
| `make ci-frontend` | frontend |
| `make ci-supply-chain` | supply-chain |
| `make ci` | 本地顺序执行三套 |

## 7. 真实 PostgreSQL 16 迁移门禁

CI 服务容器：

- 镜像 `postgres:16`。digest 未钉死，见第九节。
- `POSTGRES_USER=opspulse`，`POSTGRES_PASSWORD=opspulse_dev_only`，`POSTGRES_DB=opspulse`。口令与 `.env.example`、Compose 里的本地占位相同，不是生产秘密。
- 健康检查：`pg_isready -U opspulse -d opspulse`，间隔 5 秒，超时 3 秒，重试 20 次。
- 端口映射 `5432:5432`。作业通过 `127.0.0.1` 连接。

`OPSPULSE_TEST_DATABASE_ADMIN` 为 `postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432`。脚本先连维护库 `postgres`，失败再连 `opspulse`。它创建空库 `opspulse_test`、`opspulse_migrate` 和每次重建的 `opspulse_ci_cycle`。服务器版本不是 16 就失败。

对 `opspulse_ci_cycle` 的顺序：

1. `alembic upgrade head`
2. `alembic downgrade base`
3. `alembic upgrade head`
4. 再执行一次 `alembic upgrade head`

断言：第一次和第三次、第四次之后 `alembic_version` 只有 `0002_identity_rbac`，`platform_schema_meta` 与 `users` 存在，用户数为 0。`downgrade base` 之后这两个业务表不在。pytest 里的 `test_upgrade_downgrade_upgrade_roundtrip` 继续覆盖保留无关表；新增 `test_repeat_upgrade_head_is_idempotent` 覆盖重复升级。SQLite 仍然被配置拒绝。

本机没有 Docker 时，同一 Makefile 目标连接本机 PostgreSQL 16。那不是服务容器的替代声明：CI 日志才是服务容器证据。两边都拒绝非 16 的服务器版本。

## 8. 前端门禁

`make ci-frontend`：

1. `npm ci`
2. `vue-tsc --noEmit`
3. `eslint .`
4. `npm run check:types`
5. `vitest run`
6. `vite build`
7. `node scripts/check-dist.mjs`

产物检查要求 `frontend/dist/index.html` 和至少一个 `.js`。任何路径包含 `prototype`，或文件内容包含 `prototype/`，都失败。脚本先用临时目录做阳性对照：干净产物通过，含 `prototype/` 的产物必须失败。对照失败则整个命令失败，不能只检查真实产物。

## 9. 秘密、依赖与许可证

### 9.1 秘密

`backend/scripts/scan_secrets.py` 不访问外部服务，不需要令牌，公开和私有仓都能跑。它扫描仓库文本，跳过 `.git`、`.venv`、`node_modules`、`dist` 和缓存目录。命中下列格式即失败，输出只有路径、行号和规则名：

- PEM 私钥
- GitHub `ghp_` / `ghs_` / `gho_` / `ghu_` / `github_pat_`
- GitLab `glpat-`
- AWS 访问密钥 ID `AKIA` / `ASIA`
- Slack 令牌与 `hooks.slack.com/services/`
- Stripe `sk_live_` / `rk_live_`
- Google API `AIza`
- npm `npm_`
- OpenAI `sk-proj-`

`--self-test` 在临时目录写入这些格式的合成样本，确认每个规则都能命中，并确认本地占位口令 `opspulse_dev_only` 和高熵 SHA256 不会命中，然后再扫描仓库。阳性对照失败也是非零退出。这个扫描器不声称覆盖全部秘密类型；它不匹配任意高熵字符串，以免锁文件哈希造成误报。

### 9.2 漏洞

Python 使用锁定的 `pip-audit==2.10.1`（`uvx --from`），数据源是 pip-audit 默认的 PyPI 公告。分别导出 `--no-dev` 与 `--extra dev` 的锁文件需求，并加 `--strict --disable-pip`。不使用 `--ignore-vuln`。工具退出码不是 0 或 1、JSON 无法解析、或网络失败，都阻断。

生产导出必须零漏洞。含开发依赖的导出允许且只允许下面这一条 moderate，并且该包不能出现在生产导出里。修复版本是 pytest 9.0.3，超出当前 `pytest>=8.3,<9`，本分支不跨这个上界。公告描述的是 UNIX 上 pytest 临时目录名，影响测试运行器，不进入 API 运行时。

| 包 | 版本 | 公告 | 严重性 | 位置 |
|---|---|---|---|---|
| pytest | 8.4.2 | PYSEC-2026-1845 / GHSA-6w46-j5rx-g56g / CVE-2025-71176 | moderate | 开发依赖 |

集合多一个、少一个、生产导出出现 pytest，或生产依赖出现任何漏洞，都失败。编码前第一次导出漏了 `--extra dev`，当时误看成全量零漏洞；门禁以带开发 extra 的导出为准。

npm：

- `npm audit --omit=dev --json` 的 `metadata.vulnerabilities.total` 必须为 0。生产运行时依赖有任何漏洞都阻断。
- 全量 `npm audit --json` 的漏洞包集合和严重性必须与代码里写死的披露一致，并且 `frontend/audit-policy.json` 必须和这段代码一致。

编码前从本机 `npm audit` 读到的披露，全部是 moderate，且只出现在开发依赖链：

| 包 | 严重性 | 位置 |
|---|---|---|
| `@vue/test-utils` | moderate | 直接开发依赖 |
| `js-beautify` | moderate | `@vue/test-utils` 传递 |
| `editorconfig` | moderate | `js-beautify` 传递 |
| `glob` | moderate | 同上 |
| `minimatch` | moderate | 同上 |

`npm ci` 会打印 `glob@13.0.7` 的弃用警告。这是同一条开发依赖链，不是第六个独立的生产漏洞。不执行 `npm audit fix --force`。集合多一个、少一个、严重性升高，或者生产计数不为 0，都失败。公告数据库不可达也失败。

### 9.3 镜像与许可证

编码前读到的镜像标签，digest 都没有解析：

| 镜像 | 引用 | digest |
|---|---|---|
| PostgreSQL | `postgres:16` | 未钉死。实施环境没有 Docker，不能诚实查询 registry |
| Nginx | `nginx:stable`，仅 Compose profile `frontend` | 未钉死 |

CI 使用与 Compose 相同的 `postgres:16` 标签，不另造一个版本。

Python 许可证来自已安装发行版的 `License-Expression` 或 `License` 字段，不是记忆。直接依赖与待评审项：

| 包 | 版本 | 许可证 | 范围 | 评审 |
|---|---|---|---|---|
| alembic | 1.20.1 | MIT | runtime | 仅记录 |
| argon2-cffi | 25.1.0 | MIT | runtime | 仅记录 |
| fastapi | 0.168.1 | MIT | runtime | 仅记录 |
| psycopg | 3.3.10 | LGPL-3.0-only | runtime | **待评审** |
| pydantic | 2.14.4 | MIT | runtime | 仅记录 |
| pydantic-settings | 2.16.4 | MIT | runtime | 仅记录 |
| sqlalchemy | 2.1.10 | MIT | runtime | 仅记录 |
| uvicorn | 0.58.0 | BSD-3-Clause | runtime | 仅记录 |
| httpx2 | 2.18.1 | BSD-3-Clause | dev | 仅记录 |
| pytest | 8.4.2 | MIT | dev | 仅记录 |
| ruff | 0.17.7 | MIT | dev | 仅记录 |
| psycopg-binary | 3.3.10 | LGPL-3.0-only | transitive | **待评审** |
| opentelemetry-api | 1.46.2 | Apache-2.0 | transitive | 仅记录，不配置导出 |

其余锁定传递依赖的许可证在 `docs/compliance/python-licenses.json`。门禁允许的 SPDX 标识是 MIT、MIT-0、Apache-2.0、BSD-2-Clause、BSD-3-Clause、ISC、0BSD、BlueOak-1.0.0、MPL-2.0、Python-2.0、PSF-2.0、CC0-1.0、Unlicense。`OR` 只要有一个完整选项全部落在允许集内即可；`AND` 必须全部落在允许集内。`psycopg` 与 `psycopg-binary` 是唯一的具名例外，许可证必须仍是 `LGPL-3.0-only`，评审字段只写 `pending`。其他包出现 LGPL、GPL 或未知许可证就失败。快照与安装元数据不一致也失败。

npm 直接依赖在编码前的锁文件里是：Vue、Vue Router、Pinia、Vite、Vitest、vue-tsc、ESLint 及相关插件、openapi-typescript、happy-dom、`@vue/test-utils` 为 MIT；TypeScript 为 Apache-2.0。运行时直接依赖只有 Vue、Vue Router、Pinia，都是 MIT。锁文件里 288 个包都有许可证字段；MPL-2.0 来自 Vite 工具链的 `lightningcss`，不是应用运行时直接依赖。同样的允许集适用于每个锁文件条目。直接依赖还必须是精确版本，并且和锁文件里的版本一致。

这些允许集不是 ADR 批准。D01、DD-09、DD-10 仍是 Proposed。若评审拒绝 LGPL-3.0-only，回退方式是更换驱动、URL 方案和锁文件。

## 10. 编码前十维自审

### 需求

发现：Issue 要求生产工程 CI、真实 Postgres 迁移、OpenAPI 差异、前端构建、秘密和依赖扫描，同时声明 CI 不是生产验收。设计 09 把原型 CI 排除在生产用例之外。S0-04 没有主 FR。

处理：新工作流与 `prototype-ux.yml` 并列，不改原型路径。PR 使用 `Refs #11`。计划不把任何 FR 标成通过，也不改 `ISSUE_MAP` 的 63 项归属。

### 架构

发现：设计 08 的 test 环境还包含 Prom/AM。当前仓库没有这些服务，Issue 的验收条目是数据库、契约、前端构建和扫描。

处理：CI 只起 PostgreSQL 16。不在本工作流里加 Prometheus 或 Alertmanager 容器来制造“集成已覆盖”的外观。领域代码不因 CI 去依赖 HTTP。

### 模块

发现：已有 `make test`、`make openapi-check`、`npm run check:types` 分散在文档里。若 CI 另写一套命令，本地复现会分叉。

处理：作业只调用 Makefile 目标。Makefile 再调用仓库里的脚本和已有的 ruff、pytest、openapi、npm scripts。

### 数据库

发现：pytest 夹具会 `DROP SCHEMA public`，但要求 `opspulse_test` 和 `opspulse_migrate` 这两个库已经存在。官方 Postgres 镜像默认只建 `POSTGRES_DB`。重复 `upgrade head` 目前没有单独断言。

处理：迁移脚本负责建库，并在专用库上执行四步循环。pytest 新增重复升级用例。版本不是 16 就失败。不使用 SQLite。

### API

发现：`export_openapi.py --check` 已能比较字节，但失败时只有一句“不一致”，CI 日志看不到差异。

处理：失败时写 unified diff，退出码仍为 1。成功路径不改文件。测试会临时改动已提交的 OpenAPI，确认非零退出后再恢复。

### 安全

发现：缓存、`pull_request_target`、持久化 checkout 凭据、把生产秘密注入作业，都会扩大权限。`npm audit` 在存在已披露的 moderate 时退出码为 1；若用 `|| true`，新的高危也会被放过去。通用高熵扫描会误伤锁文件。

处理：只读 contents、不持久化凭据、不做缓存。漏洞门禁用策略判断退出码和 JSON，不忽略未知 ID。秘密扫描只用高置信格式，并用合成样本做阳性对照。占位口令继续只作为本地口令，不写入新的生产配置。

### 并发

发现：迁移循环和 pytest 如果共用一个库，后启动的 `DROP SCHEMA` 会干扰循环断言。重复升级必须在已经位于 head 时再跑一次。

处理：循环使用 `opspulse_ci_cycle`，每次先断开会话再删除重建。pytest 继续使用另外两个库。作业之间没有共享数据库。

### 性能

发现：Argon2id 测试和 `npm ci` 不缓存会拉长作业。启用缓存就要 `actions: write`。

处理：接受只读权限下的重复安装。不为此放宽测试，也不把超时设到足以掩盖死锁之外的过大值；各作业 `timeout-minutes: 30`。

### 测试

发现：只在文档里写“应当失败”不能证明门禁。原型浏览器 CI 不能当作本 Issue 的证据。没有 Docker 的环境不能声称已经跑了服务容器。

处理：扫描、许可证表达式、审计策略和 dist 检查都带自测，自测不通过就阻断。OpenAPI 漂移另有 pytest 和一次手工破坏。第十三节区分本机 PostgreSQL 与 GitHub 服务容器，不把未执行的容器日志写成通过。

### 部署与回退

发现：`postgres:16` 和 `nginx:stable` 会浮动。设计 08 希望 S0 锁定 digest，但没有 registry 查询就不能填写 digest。LGPL 仍可能被拒绝。

处理：标签写进计划和 ADR 补充，digest 保持空。不改 Compose 里的镜像行，避免在没拉取镜像时改动一个前端测试正在断言的字符串。回退是删除本分支的工作流和脚本，或把 Makefile 目标从分支历史里还原。应用回退仍是停止进程；`make downgrade` 会删身份表，已有数据要先备份。不部署生产。

## 11. 风险与回退

- 只读令牌不能写缓存。若 GitHub 托管运行器临时拉不到 PyPI 或 npm，作业失败，不改成跳过。
- `pip-audit` 与 `npm audit` 依赖外部公告库。公告变化会让门禁变红。处理方式是更新锁文件或更新披露集合，并在计划里改记录。不添加忽略规则来保住绿色。
- 五个 moderate 仍在开发依赖里。它们不进入生产 `vite build` 的运行时依赖声明，但测试工具链继续受影响。拒绝 LGPL 时要换驱动，而不是把许可证字段改成 MIT。
- 镜像标签浮动。回退构建是停用新工作流或还原到上一个已知提交，不是把失败的测试标成跳过。
- 秘密扫描有漏报。它不能代替人工检查真实凭证是否进过历史。阳性对照只证明规则还活着。

回退步骤：关闭或删除 `.github/workflows/engineering.yml` 即停止新作业；原型工作流不受影响。恢复依赖是还原 `backend/uv.lock` 与 `frontend/package-lock.json`。数据库回退仍用已有的 `make downgrade`。不需要数据迁移来安装这套门禁。

## 12. 验收门槛

- 本机对真实 PostgreSQL 16 执行迁移循环、pytest、OpenAPI 检查。
- 本机执行前端 `npm ci`、类型、lint、契约、Vitest、`vite build` 和 dist 检查。
- 本机执行秘密扫描、Python/npm 漏洞和许可证检查。
- 至少一项故意失败返回非零，记录输出后工作区恢复干净。
- PR 上的 `Engineering CI` 三个作业实际变绿，链接写入第十三节。
- `prototype-ux.yml` 与 `prototype/` 无差异。
- Issue #11 保持打开。全部 ADR 保持 Proposed。`psycopg` 许可证保持待评审。

## 13. 验收证据

环境：Linux，Python 3.12.3，Node v22.24.0，npm 10.9.9，uv 0.13.17，PostgreSQL 16.16（Ubuntu 16.16-0ubuntu0.24.04.1）。工作目录 `/agent/repos/OpsPulse_monitor`。本机没有 Docker，因此没有执行 `docker compose`，也没有拉取 `postgres:16` 服务容器。下面的数据库门禁连接的是本机 PostgreSQL 16，命令与 CI 的 Makefile 目标相同。GitHub 服务容器的结果在工作流跑完后补记，不在这里预写。

### 13.1 后端

`make ci-backend` 退出码 0。

迁移循环输出：

```text
postgres PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1) on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit
migrate cycle ok
```

这覆盖空库 `upgrade head`、`downgrade base`、再次 `upgrade head`，以及重复 `upgrade head`。随后 ruff check 与 ruff format --check 通过。`pytest -q` 最终 58 passed，15.14s，含迁移往返、重复升级、身份/RBAC/CSRF、OpenAPI 漂移失败用例和工作流只读权限断言。`export_openapi.py --check` 在未改动的文件上退出码 0。

### 13.2 前端

`make ci-frontend` 退出码 0。`npm ci` 成功，并打印 `glob@13.0.7` 弃用警告和 “5 moderate severity vulnerabilities”。`vue-tsc --noEmit`、`eslint .`、`openapi types check ok` 通过。Vitest：12 files，62 tests passed。运行时 stderr 有两次连到 `::1:3000` / `127.0.0.1:3000` 的 `ECONNREFUSED`；前端源码没有 3000 端口，测试进程退出码仍为 0。`vite build` 产出：

```text
dist/index.html                   0.46 kB │ gzip:  0.30 kB
dist/assets/index-Bqg6eLei.css    1.02 kB │ gzip:  0.51 kB
dist/assets/index-benPsrAx.js   120.90 kB │ gzip: 45.64 kB │ map: 929.62 kB
```

`check-dist` 输出 `dist gate ok`。对 `frontend/dist` 搜索 `prototype/` 没有命中。`frontend/dist/` 不提交。

### 13.3 秘密、漏洞与许可证

`make ci-supply-chain` 退出码 0。输出包括：

```text
secret scan ok
python audit ok (pip-audit==2.10.1; dev-disclosed=pytest)
python licenses ok; pending=psycopg,psycopg-binary
npm audit policy ok
npm licenses ok
```

`scripts/install-uv.sh` 在本机下载了 uv 0.13.17 的 x86_64 压缩包，SHA256 校验通过，`uv --version` 与 `uvx --version` 都是 0.13.17。

### 13.4 故意失败后恢复

在 `backend/openapi/openapi.json` 末尾追加一个换行后执行 `backend/.venv/bin/python backend/scripts/export_openapi.py --check`，退出码 1，stderr 开头为：

```text
OpenAPI 产物与重新生成结果不一致
--- backend/openapi/openapi.json
+++ regenerated
@@ -2751,4 +2751,3 @@
     }
   ]
 }
-
```

随后 `git checkout -- backend/openapi/openapi.json`，`git diff --exit-code -- backend/openapi/openapi.json` 退出码 0。

另用临时目录写入合成的 `ghp_` 加 36 个 `A`，执行 `scan_secrets.py --root` 该目录，退出码 1，stderr 只有：

```text
秘密扫描命中
leak.txt:1:github-pat
```

没有打印样本本身。临时目录已删除。仓库扫描 `--self-test` 仍是 `secret scan ok`。

### 13.5 未执行与未关闭项

本机没有 Docker，因此第 13.1 节的数据库证据是本机 PostgreSQL 16.16，不是服务容器。服务容器证据来自 GitHub Actions。

[Engineering CI run 50070862958](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50070862958) 在提交 `2e14bc737f101d6b423c774282f2c1e30b38e49a` 上由 `pull_request` 触发，结论 success。三个作业都是 success：

| 作业 | 结果 | 日志里的关键输出 |
|---|---|---|
| [backend](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50070862958/job/154365708779) | success | 服务容器 `PostgreSQL 16.16 (Debian 16.16-1.pgdg13+1)`，`migrate cycle ok`，ruff 通过，58 passed in 13.05s |
| [frontend](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50070862958/job/154365708743) | success | `openapi types check ok`，Vitest 12 files / 62 tests passed，`vite v8.4.4`，`dist gate ok` |
| [supply-chain](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50070862958/job/154365708422) | success | `secret scan ok`，`python audit ok (pip-audit==2.10.1; dev-disclosed=pytest)`，`python licenses ok; pending=psycopg,psycopg-binary`，`npm audit policy ok`，`npm licenses ok` |

每个作业有一条 warning：锁定的 `actions/checkout`、`actions/setup-python`、`actions/setup-node` 仍声明 Node.js 20，运行器把它们强制放到 Node.js 24。作业结论仍是 success。这不是测试失败，也没有为此放宽门禁。

原型工作流和 `prototype/` 没有修改。没有合并 `main`，没有关闭 Issue #11。全部 ADR 仍是 Proposed。`psycopg` / `psycopg-binary` 的 LGPL-3.0-only 仍是待评审。pytest 的 moderate 公告仍在开发依赖里。镜像 digest 仍未钉死。CI 通过不是生产验收。
