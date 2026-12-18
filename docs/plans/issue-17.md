# Issue #17 实施计划

主交付 FR：FR-RULE-07。同时补齐 EVT-02 的历史 `rule_version` 快照。Issue：[#17](https://github.com/hutong236/OpsPulse_monitor/issues/17)。

## 已确认基线

2026-12-18 由所有者确认：S1 开发文件适配器、全量托管制品、真实外部 fence/CAS、`UNKNOWN` 失败关闭阻断。`DD-07` 与 `D09` 保持 Proposed，不改 `docs/adr/README.md`。生产适配器留到 Issue #34。

## 数据

`0008_rule_releases`：

- `rule_releases` 只追加。记录发布或回滚、目标版本、上一发布、制品清单与 SHA-256。
- `rule_release_targets` 记录每个 Prometheus 集群的 `PENDING / WRITING / RELOADING / VERIFYING / APPLIED / FAILED / UNKNOWN`。
- `rules.desired_version_id` / `applied_version_id` 与 `rule_targets` 的同名指针只在核验成功后更新。草稿保存不写它们。
- `alert_rule_snapshots` 在事件首次匹配到已发布制品时冻结 `expr`、级别和 `for`。之后的规则修改不能改这行。
- `raw_alerts.rule_version_id` 可以指向已发布版本，并与 `rule_release_id` 成对出现。

## 发布

文件适配器只写受控目录 `clusters/{id}/rules/`。写之前在文件锁内比较单调 fence 和当前文件 SHA-256。过期 fence 或哈希不符直接拒绝，不覆盖文件。

制品包含该集群上仍生效的规则，带 `opspulse_release_hash` 与 `platform_rule_version`。本机有 promtool 时先 `check rules`。然后 POST `/-/reload`，再读 `/api/v1/rules`。reload 返回 200 但规则不一致时记失败，不记 `APPLIED`。超时、断连或崩溃记 `UNKNOWN`，并阻断该集群后续发布和回滚。对账只观察外部文件和 `/api/v1/rules`，确认后才改状态。

回滚新建 release，指向旧的不可变版本，走同一条 fence、reload、核验路径。

## 非目标

不选择生产 K8s、Operator 或代理。不实现通知全链。不改原型和 ADR 状态。不关闭 Issue #17。
