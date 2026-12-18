# S5-02 · #21 通知阶段与静默窗口

基线 main 11b430e，#20 阶段已合入。FR-NOTIFY-03/04、PRD §5.4.5、FRS、设计 01/02/03/05/06/07/09。仅做明确规则的隔离技术验证。D07、DD-05、DD-10 保持 Proposed，默认收件人、停机跨窗口追赶和恢复关闭竞态不自行决定。排除 AM Silence、真实外发和历史补发。

## 十维审查与步骤

1. 需求。以 created_at 为唯一计时起点，P1 未认领 5 分钟、仍活动 30 分钟，P2 未认领 15 分钟。恢复取消升级，P1 待归档一次，关闭终止。重复不重置。
2. 架构。现有 alert/intents.py 已写事件意图，notification/delivery.py 仅显式 INITIAL。隔离阶段计算，不自动消费生产历史和推断路由。
3. 模块。backend/app/domains/notification/ 增加阶段计算和静默窗口，frontend/src/domains/notifications/ 增加联调界面，避免污染自动告警入口。
4. 数据。backend/migrations/versions/0012 增加同域窗口和阶段记录，复合 FK、事件阶段区间唯一，保留 0011 任务及审计。
5. API。backend/app/api/v1/notifications.py 和 notification_schemas.py 处理窗口、版本条件及授权。同步 backend/openapi/openapi.json 和 frontend/src/api/generated/openapi.ts。
6. 安全。policy.manage 按域校验，读取事件还需 alert.read，CSRF 和审计。禁止真实渠道与外部调用。
7. 并发。事件锁下重查认领、恢复和关闭。重叠窗口合并，同一连续区间结束最多一次，静默不暂停升级或影响健康统计。
8. 性能。按域和时间索引，限制批量，避免每次扫描所有历史事件。
9. 测试。先写 backend/tests/test_notification_escalation.py、迁移、OpenAPI 和 frontend/tests，再实现。PG16 验证边界秒、重复、并发、失权和回滚，Vue 浏览器复核。E2E-04/13、T17、DD-T05，未批准场景仅记录阻塞。
10. 回退。停调度，保留历史，有记录拒绝破坏性降级；空库验证往返。

独立审查、最新 CI 和人工验收分开。E2E-01/06 真实渠道未批准，保持 Draft 和 Issue 开放。

## 复核记录

- 实际落点包括 notification/windows.py、notification/escalation.py、0012_escalation.py、WindowsPanel.vue 和 ConfigView.vue。使用显式本地验证入口，不接入生产 Worker。预览记录与 #20 的投递任务分开。
- 初审发现重放时审计对象不一致、软删除资源后窗口停用受阻、单条观测覆盖多个静默区间。复核要求保留各区间的观测起点，历史缺口显示待确认，不能据此生成真实投递。
- 调整 0012 观测键后，旧临时库仍带早期同名 revision，预览返回 500。另建独立 PG16 库从头升级后，在 Chromium 验证窗口创建与停用，以及 P1 重复预览仅一条站内降级记录，任务和 attempt 均为零。不得对已发布的 revision 照此原地改写。
- 技术验证无法替代 D07、DD-05 及供应商审批。自动调度、真实收件人、停机追赶、生产时间线及渠道联验尚未验收。
