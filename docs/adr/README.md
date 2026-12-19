# 架构与业务决策记录（ADR）

> 2026-12-17 候选决策登记，基于 PR #6 详细设计 @ 90fbfab03cdbea5d312f4b41a010ae845879935b。审批责任由团队确认，不虚构批准者或日期。除 **DD-04** 已于 2026-12-18 由仓库所有者 `hutong236` 批准外，其余 19 项（D01–D10、DD-01–DD-03、DD-05–DD-10）状态均为 Proposed；已写入候选基线不等于 Accepted。治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) 组织MVP相关业务与技术确认，生产环境专属决定在 [#34](https://github.com/hutong236/OpsPulse_monitor/issues/34) 继续。

## 1. 处理规则

Proposed → Accepted / Rejected / Superseded；接受必须有实际批准角色、日期、依据、影响FR及验收。若拒绝或改变，先同步PRD、FRS、总体/详细设计、Issue与测试再编码。每项重大变更按 [模板](TEMPLATE.md) 单独新增 ADR 文件，引用原决策ID，不覆盖历史。原D01～D10与新增DD01～DD10均保留可追溯性。

## 2. 业务与总体设计决策（原D）

| ID | 候选选择 / 备选与权衡 | 最迟门槛、责任角色建议 | 状态 |
|---|---|---|---|
| D01 | PostgreSQL/DB Session/独立Worker/Compose；相对JWT或独立队列，撤销、事务易实现但需控制DB负载；版本/许可证实测 | S0 #8/#10，技术/安全 | Proposed |
| D02 | 默认不聚合，显式同域同源同资源同级别5分钟，AM inhibit；对比动态聚合，易验证但不覆盖复杂降噪；维护P1、静默前置 | S2/S4 #15/#18，产品/值班 | Proposed |
| D03 | 同批完成率与关闭吞吐分离、raw接收日压缩率、零分母null；拒绝关闭/新增混算 | S6 #22/#23，产品/管理层 | Proposed |
| D04 | 运行健康按活动源/人工及新鲜指标，归档与静默独立，关闭仍firing单列；避免误判恢复 | S1/S4 #13/#18，值班/应用负责人 | Proposed |
| D05 | 逻辑来源、未知隔离、P2兜底；比随机映射安全，增加待绑定工作 | S2 #14/#15，管理员/值班 | Proposed |
| D06 | 新旧代次水位、活动期替换保留负责人，终态新代次另建，残留风险；对比自动重开，历史稳定但需水位保留 | S2/S4 #15/#18，产品/值班 | Proposed |
| D07 | 静默不隐藏活动，连续区间结束提醒一次，恢复取消升级、待归档站内；避免告警风暴 | S5 #20/#21，产品/值班/管理员 | Proposed |
| D08 | 五角色范围、权限S0，拓扑P0 S6；避免后补隔离，代价为基建前置 | S0/S6 #10/#24，产品/安全 | Proposed |
| D09 | 开发文件适配器，生产K8s/Operator/代理待选；所有外部写必须可靠栅栏与核验 | S1/S3 #12/#17 开发，生产 #34 | Proposed |
| D10 | 容量、保留、RPO/RTO、供应商和合规按实测/审批；4C8G40G非承诺 | S0锁基准、S5沙箱 #20、S8 #34生产 | Proposed |

## 3. 详细设计细化决策（DD）

| ID | 候选方案、理由及待解决边界 | 关联 Issue / 门槛 | 状态 |
|---|---|---|---|
| DD-01 | UUID/UTC/text CHECK、SQLAlchemy/Alembic、DB持久任务；对比分布式队列减少依赖，需真实DB并发与容量测试，分区待测 | #8、#11；S0 | Proposed |
| DD-02 | Cookie Session/CSRF、成对(permission,scope)、epoch撤销，候选限流/时限；RLS第二防线待评估 | #10；S0安全评审 | Proposed |
| DD-03 | 全批提交后202，2MiB/500条为候选；退避/精度/半开聚合窗口；真实AM v4兼容与边界 | #14、#15、#18；S2/S4 | Proposed |
| DD-04 | 活动成员最高级别 / 创建级别在事件创建时固定；同 K 映射到不同级别一律冲突隔离，禁止不确定改写 | #15、#18、#21；2026-12-18 hutong236 批准 | Accepted |
| DD-05 | 持久阶段意图、默认收件人、待归档收件人、恢复通知与关闭竞态、停机跨静默追赶；供应商幂等边界 | #20、#21、#30；S5前确认 | Proposed |
| DD-06 | 审计与业务写角色职责分离，全局委派与session撤销；组合角色限制需安全及产品确认 | #10；S0 | Proposed |
| DD-07 | 全量托管制品，真实外部fence/CAS，UNKNOWN阻断；对比仅DB租约，可避免迟到写但需适配器能力 | #12、#17；S1/S3，生产 #34 | Proposed |
| DD-08 | 统一API比率0～1/null、JobAccepted、428/409、幂等24h候选；机器OpenAPI及TS契约验证 | #8、#9、#15；S0起 | Proposed |
| DD-09 | Vue3/TS/Vite/Pinia/ECharts；组件库/图组件许可证、版本及性能待验证；不复用模拟HTML为生产代码 | #9、#24；S0/S6 | Proposed |
| DD-10 | Compose开发、VM/K8s生产候选；RPO/RTO和真实渠道、合规/网络待批准，独立自监控 | #8、#20、#34；阶段评审 | Proposed |

## 4. 门槛分配

#7 不替代正式技术验收：S0相关技术选择需在对应Issue实施前形成实际评审证据；真实用户与影响MVP的业务规则在#25前确认。仅生产环境专属的D09/D10/DD07/DD10具体选型及供应商生产审批可保留到#34，不作为#7的虚假已批准项；若影响MVP真实集成测试，明确记录阻塞，不能凭mock宣称生产联调通过。除第 7 节已记录的 DD-04 外，其余条目保持未决直到真实批准；不在公开仓库存真实签名、个人或内部系统信息。

## 5. S0 镜像与许可证记录（未批准）

[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) 只登记当前工程使用的标签和元数据，不改变上表状态。

| 项 | 当前值 | 状态 |
|---|---|---|
| PostgreSQL 镜像 | `postgres:16`，digest 未钉死 | D01 / DD-01 / DD-10 仍为 Proposed |
| Nginx 镜像 | `nginx:stable`，仅 Compose profile `frontend`，digest 未钉死 | DD-10 仍为 Proposed |
| psycopg / psycopg-binary 3.3.10 | 元数据许可证 LGPL-3.0-only | 待评审，不是 Accepted |
| 应用运行时前端直接依赖 | Vue、Vue Router、Pinia，元数据 MIT | DD-09 仍为 Proposed |
| `@vue/test-utils` 开发依赖链 | 5 个 moderate 漏洞，不进入生产依赖零漏洞门禁 | 披露在 `frontend/audit-policy.json`，不是豁免未来漏洞 |

若许可证评审拒绝 LGPL-3.0-only，更换数据库驱动、URL 方案和锁文件。镜像 digest 在能够诚实解析 registry 之前保持空白。

## 6. S2 Webhook 候选边界（未批准）

[#14](https://github.com/hutong236/OpsPulse_monitor/issues/14) 按 DD-03 候选实现了 2MiB、500 条、提交成功后才返回 202，以及超过 6 位小数时保留原文。这些数字和精度策略仍是候选。DD-03 的状态没有改成 Accepted。

## 7. DD-04 批准记录

| 项 | 内容 |
|---|---|
| 决策 | DD-04 |
| 状态 | Accepted |
| 批准人 | 仓库所有者 `hutong236` |
| 日期 | 2026-12-18 |
| 决定 | `created_severity` 在事件创建时固定，之后不得修改。`current_severity` 取当前 `ACTIVE` 成员的最高级别（P1 > P2 > P3 > P4），成员最新级别驱动运行健康。V1/MVP 禁止把同一告警身份 K 映射到另一个级别：视为冲突并隔离/拒绝，不得不确定地改挂或静默改写。 |
| 影响 FR | FR-ALERT-01、FR-EVT-01、FR-EVT-02、FR-EVT-04；后续 #18、#21 仍须沿用本决定，不得把其余 ADR 一并视为已批准。 |

## 8. 独立 ADR 文件

按模板以独立文件登记的重大变更（不占 D/DD 编号序列，引用原决策 ID）：

| 文件 | 决策 | 关联 | 状态 |
|---|---|---|---|
| [ADR-021 生产部署基线](ADR-021-production-deployment.md) | 计算形态/备份 PITR/独立自监控/配置边界的生产待决项结构化 | D09、D10、DD-07、DD-10；#34 | Proposed |
