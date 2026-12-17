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

## 生产工程规划（尚未创建）

~~~text
backend/
  pyproject.toml
  app/{api/v1,core,domains,worker}/
  migrations/
  tests/
frontend/
  package.json
  src/{app,api,stores,domains,components,composables,styles}/
  tests/
deploy/{compose,nginx,prometheus,alertmanager}/
docs/{design,adr,acceptance,runbooks}/
~~~

S0-01 [#8](https://github.com/hutong236/OpsPulse_monitor/issues/8) 建立后端配置、真实Postgres/Alembic、独立Worker、Compose、健康探针与OpenAPI；S0-02 [#9](https://github.com/hutong236/OpsPulse_monitor/issues/9) 建Vue SPA/TS与生成客户端；S0-03 [#10](https://github.com/hutong236/OpsPulse_monitor/issues/10) 完成Session/RBAC；S0-04 [#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) 建生产工程CI与真实DB集成基建。依赖版本、镜像digest、包管理器、运行命令由S0实际验证后更新；目前不能运行不存在的make/docker/pytest/npm脚本。建议后续提供 make dev/test/lint/migrate/openapi 统一入口，但不是已存在命令。

## 工程规则

配置通过schema验证；.env.example仅占位，不提交.env；DB、API、Worker、发布适配器、渠道使用最小权限。开发/CI仅虚构数据，真实Prom/AM沙箱与mock通知隔离生产。数据库迁移一次性执行，expand/backfill/validate/contract；应用回退不直接删历史。OpenAPI机器文件随每Sprint生成并验证；前端TS客户端由契约生成/校验。生产版本与用户确认依赖ADR和治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7)。

## 实施顺序与测试

从main最新提交创建Issue分支，先Plan、后实现、验证、PR评审。S0锁定支持版本/许可证、真实DB和CI；S1～S6按PLAN垂直交付；S7～S8扩展。命令及测试矩阵以实际仓库脚本为准，记录失败/跳过原因。生产应用尚不存在，所有后端/数据库/API/E2E验收待执行。