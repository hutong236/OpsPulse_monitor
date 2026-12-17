# AGENTS.md — OpsPulse Monitor 研发代理工作规范

## 1. 权威依据与范围

按 README、PRD/FRS、总体设计、详细设计（docs/design/README.md）、ADR、PLAN、ISSUE_MAP、当前 Issue 顺序阅读。业务语义以 PRD/FRS 与经批准 ADR 为准；存在冲突时先记录并申请确认，不隐式改产品规则。候选设计不等于正式审批。当前只有 HTML 原型和其浏览器CI，不能假设 backend/frontend 已存在。严禁把原型包装成生产实现。

## 2. 开始任务前

- 从最新 main 确认仓库状态、依赖Issue/PR/CI，核对同任务已有分支，使用 issue/<实际Issue号>-<slug>；禁止重复创建Issue/PR、未经请求直接写main。
- 阅读关联 FR 与验收用例，确认前置依赖和ADR。未决项仅允许不依赖该决策的技术验证；不通过假设绕过审批。以 docs/PLAN.md 与 docs/ISSUE_MAP.md 为准。
- 编写独立 Issue Plan：目标/非目标、架构与接口、实际文件清单、数据迁移、步骤、依赖、测试、风险、回退、验收；记录证据化审查。复杂或安全敏感任务增加并发、安全、异常、升级回退专项审查。审查轮数以任务要求为准，不编造审查结果。
- 提交Plan到Issue或关联文档后再实现；若范围变化同步Issue和FR映射。无法完成说明实际阻塞与部分成果。

## 3. 工程约束

Python/FastAPI、Vue3/TS、PostgreSQL+Alembic、独立Worker为候选技术方向；S0锁定版本，后续遵循实际锁文件。模块化单体，领域层不依赖HTTP；跨域通过服务接口/事务意图；所有自动告警仅AM Webhook。严禁自建TSDB、引入未经ADR批准的Redis/Kafka、任意远端shell、真实渠道默认发送。外部调用不得持DB事务；raw提交后才202；身份K/代次水位与幂等、防乱序、关闭残留、静默独立、source证据不可伪造。配置发布必须实际核验且外部写入边界fence/CAS；通知UNKNOWN不得盲重发。

服务端权限按(permission,scope)成对，查询、统计、关联、批量、导出、任务均默认拒绝并验证对象域；前端不是安全边界。写入与审计同事务（失败审计独立）；秘密仅引用，测试用合成数据，禁止提交真实IP/日志/凭证/联系人/内部敏感数据。生产变更、真实通知、网络或云资源操作需明确授权。

## 4. 测试与提交

先写或更新对应测试；真实Postgres验证并发、事务、FK和迁移，真实Prom/AM验证配置/告警；SQLite/mock不替代真实集成。UI采用实际Vue/后端E2E，原型CI不计为生产测试。API契约变更同时更新机器OpenAPI与TS类型。运行仓库实际可用检查，报告命令、结果、未执行及原因；不伪造通过率/测试日志。

每次提交聚焦一个任务，说明实际变化。PR引用Issue，包含FR、设计决策、风险、迁移/回退、测试证据及限制；未满足验收保持Draft或open。仅全部主FR完成、依赖和审批满足、CI及人工验收真实通过后关闭Issue。不要把计划/设计覆盖等同实现。按CONTRIBUTING规范，不擅自合并PR或删除分支。

## 5. 文档同步

FRS定义优先级及主Sprint，ISSUE_MAP每FR唯一主Issue；新增/调整任务必须核对63项追溯，禁止重复主归属。相关变更更新README/DEVELOPMENT/BACKLOG、PLAN、ADR和测试。未决决策必须保留状态与批准依据。