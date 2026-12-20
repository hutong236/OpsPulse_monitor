# S8-05 · #76 DD-07 K8s Operator 配置写入适配器（生产化）

基线 main edebdd7。依据：ADR 登记 §12 批准的 DD-07 语义（e41fdb5）+ D09 Accepted（部署 K8s/Operator，§11）+ 目标环境为本机 Kiri k3s 单节点（v1.37.1，kubectl --context kiri）。

## 批准语义（实现规格）

1. 平台不直接写配置对象：提交 CR `PromConfigWrite`（spec: cluster_id/content/sha256 候选摘要），Operator 持写权落 ConfigMap。
2. Operator 写后**回读实际对象**计算摘要，更新 CR status（state=APPLIED/MISMATCH + applied_sha256 + resourceVersion）。
3. 平台适配器轮询 CR status：applied_sha256 == spec sha256 → 成功；MISMATCH/超时 → **UNKNOWN 阻断发布**（不冒充成功）。
4. 开发 Compose 文件适配器（FileAdapter）不变；本适配器经部署设置选择启用。

## 范围与非目标

- 交付：CRD YAML、Operator 控制器（deploy/k8s/）、RBAC+Deployment YAML、平台 `K8sOperatorAdapter`（与 FileAdapter 同协议面：read_rules_bytes/rules_hash/read_rules_fence/cas_rules/read_active/write_active/stage_live/restore_live）、单元测试（伪造 K8s 后端）+ k3s 集成验证脚本与实测证据（docs/acceptance/k8s-operator-验证-2026-12-20.md）。
- 非目标：不替换 4 处 FileAdapter 实例化的默认选择（settings 增 `prom_config_backend: file|k8s`，默认 file，生产行为不变）；真实供应商外发；多节点集群高可用；Helm 打包。

## 技术要点

1. 零新依赖：K8s REST 用既有 httpx2 + SA token（in-cluster 路径）或 kubeconfig 解析（本地 k3s），不引 kubernetes 官方客户端（供应链最小化）。
2. CRD `opspulse.io_promconfigwrites.yaml` v1；Operator 为 headless python 控制器（deploy/k8s/operator.py，Deployment + RBAC yaml）。
3. 语义映射：fence = ConfigMap 注记 `opspulse.io/fence`（int）；hash = 注记 `opspulse.io/sha256`；cas_rules 先比 fence/hash 再提交 CR；CR 未达 APPLIED 或超时 → AppError(503,"UNKNOWN")。
4. 测试：单元用伪造 K8s 后端类（字典态）覆盖 CAS 命中/FENCE 拒绝/CAS 拒绝/UNKNOWN 阻断/MISMATCH；k3s 实测脚本（可选 pytest 标记 `k8s`，默认跳过）+ 手工验证证据落 acceptance。

## 步骤

Plan → 测试先行（单元）→ 实现（CRD/operator/adapter）→ k3s 实测（CRD apply、operator run、提交写入、篡改 ConfigMap 模拟 MISMATCH、UNKNOWN 阻断）→ 独立评审 → PR → CI → 授权合并 → 证据与 README/DEVELOPMENT 同步。

## 验收

- [ ] 单元测试全绿；k3s 实测全链（含 MISMATCH→UNKNOWN 阻断）留证。
- [ ] FileAdapter 路径回归不变（默认 backend=file）。
- [ ] CI 三 job 通过；Issue 保持开放挂 #25/#7；生产实测 DD-T03 留 #34。

## 复核记录

- （实施后补）
