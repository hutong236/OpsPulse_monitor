# 架构与业务决策记录（ADR）

> 2026-12-17 候选决策登记，基于 PR #6 详细设计 @ 90fbfab03cdbea5d312f4b41a010ae845879935b。审批责任由团队确认，不虚构批准者或日期。除 **DD-04**（2026-12-18）、**批次 A**（D01、D08、DD-01、DD-02、DD-08、DD-09，2026-12-20，记录见 §9）**批次 B**（D02、D03、D05、D06、D07、DD-03，2026-12-20，记录见 §10）与批次 C 首项 **D09**（部署形态 K8s/Operator，记录见 §11）及**批次 C 二次输入**（D04、DD-05、DD-06、DD-07 转 Accepted，DD-10 自监控渠道 EMAIL，2026-12-20，记录见 §12）已由仓库所有者 `hutong236` 批准外，其余 2 项（D10、DD-10）为部分批准保持 Proposed（供应商/合规、真实渠道与网络仍待）；已写入候选基线不等于 Accepted。治理 [#7](https://github.com/hutong236/OpsPulse_monitor/issues/7) 组织MVP相关业务与技术确认，生产环境专属决定在 [#34](https://github.com/hutong236/OpsPulse_monitor/issues/34) 继续。

## 1. 处理规则

Proposed → Accepted / Rejected / Superseded；接受必须有实际批准角色、日期、依据、影响FR及验收。若拒绝或改变，先同步PRD、FRS、总体/详细设计、Issue与测试再编码。每项重大变更按 [模板](TEMPLATE.md) 单独新增 ADR 文件，引用原决策ID，不覆盖历史。原D01～D10与新增DD01～DD10均保留可追溯性。

## 2. 业务与总体设计决策（原D）

| ID | 候选选择 / 备选与权衡 | 最迟门槛、责任角色建议 | 状态 |
|---|---|---|---|
| D01 | PostgreSQL/DB Session/独立Worker/Compose；相对JWT或独立队列，撤销、事务易实现但需控制DB负载；版本/许可证实测 | S0 #8/#10，技术/安全 | Accepted |
| D02 | 默认不聚合，显式同域同源同资源同级别5分钟，AM inhibit；对比动态聚合，易验证但不覆盖复杂降噪；维护P1、静默前置 | S2/S4 #15/#18，产品/值班 | Accepted |
| D03 | 同批完成率与关闭吞吐分离、raw接收日压缩率、零分母null；拒绝关闭/新增混算 | S6 #22/#23，产品/管理层 | Accepted |
| D04 | 运行健康按活动源/人工及新鲜指标，归档与静默独立，关闭仍firing单列；避免误判恢复 | S1/S4 #13/#18，值班/应用负责人 | Accepted |
| D05 | 逻辑来源、未知隔离、P2兜底；比随机映射安全，增加待绑定工作 | S2 #14/#15，管理员/值班 | Accepted |
| D06 | 新旧代次水位、活动期替换保留负责人，终态新代次另建，残留风险；对比自动重开，历史稳定但需水位保留 | S2/S4 #15/#18，产品/值班 | Accepted |
| D07 | 静默不隐藏活动，连续区间结束提醒一次，恢复取消升级、待归档站内；避免告警风暴 | S5 #20/#21，产品/值班/管理员 | Accepted |
| D08 | 五角色范围、权限S0，拓扑P0 S6；避免后补隔离，代价为基建前置 | S0/S6 #10/#24，产品/安全 | Accepted |
| D09 | 开发文件适配器，生产K8s/Operator/代理待选；所有外部写必须可靠栅栏与核验 | S1/S3 #12/#17 开发，生产 #34 | Accepted |
| D10 | 容量、保留、RPO/RTO、供应商和合规按实测/审批；4C8G40G非承诺 | S0锁基准、S5沙箱 #20、S8 #34生产 | Proposed（RPO≤5min/RTO≤30min/备份保留30天已批，§11；供应商/合规仍待） |

## 3. 详细设计细化决策（DD）

| ID | 候选方案、理由及待解决边界 | 关联 Issue / 门槛 | 状态 |
|---|---|---|---|
| DD-01 | UUID/UTC/text CHECK、SQLAlchemy/Alembic、DB持久任务；对比分布式队列减少依赖，需真实DB并发与容量测试，分区待测 | #8、#11；S0 | Accepted |
| DD-02 | Cookie Session/CSRF、成对(permission,scope)、epoch撤销，候选限流/时限；RLS第二防线待评估 | #10；S0安全评审 | Accepted |
| DD-03 | 全批提交后202，2MiB/500条为候选；退避/精度/半开聚合窗口；真实AM v4兼容与边界 | #14、#15、#18；S2/S4 | Accepted |
| DD-04 | 活动成员最高级别 / 创建级别在事件创建时固定；同 K 映射到不同级别一律冲突隔离，禁止不确定改写 | #15、#18、#21；2026-12-18 hutong236 批准 | Accepted |
| DD-05 | 持久阶段意图、默认收件人、待归档收件人、恢复通知与关闭竞态、停机跨静默追赶；供应商幂等边界 | #20、#21、#30；S5前确认 | Accepted |
| DD-06 | 审计与业务写角色职责分离，全局委派与session撤销；组合角色限制需安全及产品确认 | #10；S0 | Accepted |
| DD-07 | 全量托管制品，真实外部fence/CAS，UNKNOWN阻断；对比仅DB租约，可避免迟到写但需适配器能力 | #12、#17；S1/S3，生产 #34 | Accepted |
| DD-08 | 统一API比率0～1/null、JobAccepted、428/409、幂等24h候选；机器OpenAPI及TS契约验证 | #8、#9、#15；S0起 | Accepted |
| DD-09 | Vue3/TS/Vite/Pinia/ECharts；组件库/图组件许可证、版本及性能待验证；不复用模拟HTML为生产代码 | #9、#24；S0/S6 | Accepted |
| DD-10 | Compose开发、VM/K8s生产候选；RPO/RTO和真实渠道、合规/网络待批准，独立自监控 | #8、#20、#34；阶段评审 | Proposed（K8s/Operator、RPO/RTO、自监控渠道 EMAIL 已批，§11/§12；真实渠道/合规/网络仍待） |

## 4. 门槛分配

#7 不替代正式技术验收：S0相关技术选择需在对应Issue实施前形成实际评审证据；真实用户与影响MVP的业务规则在#25前确认。仅生产环境专属的D09/D10/DD07/DD10具体选型及供应商生产审批可保留到#34，不作为#7的虚假已批准项；若影响MVP真实集成测试，明确记录阻塞，不能凭mock宣称生产联调通过。除第 7 节已记录的 DD-04 外，其余条目保持未决直到真实批准；不在公开仓库存真实签名、个人或内部系统信息。

## 5. S0 镜像与许可证记录（未批准）

[#11](https://github.com/hutong236/OpsPulse_monitor/issues/11) 只登记当前工程使用的标签和元数据，不改变上表状态。

| 项 | 当前值 | 状态 |
|---|---|---|
| PostgreSQL 镜像 | `postgres:16`，digest 未钉死 | 核心选型已 Accepted（批次 A §9）；digest 钉扎仍待，归 D10/DD-10/#34 |
| Nginx 镜像 | `nginx:stable`，仅 Compose profile `frontend`，digest 未钉死 | DD-10 仍为 Proposed |
| psycopg / psycopg-binary 3.3.10 | 元数据许可证 LGPL-3.0-only | 选型随 D01/DD-01 Accepted（批次 A §9）；许可证评审保留项，不随之关闭 |
| 应用运行时前端直接依赖 | Vue、Vue Router、Pinia，元数据 MIT | 框架选型随 DD-09 Accepted（批次 A §9）；组件库/图组件引入仍待验证 |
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

## 9. 批次 A 批准记录（2026-12-20）

| 项 | 内容 |
|---|---|
| 决策 | 批次 A：D01、D08、DD-01、DD-02、DD-08、DD-09（Proposed → Accepted） |
| 批准人 | 仓库所有者 `hutong236` |
| 日期 | 2026-12-20 |
| 批准依据 | 仓库所有者在会话内明确指示"批准批次 A"，对应 [#7 决策包](https://github.com/hutong236/OpsPulse_monitor/issues/7#issuecomment-7871330199)（处置留痕见 [#7 评论 7875824947](https://github.com/hutong236/OpsPulse_monitor/issues/7#issuecomment-7875824947)）；S0–S8 全链交付实测证据（真实 PostgreSQL 16 迁移/事务/FK 与迁移往返、CI 三 job 长期绿、机器 OpenAPI 与前端 TS 契约验证、五角色授权与 RBAC 实测、浏览器端到端复核） |

逐项批准要点（完整候选内容以各表行为准）：

- **D01**：PostgreSQL 16 + DB Session + 独立 Worker + Compose 开发形态采纳为工程基线；生产部署形态仍归 D09/D10/#34。
- **D08**：五角色 RBAC、成对 (permission, scope) 授权与拓扑 P0 交付范围采纳；实测见 DD-T15 与五角色授权链。
- **DD-01**：UUID 主键/UTC 时间/text+CHECK、SQLAlchemy/Alembic、DB 持久任务队列采纳；分区仍待测（原表备注保留）。
- **DD-02**：Cookie Session + CSRF + 成对授权 + epoch 撤销采纳；RLS 第二防线评估保留。
- **DD-08**：统一 API 契约（比率 0–1/null、JobAccepted、428/409、幂等键绑定与 24h 候选、机器 OpenAPI + TS 验证）采纳；候选数值调整须按 §1 变更流程。
- **DD-09**：Vue3/TS/Vite/Pinia 前端工程选型采纳；组件库/图组件引入仍待需求触发并验证许可证与性能；不复用模拟 HTML 为生产代码。

边界：本批次批准不关闭各表内"待测/待钉扎/待评审/待验证"附属项（见 §5 注记），不视为批次 B/C 或生产专属决策（D09/D10/DD-07/DD-10）已批准；后续变更按 §1 单独新增 ADR 引用原决策 ID。

## 10. 批次 B 批准记录（2026-12-20）

| 项 | 内容 |
|---|---|
| 决策 | 批次 B：D02、D03、D05、D06、D07、DD-03（Proposed → Accepted） |
| 批准人 | 仓库所有者 `hutong236` |
| 日期 | 2026-12-20 |
| 批准依据 | 仓库所有者在会话内明确指示"批准批次 B/C"中的批次 B 部分，对应 [#7 决策包](https://github.com/hutong236/OpsPulse_monitor/issues/7#issuecomment-7871330199)；证据：各候选已按实现交付并通过端到端验证（D02 聚合 #18、D03 报表口径 E2E-07 #23、D05 逻辑来源/未知隔离 #14/#15、D06 代次水位 #15/#18、D07 静默语义 #21、DD-03 webhook 边界与精度负例 #14） |

逐项批准要点（完整候选内容以各表行为准）：

- **D02**：默认不聚合，显式同域同源同资源同级别 5 分钟窗口聚合，AM inhibit 前置（#18 已实现）。
- **D03**：同批完成率与关闭吞吐分离、raw 接收日压缩率、零分母 null（#23 已实现，E2E-07 通过）。
- **D05**：逻辑来源、未知源 quarantine 隔离、P2 兜底（#14/#15 已实现）。
- **D06**：新旧代次水位、活动期替换保留负责人、终态新代次另建（#15/#18 已实现）。
- **D07**：静默不隐藏活动、连续区间结束提醒一次、恢复取消升级与待归档站内（#21 已实现）。
- **DD-03**：全批提交成功后 202、2MiB/500 条候选边界、超 6 位小数保留原文拒绝（#14 已实现并有负例）。

边界：本批次不改变 D04（未列入任何批次）与批次 C 项（D09/D10/DD-05/DD-06/DD-07/DD-10，需外部输入）状态；#25 MVP 集成验收仍按计划执行，本批准不替代 #25 验收；候选数值（5 分钟、2MiB/500 等）调整按 §1 变更流程。

## 11. 批次 C 部分输入批准记录（2026-12-20）

| 项 | 内容 |
|---|---|
| 决策 | 批次 C 首项 D09 Accepted；D10/DD-10 数值部分批准并回填 runbook 与 ADR-021 |
| 批准人 | 仓库所有者 `hutong236` |
| 日期 | 2026-12-20 |
| 提供输入 | RPO ≤ 5 min；RTO ≤ 30 min；备份保留 30 天；生产部署形态 = K8s/Operator |
| 批准范围 | D09 整项 Accepted（开发文件适配器既有，生产适配器按 K8s/Operator 落地待实施）；RPO/RTO 数值与备份保留期作为批准值回填 [运行手册](../runbooks/production.md) 与 [ADR-021](ADR-021-production-deployment.md)，DD-T10 实测以此为准 |
| 仍待输入 | D10 供应商/合规审批（状态保持 Proposed）；DD-10 独立自监控渠道、真实渠道/合规/网络；DD-05 默认收件人产品决策；DD-06 组合角色安全确认；DD-07 fence/CAS 适配器能力确认；D04 未列入批次 |
| 边界 | 数值批准不等于实测达成：DD-T10 备份恢复演练按本数值执行并记录实测，未达标按 ADR-021 失败处置停发；本记录不关闭上述仍待项 |

## 12. 批次 C 二次输入批准记录（2026-12-20）

| 项 | 内容 |
|---|---|
| 决策 | D04、DD-05、DD-06、DD-07 → Accepted；DD-10 补充自监控渠道决定（整体仍 Proposed，供应商/合规/网络仍待） |
| 批准人 | 仓库所有者 `hutong236` |
| 日期 | 2026-12-20 |
| 批准依据 | 会话内对代理拟定推荐指示"同意推荐"；推荐依据既有实现与证据（D04 #13/#18 已实现；DD-05 部分语义 #21/#30/#33 已交付；DD-06 审计分离已由 `audit_separation_violated` 强制；DD-07 fence/CAS 语义 S1/S3 已验证；DD-10 依托已批准 D09 K8s/Operator） |

逐项要点：

- **D04**：运行健康按活动源/人工与新鲜指标、归档与静默独立、关闭仍 firing 单列（#13/#18 已实现）。
- **DD-05**：默认收件人=值班链当值成员（FIRST_ONCALL→SECOND_OWNER→P1/P2 逐级 MANAGER→P1 终点 APP_OWNER，沿用既有升级阈值）；待归档收件人=资源 owner_id、缺省 APP_OWNER、仅站内信；恢复通知=站内发原始收件人集合；不做停机自动补发；默认 ROUTES 不变。默认收件人推断与恢复通知为**实现待办**（新增 P2 Issue 排期，不阻塞 #34 其余项）。
- **DD-06**：审计角色不得与业务角色同账号绑定（`audit_separation_violated` 已强制，实现与推荐一致）；admin 与 auditor 互斥由此覆盖；其余业务角色组合允许并存。
- **DD-07**：生产配置写入由 K8s Operator 协调（CRD/sidecar 网桥提交，Operator 持写权），写入后回读实际对象摘要 CAS 核验，UNKNOWN 阻断发布；开发 Compose 文件适配器不变；Operator 适配器为新增实现 Issue。
- **DD-10（部分）**：独立自监控=EMAIL 独立 SMTP 实例（P1 关键项待短信供应商审批后叠加）；出口沿用 allowlist/CIDR。真实渠道/合规/网络仍待，DD-10 整体保持 Proposed。

边界：供应商/合规审批与真实渠道仍待线下记录；DD-05/DD-07 实现待办与镜像 digest 钉扎、psycopg 许可证评审为执行项；本记录不构成生产部署完成；D10 整体仍 Proposed（供应商/合规仍待）。
