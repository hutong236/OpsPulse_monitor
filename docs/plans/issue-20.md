# #20 · S5-01 通知渠道、任务与站内消息

基线 main 83e691a（PR #47），#19 保持开放。

## 范围与门槛

FR-NOTIFY-01/02（P0），PRD §5.4.5、FRS、设计 01/02/05/06/07/09。依赖 #18 和 #19 的合入切片。实现明确的级别渠道、配置预检、投递账本、站内消息和授权深链接。排除 #21 升级与静默调度、#30 增强路由、飞书和真实发送。D07、DD-05、DD-10 未批准。先做不依赖默认收件组、恢复竞态和供应商语义的技术验证，不自动解析历史意图、不启用真实投递、不从假数据生成生产成功证据。

## 顺序与十维审查

1. 需求。P1 企微和短信，P2 企微和邮件，P3/P4 站内。配置缺项须可见。默认组选择待批准，显式授权的收件人用于验证。
2. 架构。现有 backend/app/domains/alert/intents.py 在事件事务写 alert_notification_intents，区别于设计中的 async_jobs。沿用原意图，不建第二入口。backend/app/worker/main.py 目前只处理 raw 和发布核验，新增处理须独立失败隔离。
3. 模块。新增 backend/app/domains/notification/，领域不依赖 HTTP。frontend/src/app/routes.ts 已有占位路由，在 router.ts、AppLayout.vue 和 domains/notifications/ 接入真实页面。
4. 数据库。backend/migrations/versions/0011_notifications.py 基于 0010。联系人、组、渠道和策略版本保留配置 epoch。任务唯一键覆盖事件、阶段、收件人、渠道和区间。attempt 追加写，站内按 job 唯一，同域复合外键防串域。
5. API。backend/app/api/v1/{notifications,notification_schemas,router}.py。GET /inbox、PATCH /inbox/{id}/read，配置、预检、失败重试和对账按设计 02 分步交付。同步 backend/openapi/openapi.json 与 frontend/src/api/generated/openapi.ts。
6. 安全。identity/catalog.py 已有 inbox.read、inbox.mark_read、contact.manage、policy.manage、channel.manage 和重试对账权限。只用 session 身份，按动作和域再鉴权。本人列表、未读、标记和深链接同时核对事件权限。CSRF，成功审计同事务、失败独立。只存秘密引用。
7. 并发。先持久化任务和尝试再出事务调用适配器。领取用行锁与租约，回写校验 token。SENDING 崩溃且结果不明转 UNKNOWN，禁止盲重发。唯一约束和幂等保护站内消息及已读时间。
8. 性能。按本人、已读时间、创建时间及稳定 ID 索引，列表和未读统计一致快照。任务按状态、到期和租约索引分批领取。
9. 测试。先写 backend/tests/test_notifications.py、test_migrations.py、test_openapi.py 和 frontend/tests/。真实 PG16 验证并发、跨域、失权、禁用、崩溃、回滚与升级。E2E-04/13、DD-T04/06，真实 Vue+API 检查未读、登录返回和已读。三类外部渠道仅模拟，禁用短信预检必须失败。
10. 部署回退。迁移先行。停止消费和外发，保留所有意图、任务、attempt、对账及站内历史。有数据拒绝破坏性降级，空库验证往返。不得通过删数据恢复。

## 验收

分步先验证消息与账本，再验证配置和模拟适配器，再在审批后接入默认路由、调度及供应商沙箱。独立审查、最新 head CI、人工审批与联验均须有证据。未完成保持 Draft 和 #20 开放。

## 实施复核与边界

- 实际文件包括 notification/{config,delivery,service}.py、worker/main.py、通知 API 与 schema、0011、前端 InboxBadge、InboxView、ConfigView 及 OpenAPI 产物。沿用现有身份权限目录。未新增生产供应商连接。
- 本阶段渠道按种类保存，联系人按域和用户保存，值班角色随联系人更新。GET/PUT /channels 与 /contacts 以 If-Match 0 表示首次写入，后续使用当前 epoch。相较候选设计 02 的独立实例、组和多策略 CRUD，这是有限的联调接口。草稿保存配置版本快照，不启用默认路由。
- 初审发现领取审计、任务筛选、收件资格与预检覆盖不足。追加租约审计、筛选、配置版本失效和发送前复核。明确拒收才能进入退避路径，过期 SENDING 转 UNKNOWN。模拟重试和对账不能用于生产。
- 独立 PG16 库中同一 P3 事件显式重复计划，验证唯一消息、同域他人不可见和跨用户标记拒绝。Chromium 实际登录后进入消息中心，已读刷新、深链接登录返回、保存合成渠道引用与未核验提示均通过。该验证使用合成收件人，不证明自动路由或供应商送达。
- #7 决策和供应商授权仍未完成。默认收件组、策略启用、真实渠道验证和 #21 静默升级联验保持待办。
