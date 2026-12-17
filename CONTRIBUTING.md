# CONTRIBUTING.md — 贡献与评审规范

> 候选实施计划，详细设计 PR #6 @ 90fbfab03cdbea5d312f4b41a010ae845879935b；main 当前 f6329d7142ce8724443978d207f96bc53a4453dd。实际 Issue 创建日期 2026-12-17。真实用户测试、业务确认及生产审批未完成。

## 工作流

1. 在 [Issues](https://github.com/hutong236/OpsPulse_monitor/issues) 选择主任务，核对 [ISSUE_MAP](docs/ISSUE_MAP.md)、[PLAN](docs/PLAN.md)、ADR和实际依赖；未批准的业务决策不进入对应验收。
2. 从最新 main 创建 issue/<number>-<slug> 分支（若已有则继续），提交独立Issue Plan，写清范围、非目标、文件、迁移、接口、依赖、风险、回退、验收和审查。
3. 小批次提交，建议 Conventional Commits（feat/fix/test/docs/refactor/ci）；一个PR聚焦一个Issue，跨任务需解释。不在无明确授权时直接合并。
4. 真实运行测试并记录输出。失败不得通过删除断言、跳过权限验证、降低验收门槛掩盖。新功能需相应自动化测试，用户体验和生产审批另记。
5. Draft PR待评审；评审通过且验收证据满足后才标ready。只有全部主FR满足时用 Closes #n，阶段部分完成仅 Refs #n；禁止提前关闭未完成Issue。

## 评审清单

- [ ] 业务规则、权限范围、用户旅程、接口和DB一致
- [ ] 并发/重复/乱序/幂等/异常恢复（适用时）
- [ ] 迁移升级与回退不丢历史，依赖版本可复现
- [ ] 测试与真实CI证据齐全；未执行如实说明
- [ ] 秘密、SSRF、CSRF、XSS、IDOR、审计、数据泄漏检查
- [ ] 文档与OpenAPI同步，影响FR/Sprint已记录
- [ ] 没有擅自扩大范围或变更未批准业务规则

## 安全及数据

不在Issue/PR公开真实系统凭证、内部地址、日志和个人信息；使用虚构数据。安全缺陷通过组织批准的私密渠道报告，公开Issue只写脱敏摘要。生产环境和真实渠道操作必须授权。