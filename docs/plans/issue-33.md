# S8-02 · #33 飞书通知渠道插件

基线 main 0099930。主交付 FR-NOTIFY-06（P2）。设计依据：设计 05 §4（ChannelAdapter 协议：validate/send/lookup；DeliveryResult 四分类；飞书 P2 插件预留；测试发送独立 TEST 任务）、02:133（POST /channels/{id}/test，I expected_epoch/test_contact_id，202 JobAccepted，channel.manage，标TEST）、05 §3（provider_key=SHA256(job+channel) 重试不变；无可靠幂等→UNKNOWN 禁止盲目重发）、FRS:319-321（配置 webhook 即可启用）、E2E-13。依赖 S7-05（#30，984b385）已合入；DD-05 仍 Proposed（默认收件人/恢复通知不做），供应商审批未决（不得真实外发，合成/沙箱验证）。Issue 保持开放，最终验收挂 #25/#7 与供应商审批。

## 未决决策边界（不越过）

- 不真实外发：飞书适配器默认合成模式；仅显式配置经审批的沙箱 endpoint 时进行受控验证调用，生产外发等供应商审批（Issue 风险条款）。
- 不替换 P1/P2 必需渠道：ROUTES 默认常量与既有 scoped 策略语义不变；FEISHU 只进入可选集合。
- 不承诺供应商 exactly-once：lookup 无可靠幂等查询→AMBIGUOUS/UNKNOWN。
- DD-05 未决：不做默认收件人推断、恢复通知、停机追赶。

## 十维审查与步骤（要点）

1. 需求。FEISHU 作为可配置渠道（webhook endpoint 引用）；validate/测试发送；错误分类映射 DeliveryResult；幂等边界沿 provider_key；测试发送独立 TEST 任务不产生真实告警事件。
2. 架构。新增 adapters 包（协议 + 注册表 + 飞书实现）；delivery.start 对非 INBOX 渠道改走注册表（既有 WECOM/SMS/EMAIL 合成行为不变）；TEST 任务复用 notification_jobs（0020 放宽 event_id 可空 + CHECK 约束：测试任务 channel_kind 所属渠道、event_id IS NULL、收件人须显式 test_contact）。
3. 模块。backend/app/domains/notification/adapters/{base,feishu}.py；delivery.py start/finish 渠道分派；policy.py _CHANNELS += FEISHU；notification_schemas Kind += FEISHU；notifications.py 增 POST /channels/{kind}/test；前端 ConfigView 渠道编辑器加飞书项。
4. 数据。0020_feishu_channel：放宽 channels.kind 与 notification_jobs.channel_kind CHECK（+FEISHU）、notification_jobs.event_id 可空并加测试任务 CHECK；expand-only（CHECK 放宽为替换约束，降级恢复原 CHECK，要求无 FEISHU/TEST 行）。
5. API。POST /channels/{kind}/test：channel.manage、Idempotency-Key、If-Match(expected_epoch)、test_contact_id 须为显式联系人；202 JobAccepted；TEST 任务走既有 claim/start/finish，结果 SIMULATED/UNKNOWN 不冒充已送达。GET /channels 返回 FEISHU。拒绝：kind 不存在 404；epoch 不符 409。
6. 安全。credential/endpoint 引用脱敏（沿用 credential_ref_masked 先例）；不打印 webhook URL/token；测试联系人显式选择；channel.manage 全局权限；DENIED 审计。
7. 并发。沿用 lease/SKIP LOCKED；TEST 与常规任务同一队列；finish 只接受 simulated（FEISHU 默认 simulated=true 保持该红线，真实发送路径留待审批后 ADR）。
8. 性能。无新增高频路径；错误分类纯函数。
9. 测试。先写测试：adapter 分类表驱动（成功/限流/永久/超时→四分类）；delivery 全链路 FEISHU job PENDING→SIMULATED/UNKNOWN；TEST 任务：无事件、显式联系人、幂等重放返回同结果；策略 scoped stage_routes 接受 FEISHU 且默认 ROUTES 不变；/channels/{kind}/test 权限/epoch/404；脱敏断言（响应/审计无 webhook 原文）。前端 ConfigView 飞书项 + 测试发送按钮 vitest。
10. 回退。0020 降级恢复原 CHECK（须先禁用并清空 FEISHU 行）；adapters 包独立可回退；前端移除飞书项。

## 证据化审查（锚点）

- delivery.py:14 ROUTES、:97 simulated=(channel!=INBOX)、:214 finish 仅 simulated、:126-153 claim lease
- policy.py:36 _CHANNELS、:65 _validate_routes
- notification_schemas.py:83 Kind、:101 ChannelInput.kind
- 0011_notifications.py:21-26 channels.kind CHECK、notification_jobs.channel_kind CHECK、event_id NOT NULL
- config.py:112-144 channels/configure_channel（epoch CAS 先例）
- worker/main.py:17 deliver 调用点
- 设计 05:40-56 协议与四分类；设计 02:133 test 契约；设计 02:51 credential_ref_masked
- 现状缺口：无 adapters 包、无 /channels/{id}/test 路由、Kind 无 FEISHU

## 验收

- [ ] FR-NOTIFY-06：FEISHU 可配置（webhook 引用脱敏）；validate/测试发送可用；错误分类映射四类；幂等 provider_key 稳定、无盲目重发；默认渠道契约回归不变。
- [ ] E2E-13 相关：mock/批准沙箱、限流、超时 UNKNOWN、秘密不泄漏、禁用无发送（禁用渠道出队跳过断言）。
- [ ] OpenAPI/TS 同步、迁移往返、CI 通过；README/DEVELOPMENT 与回退说明完整。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 与供应商审批（真实外发）。

## 复核记录

（评审后补充）
