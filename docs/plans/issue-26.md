# S7-01 · #26 AM 维护窗口、逐目标 Silence 与对账

基线 main d367f35。FR-GLOBAL-08（P1）。设计 05 §5（AM Silence 独立作业）、02 §3（:144-148 五路由）、01 §2（:55 表契约）、07 §3-§4（TLS/白名单/审计）、PRD §5.1.1、J07、E2E-05。依赖 #25 验收按 PLAN §3 候选先行。非目标：不承诺补投未收到的历史告警；AM 手工 silence 不同步。

## 十维审查与步骤

1. 需求。维护预览（matcher/资源数/AM 实例/影响提示/preview_hash）；确认提交（preview_hash + expected_version + Idempotency-Key）→ 逐 AM 调 `POST /api/v2/silences`；逐目标状态 PENDING/ACTIVE/PARTIAL/FAILED/ENDING/ENDED；超时先列表/查询对账匹配唯一管理标识，不盲目重建；结束需各目标确认 expired；到期由 AM 实际状态核验。已有/在途事件保留；AM 手工 silence 不同步。
2. 架构。新表 maintenance_windows + maintenance_silences（设计 01:55）；出站走 Probe（TLS/allowlist/IP-pin 已就绪）；逐目标状态机在 domain 层管理；对账 API 调 AM `GET /api/v2/silences/{id}` 核验。
3. 模块。迁移 0015（两新表 + 索引）；backend/app/domains/maintenance/（service + state machine + AM silence client）；backend/app/api/v1/maintenance.py（5 路由 + schemas）；前端 MaintenanceView（预览/列表/逐目标状态/重试/结束按钮）挂 settings-maintenance 路由。
4. 数据。0015 迁移：maintenance_windows(id,scope_id,am_id,starts_at,ends_at,matcher JSONB,state,preview_hash,version,created_by,created_at) + maintenance_silences(window_id,am_id,silence_id,desired_state,applied_state,error_code,version)；复合 FK 同域；索引 (scope_id,state)、(window_id)。降级 DROP TABLE（expand-only）。
5. API。五路由（设计 02:144-148）：GET/POST /maintenance-windows（maintenance.manage 成对）；POST /maintenance-windows/preview（返回 matcher/am_ids/resource_count/warnings/preview_hash/expires_at）；GET /maintenance-windows/{id}（含 targets[]）；POST /maintenance-windows/{id}/retry（I V am_ids[],reason）；POST /maintenance-windows/{id}/end（I V reason）。
6. 安全。Probe TLS 校验（CERT_REQUIRED、SNI、IP-pin、拒 redirect）复用；allowlist 校验出站目标；audit 关键写入（create/retry/end）同事务；maintenance.manage 仅 ADMIN。
7. 并发。版本条件防并发修改；幂等键防重复提交；逐目标状态机原子更新。
8. 性能。preview 一次性查询目标资源；逐目标 silence 串行创建（AM API 限制）；快照单语句。
9. 测试。先写测试再实现。真实 AM 沙箱（v0.28.1 已有基础设施扩展 silence 端点调用）：preview → create → 确认 ACTIVE → end → 确认 ENDED；部分失败 PARTIAL → retry → ACTIVE；超时对账匹配 silence ID；未投递不可见；环图防循环；越权 403+审计。
10. 回退。0015 降级 DROP TABLE；前端路由映射移除即回归占位；维护结束/核验先于禁用入口。

## 证据化审查

- 设计 05 §5：`docs/design/05-通知引擎详细设计.md:58`（AM Silence 独立作业完整流程）。
- 路由契约：`docs/design/02-API接口详细设计.md:144-148`（五路由，maintenance.manage）。
- 表契约：`docs/design/01-数据库详细设计.md:55`（maintenance_windows/maintenance_silences）。
- PRD §5.1.1：`docs/PRD-统一监控告警平台-V1.0.md:160-165`。
- 安全：`docs/design/07-权限与安全详细设计.md:32,34,38`（TLS/allowlist/审计含维护）。
- J07：`docs/用户旅程与需求符合性评审-V1.0.md:158-170`；G08 整改：`docs/用户旅程整改与复核-V1.0.md:25`。
- AM 沙箱：`tests/test_alertmanager_webhook.py:1288-1317`（二进制+TLS+SHA256SUMS）；`Probe` 出站通道 `integration/probe.py:21-45`。
- 权限：catalog.py:60（maintenance.manage SCOPED）、:116（ADMIN）。

## 验收

- [ ] E2E-05：真实 AM 部分成功重试、到期结束、未投递不可见、在途/既有事件不伪造恢复、matcher 同源同域。
- [ ] FR-GLOBAL-08 与设计逐项核对，测试证据完整。
- [ ] OpenAPI/TS 同步、CI 通过；README/迁移与回退说明完整。
- [ ] 阶段合入申请获批后合并；Issue 保持开放，最终验收待 #25/#7 门槛。

## 复核记录

### 实现记录（2026-12-19，分支 issue/26-am-maintenance）

- 迁移 0015：maintenance_windows（幂等键 UNIQUE(scope_id,idempotency_key)，无单 am_id 列——多目标逐行在 silences 表）+ maintenance_silences(U(window_id,am_id))，expand-only，降级带历史保护。五处检查清单同步：ci_migrate_cycle HEAD、test_migrations、test_rules head、test_identity_security TRUNCATE、`make lint`。
- Probe 扩展可选 `body/content_type`（GET 调用方不变），AM v2 实测返回 `200 + {"silenceID"}`，客户端兼容 silenceID/silenceId。
- 领域服务：preview 哈希（资源解析到域内真实资源防伪造标签）、create 幂等键防重复提交、外部调用不持 DB 事务（先落意图后写结果）、逐目标状态机 roll-up、retry/end 走 If-Match 版本前置（缺失 428）、reconcile 只读核验（不盲目重建/不以平台时钟宣布结束）、ENDING 显式 DELETE 确认。
- API 五路由 maintenance.manage 成对校验；Worker tick 挂 reconcile_maintenance；OpenAPI/TS 已重新生成。
- 前端 MaintenanceView（预览→确认创建→逐目标状态→重试/结束），挂 settings-maintenance。
- 测试（真实 PG16 + 真实 AM v0.28.1 沙箱 Silence API，本机经 docker 沙箱+TCP 中继，CI 走二进制 spawn）：6/6 通过——全流程 ACTIVE→ENDED、PARTIAL+版本冲突+重试、超时对账按管理标识采纳不重建、自然到期需 AM 实际状态核验、未授权 403+DENIED 审计、Probe body 自检。回归：test_migrations/rules/identity/worker 32 通过（3 失败为本机无 promtool 的既有环境限制，基线复验确认与本次改动无关）；test_openapi 5 通过（补五路由断言）；前端 vitest 109/109、vue-tsc/eslint 通过；`make lint`、`ci_migrate_cycle` 通过。
- 本机沙箱准备记录：docker opspulse-am-sandbox 仅转发 127.0.0.1 且出站策略禁止 loopback，测试模块内置 TCP 中继（AM_HOST→127.0.0.1:19093），证书 SAN 已含 192.168.1.136（/tmp/opspulse-am-sandbox/certs 重签，未改仓库文件）。

